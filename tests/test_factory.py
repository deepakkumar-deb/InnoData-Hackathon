"""Unit and integration tests for the Innodata Harbor Task Factory."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from task_factory.models import GeneratedTaskSpec
from task_factory.mutator import _collect_ast_mutants, extract_modified_lines_from_patch
from task_factory.packager import run_harbor_lint, write_harbor_task
from task_factory.planner import check_substantive_variation, plan_variations
from task_factory.profiler import profile_repository


REPO_DIR = Path(__file__).resolve().parent.parent / "repos" / "click"


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_profile_repository_click():
    profile = profile_repository(REPO_DIR)
    assert profile.repo_name == "click"
    assert len(profile.base_commit) == 40
    assert any(m.rel_path == "src/click/core.py" for m in profile.modules)
    assert len(profile.extension_surfaces) == 5


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_plan_variations_produces_five_distinct_subsystems():
    profile = profile_repository(REPO_DIR)
    variations = plan_variations(profile, count=5, seed=42)
    assert len(variations) == 5
    assert len({v.subsystem for v in variations}) == 5
    assert len({v.task_id for v in variations}) == 5


def test_extract_modified_lines_and_collect_ast_mutants():
    patch = """diff --git a/src/example.py b/src/example.py
--- a/src/example.py
+++ b/src/example.py
@@ -1,3 +1,6 @@
 def check(val: int) -> bool:
+    if val == 0:
+        raise ValueError("bad")
+    return True
"""
    mod = extract_modified_lines_from_patch(patch)
    assert mod == {"src/example.py": {2, 3, 4}}

    src = """def check(val: int) -> bool:
    if val == 0:
        raise ValueError("bad")
    return True
