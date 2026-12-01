"""Task synthesis engine supporting LLM-driven continuous generation + repair loop
and deterministic AST-grounded blueprint synthesis for offline validation.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from task_factory.models import (
    FileEdit,
    GeneratedTaskSpec,
    RepoProfile,
    VariationSpec,
)


class _SpecDraft(BaseModel):
    title: str
    summary: str
    instruction_md: str
    modified_symbols: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class _TestDraft(BaseModel):
    test_rel_path: str = "tests/test_generated_feature.py"
    test_code: str


class _SolutionDraft(BaseModel):
    edits: list[FileEdit]


class _LLMTaskPayload(BaseModel):
    title: str
    summary: str
    instruction_md: str
    modified_symbols: list[str] = Field(default_factory=list)
    edits: list[FileEdit]
    test_rel_path: str = "tests/test_generated_feature.py"
    test_code: str
    assumptions: list[str] = Field(default_factory=list)


def detect_available_llm_model() -> str | None:
    """Return a default LiteLLM model identifier when a known provider API key is present."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic/claude-sonnet-4-20250514"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai/gpt-4.1"
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return "gemini/gemini-2.5-pro"
    if os.environ.get("OPENROUTER_API_KEY"):
        return "openrouter/anthropic/claude-sonnet-4"
    return None


def apply_edits_and_diff(
    repo_dir: Path,
    base_commit: str,
    edits: list[FileEdit],
) -> str:
    """Apply `FileEdit` operations in an isolated git clone and return a clean unified diff."""
    work_root = Path(tempfile.mkdtemp(prefix="tf_diff_"))
    try:
        work_repo = work_root / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", "--shared", str(repo_dir), str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "-C", str(work_repo), "checkout", "--quiet", base_commit],
            check=True,
            capture_output=True,
            text=True,
        )

        for edit in edits:
            target = work_repo / edit.path
            target.parent.mkdir(parents=True, exist_ok=True)
            if edit.search is not None and edit.replace is not None:
                if not target.is_file():
                    raise FileNotFoundError(f"Cannot edit missing file: {edit.path}")
                content = target.read_text(encoding="utf-8")
                if edit.search not in content:
                    raise ValueError(
                        f"Search block not found in {edit.path}: {edit.search[:120]!r}"
                    )
                if content.count(edit.search) != 1:
                    raise ValueError(
                        f"Search block matched multiple locations in {edit.path}"
                    )
                updated = content.replace(edit.search, edit.replace, 1)
                target.write_text(updated, encoding="utf-8", newline="\n")
            elif edit.full_content is not None:
                target.write_text(
                    edit.full_content.replace("\r\n", "\n"),
                    encoding="utf-8",
                    newline="\n",
                )
            else:
                raise ValueError(f"Invalid FileEdit for {edit.path}: provide search/replace or full_content")

        diff_proc = subprocess.run(
            ["git", "-C", str(work_repo), "diff"],
            check=True,
            capture_output=True,
            text=True,
        )
        patch = diff_proc.stdout
        if not patch.strip():
            raise ValueError("Edits produced an empty git diff.")
        return patch
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


