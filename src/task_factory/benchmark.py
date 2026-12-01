"""Cleanroom multi-agent benchmark harness evaluating coding agents on Harbor tasks."""

from __future__ import annotations

import json
import time
from pathlib import Path

from pydantic import BaseModel, Field

from task_factory.models import (
    BenchmarkAgentSummary,
    BenchmarkReport,
    BenchmarkTaskResult,
    FileEdit,
    GeneratedTaskSpec,
    RepoProfile,
)
from task_factory.synthesizer import (
    _call_llm,
    _extract_json_block,
    apply_edits_and_diff,
)
from task_factory.validator import evaluate_task_in_worktree


class _AgentSolution(BaseModel):
    edits: list[FileEdit] = Field(default_factory=list)


def _summarize_agent(agent_name: str, results: list[BenchmarkTaskResult]) -> BenchmarkAgentSummary:
    n = len(results)
    mean_reward = round(sum(r.reward for r in results) / n, 4) if n else 0.0
    full_pass = sum(1 for r in results if r.reward >= 1.0)
    partial = sum(1 for r in results if 0.0 < r.reward < 1.0)
    zero = sum(1 for r in results if r.reward <= 0.0)
    mean_dur = round(sum(r.duration_sec for r in results) / n, 3) if n else 0.0
    return BenchmarkAgentSummary(
        agent_name=agent_name,
        tasks_evaluated=n,
        mean_reward=mean_reward,
        full_pass_count=full_pass,
        partial_credit_count=partial,
        zero_reward_count=zero,
        mean_duration_sec=mean_dur,
    )


def _solve_task_with_llm(
    repo_dir: Path,
    base_commit: str,
    task_dir: Path,
    model_name: str,
) -> tuple[str | None, float, str]:
    """Generate a cleanroom candidate patch using ONLY `instruction.md` and base source files."""
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    target_files: list[str] = []
    prov = task_dir / "task_provenance.json"
    if prov.is_file():
        spec = GeneratedTaskSpec.model_validate_json(prov.read_text(encoding="utf-8"))
        target_files = spec.target_files

    context_blocks: list[str] = []
    for rel_path in target_files:
        src_file = repo_dir / rel_path
        if src_file.is_file():
            content = src_file.read_text(encoding="utf-8")
            snippet = content if len(content) <= 20000 else content[:20000]
            context_blocks.append(f"--- {rel_path} ---\n{snippet}")

    messages = [
        {
            "role": "system",
            "content": (
                "You are an autonomous software engineer solving a feature benchmark task.\n"
                "Read ONLY the specification and source context and return minimal, exact "
                "`search`/`replace` edits in JSON: {\"edits\": [{\"path\": ..., \"search\": ..., \"replace\": ...}]}."
            ),
        },
        {
            "role": "user",
            "content": f"{instruction}\n\n## Source Files\n" + "\n\n".join(context_blocks),
        },
    ]

    started = time.perf_counter()
    try:
        raw = _call_llm(model_name, messages)
        sol = _AgentSolution.model_validate_json(_extract_json_block(raw))
        if not sol.edits:
            return None, round(time.perf_counter() - started, 3), "Agent returned empty edits."
        patch = apply_edits_and_diff(repo_dir, base_commit, sol.edits)
        return patch, round(time.perf_counter() - started, 3), ""
    except Exception as exc:  # noqa: BLE001
        return None, round(time.perf_counter() - started, 3), f"{type(exc).__name__}: {exc}"