"""
    mutants = _collect_ast_mutants(src, "src/example.py", mod["src/example.py"])
    operators = {m.operator for m in mutants}
    assert "negate_branch" in operators
    assert "flip_comparison" in operators
    assert "drop_raise" in operators


def test_check_substantive_variation_detects_distinctness():
    s1 = GeneratedTaskSpec(
        task_id="t1",
        title="Option Conflicts",
        subsystem="parsing",
        feature_category="validation",
        difficulty="medium",
        summary="conflicts",
        instruction_md="Implement declarative conflicts_with parameter checking across CLI and envvar sources.",
        target_files=["src/click/core.py"],
        modified_symbols=["Parameter", "Command.parse_args"],
        patch_diff="diff",
        test_code="def test_a(): pass",
        fail_to_pass=["tests/test_a.py::test_a"],
        pass_to_pass=["tests/test_basic.py::test_b"],
        generator_mode="blueprint",
        generator_model="test",
    )
    s2 = GeneratedTaskSpec(
        task_id="t2",
        title="IPNetwork ParamType",
        subsystem="types",
        feature_category="type_conversion",
        difficulty="easy",
        summary="cidr",
        instruction_md="Add lazy IPv4 and IPv6 CIDR parsing via IPNetwork ParamType subclass.",
        target_files=["src/click/types.py"],
        modified_symbols=["IPNetwork"],
        patch_diff="diff",
        test_code="def test_c(): pass",
        fail_to_pass=["tests/test_c.py::test_c"],
        pass_to_pass=["tests/test_types.py::test_d"],
        generator_mode="blueprint",
        generator_model="test",
    )
    metrics = check_substantive_variation([s1, s2])
    assert metrics["unique_subsystems"] == 2
    assert metrics["substantive_variation_verified"] is True


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_write_harbor_task_passes_harbor_lint_and_uses_lf(tmp_path: Path):
    profile = profile_repository(REPO_DIR)
    spec = GeneratedTaskSpec(
        task_id="sample-task",
        title="Sample Feature",
        subsystem="types",
        feature_category="extension",
        difficulty="easy",
        summary="sample",
        instruction_md="# Feature\nImplement sample feature.\n",
        target_files=["src/click/types.py"],
        modified_symbols=["Sample"],
        patch_diff="diff --git a/x b/x\n",
        test_rel_path="tests/test_sample.py",
        test_code="def test_x():\n    assert False\n",
        fail_to_pass=["tests/test_sample.py::test_x"],
        pass_to_pass=["tests/test_basic.py::test_y"],
        generator_mode="blueprint",
        generator_model="test",
    )
    task_dir = write_harbor_task(spec, profile, tmp_path)
    findings = run_harbor_lint(task_dir)
    assert findings == []

    solve_bytes = (task_dir / "solution" / "solve.sh").read_bytes()
    test_bytes = (task_dir / "tests" / "test.sh").read_bytes()
    assert b"\r\n" not in solve_bytes
    assert b"\r\n" not in test_bytes

    f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
    assert f2p == ["tests/test_sample.py::test_x"]


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_quick_gate_check_rejects_partial_nop_pass():
    from task_factory.synthesizer import apply_edits_and_diff, quick_gate_check
    from task_factory.models import FileEdit

    profile = profile_repository(REPO_DIR)
    patch = apply_edits_and_diff(
        REPO_DIR,
        profile.base_commit,
        [
            FileEdit(
                path="src/click/globals.py",
                search="def resolve_color_default(color: bool | None = None) -> bool | None:",
                replace="def resolve_color_default(color: bool | None = None) -> bool | None:\n    # noop marker",
            )
        ],
    )
    # One test always passes on base_commit, one fails -> quick_gate_check MUST reject.
    test_code = "def test_always_ok():\n    assert True\n\ndef test_fails():\n    assert False\n"
    ok, msg = quick_gate_check(
        repo_dir=REPO_DIR,
        base_commit=profile.base_commit,
        patch_diff=patch,
        test_rel_path="tests/test_partial_nop.py",
        test_code=test_code,
        fail_to_pass=[
            "tests/test_partial_nop.py::test_always_ok",
            "tests/test_partial_nop.py::test_fails",
        ],
        pass_to_pass_files=["tests/test_imports.py"],
        python_exe=sys.executable,
    )
    assert ok is False
    assert "test_always_ok" in msg


def test_extract_json_block_and_http_fallback_routing(monkeypatch):
    from task_factory.synthesizer import _call_llm_http_fallback, _extract_json_block

    wrapped = '```json\n{"title": "Test", "ok": true}\n```'
    assert json.loads(_extract_json_block(wrapped)) == {"title": "Test", "ok": True}

    calls: list[str] = []

    class _FakeResp:
        def __init__(self, data):
            self._data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    def _fake_post(url, **kwargs):
        calls.append(url)
        return _FakeResp({"content": [{"type": "text", "text": '{"ok": 1}'}]})

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr("task_factory.synthesizer.httpx.post", _fake_post)
    out = _call_llm_http_fallback("anthropic/claude-sonnet-4", [{"role": "user", "content": "hi"}])
    assert out == '{"ok": 1}'
    assert calls == ["https://api.anthropic.com/v1/messages"]


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_cleanroom_llm_synthesis_with_repair_loop(monkeypatch):
    from task_factory.synthesizer import synthesize_task_via_llm

    profile = profile_repository(REPO_DIR)
    variation = plan_variations(profile, count=1, seed=7)[0]
    # Target a lightweight module/file for a fast unit test of the 3-role + repair loop.
    variation.target_files = ["src/click/globals.py"]
    variation.suggested_test_files = ["tests/test_imports.py"]

    responses = iter(
        [
            # Role 1: Spec Architect
            json.dumps(
                {
                    "title": "Context Depth Helper",
                    "summary": "Expose get_context_depth helper.",
                    "instruction_md": "# Feature\nAdd `get_context_depth() -> int` in `click.globals`.",
                    "modified_symbols": ["click.globals.get_context_depth"],
                    "assumptions": ["Zero active contexts yields 0."],
                }
            ),
            # Role 2: Blind Test Author
            json.dumps(
                {
                    "test_rel_path": "tests/test_generated_depth.py",
                    "test_code": (
                        "from click.globals import get_context_depth\n\n"
                        "def test_context_depth():\n"
                        "    assert get_context_depth() == 0\n"
                    ),
                }
            ),
            # Role 3 (Attempt 0): broken implementation to trigger repair loop
            json.dumps(
                {
                    "edits": [
                        {
                            "path": "src/click/globals.py",
                            "search": "def pop_context() -> None:",
                            "replace": "def get_context_depth() -> int:\n    return 99\n\ndef pop_context() -> None:",
                        }
                    ]
                }
            ),
            # Role 3 (Attempt 1): repaired implementation
            json.dumps(
                {
                    "edits": [
                        {
                            "path": "src/click/globals.py",
                            "search": "def pop_context() -> None:",
                            "replace": "def get_context_depth() -> int:\n    return len(getattr(_local, 'stack', []))\n\ndef pop_context() -> None:",
                        }
                    ]
                }
            ),
        ]
    )
    seen_roles: list[str] = []

    def _fake_call_llm(model_name, messages):
        seen_roles.append(messages[0]["content"].splitlines()[0])
        return next(responses)

    monkeypatch.setattr("task_factory.synthesizer._call_llm", _fake_call_llm)
    spec = synthesize_task_via_llm(
        repo_dir=REPO_DIR,
        profile=profile,
        variation=variation,
        python_exe=sys.executable,
        model_name="mock/test-model",
        max_retries=2,
    )
    assert spec.repair_attempts == 1
    assert len(spec.repair_history) == 1
    assert len(seen_roles) == 4
    assert "Role 1" in seen_roles[0]
    assert "Role 2" in seen_roles[1]
    assert "Role 3" in seen_roles[2]
    assert "Role 3" in seen_roles[3]


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_planner_suggested_test_files_exist_in_click():
    profile = profile_repository(REPO_DIR)
    variations = plan_variations(profile, count=5, seed=42)
    for var in variations:
        assert len(var.suggested_test_files) >= 2
        for rel in var.suggested_test_files:
            assert (REPO_DIR / rel).is_file(), f"Missing mapped test file: {rel}"


@pytest.mark.skipif(not REPO_DIR.is_dir(), reason="Click baseline repo not cloned")
def test_benchmark_harness_and_dashboard_generation(monkeypatch, tmp_path: Path):
    from task_factory.benchmark import run_benchmark_suite
    from task_factory.dashboard import write_validation_dashboard
    from task_factory.models import FactoryRunSummary, FileEdit, TaskValidationReport
    from task_factory.synthesizer import apply_edits_and_diff

    profile = profile_repository(REPO_DIR)
    patch = apply_edits_and_diff(
        REPO_DIR,
        profile.base_commit,
        [
            FileEdit(
                path="src/click/globals.py",
                search="def pop_context() -> None:",
                replace="def get_depth_test_flag() -> bool:\n    return True\n\ndef pop_context() -> None:",
            )
        ],
    )
    spec = GeneratedTaskSpec(
        task_id="globals-depth-flag",
        title="Globals Depth Flag",
        subsystem="globals",
        feature_category="context_helper",
        difficulty="easy",
        summary="flag helper",
        instruction_md="# Feature\nAdd `get_depth_test_flag() -> bool` returning `True`.\n",
        target_files=["src/click/globals.py"],
        modified_symbols=["click.globals.get_depth_test_flag"],
        patch_diff=patch,
        test_rel_path="tests/test_globals_flag.py",
        test_code=(
            "from click.globals import get_depth_test_flag\n\n"
            "def test_flag_a():\n    assert get_depth_test_flag() is True\n\n"
            "def test_flag_b():\n    assert isinstance(get_depth_test_flag(), bool)\n"
        ),
        fail_to_pass=[
            "tests/test_globals_flag.py::test_flag_a",
            "tests/test_globals_flag.py::test_flag_b",
        ],
        pass_to_pass=["tests/test_imports.py::test_light_imports"],
        generator_mode="blueprint",
        generator_model="test",
    )
    monkeypatch.chdir(tmp_path)
    tasks_dir = Path("tasks")
    write_harbor_task(spec, profile, tasks_dir)

    # Mock LLM solver returning partial credit (passes test_flag_b, fails test_flag_a -> 0.5).
    monkeypatch.setattr(
        "task_factory.benchmark._call_llm",
        lambda model_name, messages: json.dumps(
            {
                "edits": [
                    {
                        "path": "src/click/globals.py",
                        "search": "def pop_context() -> None:",
                        "replace": "def get_depth_test_flag() -> bool:\n    return False\n\ndef pop_context() -> None:",
                    }
                ]
            }
        ),
    )
    bench = run_benchmark_suite(
        repo_dir=REPO_DIR,
        profile=profile,
        tasks_dir=tasks_dir,
        python_exe=sys.executable,
        models=["mock/partial-solver"],
    )
    by_agent = {a.agent_name: a for a in bench.agents}
    assert by_agent["nop"].mean_reward == 0.0
    assert by_agent["llm:mock/partial-solver"].mean_reward == 0.5
    assert by_agent["llm:mock/partial-solver"].partial_credit_count == 1
    assert by_agent["oracle"].mean_reward == 1.0

    summary = FactoryRunSummary(
        repo_url=profile.repo_url,
        base_commit=profile.base_commit,
        generator_mode="blueprint",
        generator_model="test",
        tasks_generated=1,
        tasks_validated=1,
        tasks_passed=1,
        variation_metrics={"unique_subsystems": 1, "max_instruction_jaccard": 0.0, "max_symbol_jaccard": 0.0},
        reports=[TaskValidationReport(task_id="globals-depth-flag", task_dir=str(tasks_dir / "globals-depth-flag"), harbor_lint_passed=True, overall_valid=True)],
    )
    dash_path = write_validation_dashboard(summary, tasks_dir, benchmark=bench)
    dash_html = dash_path.read_text(encoding="utf-8")
    assert "llm:mock/partial-solver" in dash_html
    assert "globals-depth-flag" in dash_html
    assert "0.5000" in dash_html