def collect_test_nodeids(
    repo_dir: Path,
    base_commit: str,
    test_files: list[str],
    python_exe: str,
    patch_diff: str | None = None,
    extra_test_file: tuple[str, str] | None = None,
) -> list[str]:
    """Collect pytest node IDs in a clean checkout (optionally with patch + feature test)."""
    work_root = Path(tempfile.mkdtemp(prefix="tf_collect_"))
    try:
        work_repo = work_root / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", "--shared", str(repo_dir), str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "-C", str(work_repo), "checkout", "--quiet", base_commit],
            check=True,
            capture_output=True,
            text=True,
        )
        if patch_diff:
            subprocess.run(
                ["git", "-C", str(work_repo), "apply", "-"],
                input=patch_diff,
                check=True,
                capture_output=True,
                text=True,
            )
        targets = [f for f in test_files if (work_repo / f).is_file()]
        if extra_test_file is not None:
            rel_path, content = extra_test_file
            extra_path = work_repo / rel_path
            extra_path.parent.mkdir(parents=True, exist_ok=True)
            extra_path.write_text(content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
            targets = [rel_path]

        if not targets:
            return []

        env = {**os.environ, "PYTHONPATH": str(work_repo / "src")}
        proc = subprocess.run(
            [
                python_exe,
                "-m",
                "pytest",
                "--rootdir",
                str(work_repo),
                "-c",
                str(work_repo / "pyproject.toml"),
                "--collect-only",
                "-q",
                *targets,
            ],
            cwd=str(work_repo),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        nodeids: list[str] = []
        for line in proc.stdout.splitlines():
            stripped = line.strip()
            if "::" in stripped and not stripped.startswith(("=", "-", "<")):
                nodeids.append(stripped)
        return nodeids
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


def quick_gate_check(
    repo_dir: Path,
    base_commit: str,
    patch_diff: str,
    test_rel_path: str,
    test_code: str,
    fail_to_pass: list[str],
    pass_to_pass_files: list[str],
    python_exe: str,
) -> tuple[bool, str]:
    """Fast local pre-validation of nop (feature tests fail) and oracle (feature + regression pass)."""
    work_root = Path(tempfile.mkdtemp(prefix="tf_quick_"))
    try:
        work_repo = work_root / "repo"
        subprocess.run(
            ["git", "clone", "--quiet", "--shared", str(repo_dir), str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "-C", str(work_repo), "checkout", "--quiet", base_commit],
            check=True,
            capture_output=True,
            text=True,
        )
        test_file = work_repo / test_rel_path
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(test_code.replace("\r\n", "\n"), encoding="utf-8", newline="\n")

        env = {**os.environ, "PYTHONPATH": str(work_repo / "src")}

        # 1. nop: EVERY feature test in fail_to_pass MUST fail on unmodified base_commit,
        # while existing regression tests MUST pass.
        nop_proc = subprocess.run(
            [
                python_exe,
                "-m",
                "pytest",
                "--rootdir",
                str(work_repo),
                "-c",
                str(work_repo / "pyproject.toml"),
                "-v",
                "--tb=no",
                test_rel_path,
            ],
            cwd=str(work_repo),
            env=env,
            capture_output=True,
            text=True,
        )
        passed_on_nop = [
            nid
            for nid in fail_to_pass
            if re.search(rf"^{re.escape(nid)}\s+PASSED\b", nop_proc.stdout, re.MULTILINE)
        ]
        if nop_proc.returncode == 0 or passed_on_nop:
            return (
                False,
                f"nop check failed: fail_to_pass tests unexpectedly passed on base_commit: {passed_on_nop}",
            )

        # 2. oracle: apply patch, then both feature tests and regression files MUST pass.
        subprocess.run(
            ["git", "-C", str(work_repo), "apply", "-"],
            input=patch_diff,
            check=True,
            capture_output=True,
            text=True,
        )
        targets = [test_rel_path, *[f for f in pass_to_pass_files if (work_repo / f).is_file()]]
        oracle_proc = subprocess.run(
            [
                python_exe,
                "-m",
                "pytest",
                "--rootdir",
                str(work_repo),
                "-c",
                str(work_repo / "pyproject.toml"),
                "-q",
                *targets,
            ],
            cwd=str(work_repo),
            env=env,
            capture_output=True,
            text=True,
        )
        if oracle_proc.returncode != 0:
            tail = (oracle_proc.stdout + "\n" + oracle_proc.stderr)[-2500:]
            return False, f"oracle check failed:\n{tail}"
        if not fail_to_pass:
            return False, "No feature test node IDs collected."
        return True, "ok"
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


def _extract_json_block(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _build_llm_context(repo_dir: Path, profile: RepoProfile, spec: VariationSpec) -> str:
    chunks: list[str] = [
        f"Repository: {profile.repo_url} at commit {profile.base_commit} ({profile.tag_or_ref})",
        f"Subsystem: {spec.subsystem}",
        f"Category: {spec.feature_category}",
        f"Directive: {spec.directive}",
        "\nAvailable AST Symbols:",
    ]
    for mod in profile.modules:
        if mod.rel_path in spec.target_files:
            sym_lines = [
                f"- {s.kind} {s.name} (L{s.lineno}-{s.end_lineno}): methods={s.methods[:10]}"
                for s in mod.symbols[:15]
            ]
            chunks.append(f"Module {mod.rel_path}:\n" + "\n".join(sym_lines))
            full_text = (repo_dir / mod.rel_path).read_text(encoding="utf-8")
            # Provide trimmed slices if file is huge while keeping relevant context.
            if len(full_text) <= 24000:
                chunks.append(f"\n--- FILE {mod.rel_path} ---\n{full_text}")
            else:
                chunks.append(
                    f"\n--- FILE {mod.rel_path} (first 16000 chars) ---\n{full_text[:16000]}"
                )
    return "\n".join(chunks)


def _call_llm(model_name: str, messages: list[dict[str, str]]) -> str:
    """Call LiteLLM if available; fall back to pure-Python httpx REST if native DLLs are blocked."""
    try:
        import litellm  # lazy import so offline/blueprint runs never load native tokenizer DLLs

        resp = litellm.completion(
            model=model_name,
            messages=messages,
            temperature=0.3,
        )
        return resp.choices[0].message.content or ""  # type: ignore[union-attr]
    except ImportError:
        return _call_llm_http_fallback(model_name, messages)


def _call_llm_http_fallback(model_name: str, messages: list[dict[str, str]]) -> str:
    provider, _, model_id = model_name.partition("/")
    if not model_id:
        model_id = provider
        provider = "openai"

    if provider == "anthropic":
        api_key = os.environ["ANTHROPIC_API_KEY"]
        system_msgs = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        chat_msgs = [m for m in messages if m["role"] != "system"]
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model_id,
                "max_tokens": 8192,
                "temperature": 0.3,
                "system": system_msgs,
                "messages": chat_msgs,
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        blocks = resp.json().get("content", [])
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")

    if provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ["GOOGLE_API_KEY"]
        system_msgs = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
            if m["role"] != "system"
        ]
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": 0.3},
        }
        if system_msgs:
            payload["systemInstruction"] = {"parts": [{"text": system_msgs}]}
        resp = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={api_key}",
            json=payload,
            timeout=120.0,
        )
        resp.raise_for_status()
        candidates = resp.json().get("candidates", [])
        parts = candidates[0]["content"]["parts"] if candidates else []
        return "".join(p.get("text", "") for p in parts)

    if provider == "openrouter":
        base_url = "https://openrouter.ai/api/v1"
        api_key = os.environ["OPENROUTER_API_KEY"]
    elif provider == "ollama":
        base_url = os.environ.get("OLLAMA_API_BASE", "http://localhost:11434/v1")
        api_key = "ollama"
    else:
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        api_key = os.environ["OPENAI_API_KEY"]

    resp = httpx.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={"model": model_id, "messages": messages, "temperature": 0.3},
        timeout=120.0,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"] or ""