def _evaluate_candidate(
    repo_dir: Path,
    base_commit: str,
    task_dir: Path,
    python_exe: str,
    agent_name: str,
    patch_diff: str | None,
    solve_sec: float = 0.0,
    solve_error: str = "",
) -> BenchmarkTaskResult:
    task_id = task_dir.name
    f2p_list = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
    p2p_list = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))

    if solve_error:
        return BenchmarkTaskResult(
            task_id=task_id,
            agent_name=agent_name,
            reward=0.0,
            passed_f2p=0,
            total_f2p=len(f2p_list),
            passed_p2p=len(p2p_list),
            total_p2p=len(p2p_list),
            duration_sec=solve_sec,
            patch_applied=False,
            error=solve_error[:400],
        )

    try:
        details, reward, eval_sec, tail = evaluate_task_in_worktree(
            repo_dir=repo_dir,
            base_commit=base_commit,
            task_dir=task_dir,
            python_exe=python_exe,
            patch_diff=patch_diff,
        )
    except Exception as exc:  # noqa: BLE001
        return BenchmarkTaskResult(
            task_id=task_id,
            agent_name=agent_name,
            reward=0.0,
            passed_f2p=0,
            total_f2p=len(f2p_list),
            passed_p2p=0,
            total_p2p=len(p2p_list),
            duration_sec=solve_sec,
            patch_applied=False,
            error=f"{type(exc).__name__}: {exc}"[:400],
        )

    if details is None:
        return BenchmarkTaskResult(
            task_id=task_id,
            agent_name=agent_name,
            reward=0.0,
            passed_f2p=0,
            total_f2p=len(f2p_list),
            passed_p2p=0,
            total_p2p=len(p2p_list),
            duration_sec=round(solve_sec + eval_sec, 3),
            patch_applied=bool(patch_diff),
            error=tail[:400],
        )

    return BenchmarkTaskResult(
        task_id=task_id,
        agent_name=agent_name,
        reward=max(0.0, reward),
        passed_f2p=details["fail_to_pass_passed"],
        total_f2p=details["fail_to_pass_total"],
        passed_p2p=details["pass_to_pass_passed"],
        total_p2p=details["pass_to_pass_total"],
        duration_sec=round(solve_sec + eval_sec, 3),
        patch_applied=bool(patch_diff),
    )


def run_benchmark_suite(
    repo_dir: Path,
    profile: RepoProfile,
    tasks_dir: Path,
    python_exe: str,
    models: list[str] | None = None,
) -> BenchmarkReport:
    """Evaluate `nop`, optional live LLM solver(s), and `oracle` across all generated tasks."""
    repo_dir = repo_dir.resolve()
    tasks_dir = tasks_dir.resolve()
    task_dirs = sorted(
        p for p in tasks_dir.iterdir() if p.is_dir() and (p / "task.toml").is_file()
    )
    if not task_dirs:
        raise ValueError(f"No Harbor task packages found in {tasks_dir}")

    all_results: list[BenchmarkTaskResult] = []
    agent_buckets: dict[str, list[BenchmarkTaskResult]] = {}

    def _record(res: BenchmarkTaskResult) -> None:
        all_results.append(res)
        agent_buckets.setdefault(res.agent_name, []).append(res)

    for tdir in task_dirs:
        _record(
            _evaluate_candidate(
                repo_dir=repo_dir,
                base_commit=profile.base_commit,
                task_dir=tdir,
                python_exe=python_exe,
                agent_name="nop",
                patch_diff=None,
            )
        )

    for model_name in models or []:
        for tdir in task_dirs:
            patch, solve_sec, err = _solve_task_with_llm(
                repo_dir=repo_dir,
                base_commit=profile.base_commit,
                task_dir=tdir,
                model_name=model_name,
            )
            _record(
                _evaluate_candidate(
                    repo_dir=repo_dir,
                    base_commit=profile.base_commit,
                    task_dir=tdir,
                    python_exe=python_exe,
                    agent_name=f"llm:{model_name}",
                    patch_diff=patch,
                    solve_sec=solve_sec,
                    solve_error=err,
                )
            )

    for tdir in task_dirs:
        oracle_patch = (tdir / "solution" / "reference.patch").read_text(encoding="utf-8")
        _record(
            _evaluate_candidate(
                repo_dir=repo_dir,
                base_commit=profile.base_commit,
                task_dir=tdir,
                python_exe=python_exe,
                agent_name="oracle",
                patch_diff=oracle_patch,
            )
        )

    summaries = [_summarize_agent(name, items) for name, items in agent_buckets.items()]
    return BenchmarkReport(
        repo_url=profile.repo_url,
        base_commit=profile.base_commit,
        agents=summaries,
        results=all_results,
    )