def synthesize_task_via_llm(
    repo_dir: Path,
    profile: RepoProfile,
    variation: VariationSpec,
    python_exe: str,
    model_name: str,
    max_retries: int = 3,
) -> GeneratedTaskSpec:
    """Cleanroom 3-role LLM synthesis (Spec Architect -> Blind Test Author -> Reference Implementer)
    followed by isolated git-worktree validation and iterative repair loop.
    """
    context_text = _build_llm_context(repo_dir, profile, variation)

    # Role 1: Spec Architect (sees AST context + directive; produces zero code/patch).
    spec_messages = [
        {
            "role": "system",
            "content": (
                "You are Role 1 (Spec Architect) for a cleanroom coding benchmark factory.\n"
                "Propose a NEW feature-development task (NO bug fixes). Output crisp public APIs, "
                "signatures, edge cases, and error behavior in `instruction_md` WITHOUT leaking solution code.\n"
                "Respect Click constraints: keep `to_info_dict()` schemas backward-compatible on existing classes "
                "and use lazy imports for extra stdlib modules.\n"
                "Return ONLY JSON: {title, summary, instruction_md, modified_symbols, assumptions}."
            ),
        },
        {"role": "user", "content": context_text},
    ]
    spec_draft = _SpecDraft.model_validate_json(_extract_json_block(_call_llm(model_name, spec_messages)))

    # Role 2: Blind Test Author (sees ONLY instruction_md; never sees reference solution edits).
    test_messages = [
        {
            "role": "system",
            "content": (
                "You are Role 2 (Blind Test Author) for a cleanroom coding benchmark factory.\n"
                "Write standalone pytest tests in `tests/test_generated_<slug>.py` strictly from the "
                "specification below (use Click's `runner` fixture / `CliRunner` where helpful). "
                "Every test must FAIL before the feature exists and PASS once implemented. "
                "Click enforces `filterwarnings=['error']`.\n"
                "Return ONLY JSON: {test_rel_path, test_code}."
            ),
        },
        {
            "role": "user",
            "content": f"Feature Title: {spec_draft.title}\n\nSpecification:\n{spec_draft.instruction_md}",
        },
    ]
    test_draft = _TestDraft.model_validate_json(_extract_json_block(_call_llm(model_name, test_messages)))

    # Role 3: Reference Implementer + isolated gate-check repair loop.
    impl_messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": (
                "You are Role 3 (Reference Implementer) for a cleanroom coding benchmark factory.\n"
                "Implement the specification on top of the codebase using exact unique `search`/`replace` "
                "substrings in `edits`. Do not break existing regression tests (`test_imports.py`, "
                "`test_info_dict.py`, `filterwarnings=['error']`).\n"
                "Return ONLY JSON: {edits:[{path,search,replace}]}."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Specification:\n{spec_draft.instruction_md}\n\n"
                f"Target Code Context:\n{context_text}"
            ),
        },
    ]

    repair_history: list[str] = []
    last_error = ""

    for attempt in range(max_retries + 1):
        raw_impl = _call_llm(model_name, impl_messages)
        sol_draft = _SolutionDraft.model_validate_json(_extract_json_block(raw_impl))
        payload = _LLMTaskPayload(
            title=spec_draft.title,
            summary=spec_draft.summary,
            instruction_md=spec_draft.instruction_md,
            modified_symbols=spec_draft.modified_symbols,
            edits=sol_draft.edits,
            test_rel_path=test_draft.test_rel_path,
            test_code=test_draft.test_code,
            assumptions=spec_draft.assumptions,
        )

        try:
            patch_diff = apply_edits_and_diff(repo_dir, profile.base_commit, payload.edits)
            f2p = collect_test_nodeids(
                repo_dir=repo_dir,
                base_commit=profile.base_commit,
                test_files=[],
                python_exe=python_exe,
                patch_diff=patch_diff,
                extra_test_file=(payload.test_rel_path, payload.test_code),
            )
            ok, msg = quick_gate_check(
                repo_dir=repo_dir,
                base_commit=profile.base_commit,
                patch_diff=patch_diff,
                test_rel_path=payload.test_rel_path,
                test_code=payload.test_code,
                fail_to_pass=f2p,
                pass_to_pass_files=variation.suggested_test_files,
                python_exe=python_exe,
            )
        except Exception as exc:  # noqa: BLE001
            ok = False
            msg = f"{type(exc).__name__}: {exc}"

        if ok:
            p2p = collect_test_nodeids(
                repo_dir=repo_dir,
                base_commit=profile.base_commit,
                test_files=variation.suggested_test_files,
                python_exe=python_exe,
            )
            return GeneratedTaskSpec(
                task_id=variation.task_id,
                title=payload.title,
                subsystem=variation.subsystem,
                feature_category=variation.feature_category,
                difficulty=variation.difficulty,
                summary=payload.summary,
                instruction_md=payload.instruction_md,
                target_files=sorted({e.path for e in payload.edits}),
                modified_symbols=payload.modified_symbols,
                patch_diff=patch_diff,
                test_rel_path=payload.test_rel_path,
                test_code=payload.test_code,
                fail_to_pass=f2p,
                pass_to_pass=p2p,
                generator_mode="llm",
                generator_model=model_name,
                assumptions=payload.assumptions,
                repair_attempts=attempt,
                repair_history=repair_history,
            )

        last_error = msg
        repair_history.append(f"attempt {attempt + 1}: {msg[:400]}")
        impl_messages.append({"role": "assistant", "content": raw_impl})
        impl_messages.append(
            {
                "role": "user",
                "content": (
                    f"Validation failed against hidden tests (`{payload.test_rel_path}`) and regression suite:\n{msg}\n\n"
                    "Repair `edits` so all tests pass without breaking regressions. Return ONLY JSON: {edits:[...]}."
                ),
            }
        )

    raise RuntimeError(
        f"LLM synthesis failed after {max_retries + 1} attempts for {variation.task_id}: {last_error}"
    )
