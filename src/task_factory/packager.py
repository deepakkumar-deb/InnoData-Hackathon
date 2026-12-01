"""Harbor v0.25.x compliant task package writer and linter integration."""

from __future__ import annotations

import json
from pathlib import Path

from harbor.lint import lint_task
from harbor.lint.models import DEFAULT_RULES, LintFinding
from harbor.models.task.config import TaskConfig

from task_factory.models import GeneratedTaskSpec, RepoProfile


_GRADE_PY = '''"""Harbor & local verifier grading script computing SWE-bench style rewards.

Reward policy (per Innodata AI Hackathon specification):
- If any pass_to_pass regression test fails -> 0.0
- Else if all fail_to_pass feature tests pass -> 1.0
- Else -> fraction of passing fail_to_pass tests
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import pytest


class _OutcomeCollector:
    def __init__(self) -> None:
        self.outcomes: dict[str, str] = {}

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        nodeid = report.nodeid
        if report.when == "setup":
            if report.failed:
                self.outcomes[nodeid] = "failed"
            elif report.skipped:
                self.outcomes.setdefault(nodeid, "skipped")
        elif report.when == "call":
            if report.failed:
                self.outcomes[nodeid] = "failed"
            elif report.skipped:
                self.outcomes[nodeid] = "skipped"
            elif report.passed:
                self.outcomes[nodeid] = "passed"
        elif report.when == "teardown" and report.failed:
            self.outcomes[nodeid] = "failed"


def _write_reward(logs_dir: Path, reward: float, details: dict) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / "reward.txt").write_text(f"{reward}\\n", encoding="utf-8", newline="\\n")
    (logs_dir / "reward_details.json").write_text(
        json.dumps(details, indent=2) + "\\n",
        encoding="utf-8",
        newline="\\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-dir", default="/app")
    parser.add_argument("--tests-dir", default="/tests")
    parser.add_argument("--logs-dir", default="/logs/verifier")
    args = parser.parse_args()

    repo_dir = Path(args.repo_dir).resolve()
    tests_dir = Path(args.tests_dir).resolve()
    logs_dir = Path(args.logs_dir).resolve()

    src_dir = repo_dir / "src"
    if src_dir.is_dir() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    # Stage feature test file(s) from /tests into the repo test tree for grading only.
    copied_files: list[Path] = []
    feature_meta_file = tests_dir / "task_test_meta.json"
    feature_rel_path = "tests/test_generated_feature.py"
    if feature_meta_file.is_file():
        meta = json.loads(feature_meta_file.read_text(encoding="utf-8"))
        feature_rel_path = meta.get("test_rel_path", feature_rel_path)

    src_feature_test = tests_dir / Path(feature_rel_path).name
    if not src_feature_test.is_file():
        src_feature_test = tests_dir / "test_feature.py"

    dst_feature_test = repo_dir / feature_rel_path
    if src_feature_test.is_file():
        dst_feature_test.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_feature_test, dst_feature_test)
        copied_files.append(dst_feature_test)

    fail_to_pass: list[str] = json.loads(
        (tests_dir / "fail_to_pass.json").read_text(encoding="utf-8")
    )
    pass_to_pass: list[str] = json.loads(
        (tests_dir / "pass_to_pass.json").read_text(encoding="utf-8")
    )

    targets: list[str] = []
    seen: set[str] = set()
    for nodeid in [*fail_to_pass, *pass_to_pass]:
        if nodeid not in seen:
            seen.add(nodeid)
            targets.append(nodeid)

    collector = _OutcomeCollector()
    prev_cwd = Path.cwd()
    try:
        os.chdir(repo_dir)
        pytest_args = [
            "--rootdir",
            str(repo_dir),
            "-c",
            str(repo_dir / "pyproject.toml"),
            "-q",
            "--tb=short",
            *targets,
        ]
        exit_code = int(pytest.main(pytest_args, plugins=[collector]))
    finally:
        os.chdir(prev_cwd)
        for path in copied_files:
            path.unlink(missing_ok=True)

    f2p_passed = [nid for nid in fail_to_pass if collector.outcomes.get(nid) == "passed"]
    f2p_failed = [nid for nid in fail_to_pass if collector.outcomes.get(nid) != "passed"]
    p2p_passed = [
        nid for nid in pass_to_pass if collector.outcomes.get(nid) in ("passed", "skipped")
    ]
    p2p_failed = [
        nid
        for nid in pass_to_pass
        if collector.outcomes.get(nid) not in ("passed", "skipped")
    ]

    if not fail_to_pass:
        reward = 0.0
    elif p2p_failed:
        reward = 0.0
    elif len(f2p_passed) == len(fail_to_pass):
        reward = 1.0
    else:
        reward = round(len(f2p_passed) / len(fail_to_pass), 4)

    details = {
        "pytest_exit_code": exit_code,
        "fail_to_pass_total": len(fail_to_pass),
        "fail_to_pass_passed": len(f2p_passed),
        "fail_to_pass_failed": f2p_failed,
        "pass_to_pass_total": len(pass_to_pass),
        "pass_to_pass_passed": len(p2p_passed),
        "pass_to_pass_failed": p2p_failed,
        "reward": reward,
    }
    _write_reward(logs_dir, reward, details)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _toml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _render_task_toml(spec: GeneratedTaskSpec, profile: RepoProfile) -> str:
    keywords = json.dumps(
        [profile.repo_name, spec.subsystem, spec.feature_category, spec.difficulty]
    )
    return "\n".join(
        [
            'schema_version = "1.4"',
            'artifacts = ["/app/src"]',
            "",
            "[task]",
            f"name = {_toml_quote(f'innodata/{profile.repo_name}__{spec.task_id}')}",
            'version = "0.1.0"',
            f"description = {_toml_quote(spec.title)}",
            'authors = [{ name = "Deepak Kumar", email = "deepakk51688@gmail.com" }, { name = "Shivansh Gautam" }]',
            f"keywords = {keywords}",
            "",
            "[metadata]",
            f"repo = {_toml_quote(profile.repo_url)}",
            f"base_commit = {_toml_quote(profile.base_commit)}",
            f"tag = {_toml_quote(profile.tag_or_ref)}",
            f"difficulty = {_toml_quote(spec.difficulty)}",
            'category = "feature-development"',
            f"subsystem = {_toml_quote(spec.subsystem)}",
            f"feature_category = {_toml_quote(spec.feature_category)}",
            'license = "BSD-3-Clause"',
            f"generator_mode = {_toml_quote(spec.generator_mode)}",
            f"generator_model = {_toml_quote(spec.generator_model)}",
            "",
            "[verifier]",
            "timeout_sec = 300.0",
            'environment_mode = "separate"',
            "",
            "[agent]",
            "timeout_sec = 600.0",
            "",
            "[environment]",
            "build_timeout_sec = 600.0",
            'network_mode = "public"',
            "",
        ]
    )


def _render_dockerfile(profile: RepoProfile) -> str:
    return "\n".join(
        [
            "FROM python:3.12-slim",
            "",
            "RUN apt-get update && apt-get install -y --no-install-recommends \\",
            "    git \\",
            "    && rm -rf /var/lib/apt/lists/*",
            "",
            "WORKDIR /app",
            "",
            f"RUN git clone --no-checkout {profile.repo_url} /app \\",
            f"    && git -C /app fetch --depth 1 origin {profile.base_commit} \\",
            "    && git -C /app checkout --quiet FETCH_HEAD",
            "",
            "RUN pip install --no-cache-dir flit-core==3.12.0 pytest==9.2.0 \\",
            "    && pip install --no-cache-dir --no-build-isolation --no-deps -e .",
            "",
        ]
    )


def _write_lf(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    path.write_text(normalized, encoding="utf-8", newline="\n")


def write_harbor_task(
    spec: GeneratedTaskSpec,
    profile: RepoProfile,
    output_dir: Path,
) -> Path:
    """Write a complete Harbor v0.25.x task package directory with LF line endings."""
    task_dir = (output_dir / spec.task_id).resolve()
    task_dir.mkdir(parents=True, exist_ok=True)

    task_toml_text = _render_task_toml(spec, profile)
    # Validate TOML directly against Harbor's TaskConfig schema before writing.
    TaskConfig.model_validate_toml(task_toml_text)

    _write_lf(task_dir / "task.toml", task_toml_text)
    _write_lf(task_dir / "instruction.md", spec.instruction_md)
    _write_lf(task_dir / "environment" / "Dockerfile", _render_dockerfile(profile))

    _write_lf(task_dir / "solution" / "reference.patch", spec.patch_diff)
    _write_lf(
        task_dir / "solution" / "solve.sh",
        "\n".join(
            [
                "#!/bin/bash",
                "set -euo pipefail",
                "cd /app",
                "git apply /solution/reference.patch",
            ]
        ),
    )

    test_filename = Path(spec.test_rel_path).name
    _write_lf(task_dir / "tests" / test_filename, spec.test_code)
    _write_lf(
        task_dir / "tests" / "task_test_meta.json",
        json.dumps({"test_rel_path": spec.test_rel_path}, indent=2),
    )
    _write_lf(
        task_dir / "tests" / "fail_to_pass.json",
        json.dumps(spec.fail_to_pass, indent=2),
    )
    _write_lf(
        task_dir / "tests" / "pass_to_pass.json",
        json.dumps(spec.pass_to_pass, indent=2),
    )
    _write_lf(task_dir / "tests" / "grade.py", _GRADE_PY)
    _write_lf(
        task_dir / "tests" / "test.sh",
        "\n".join(
            [
                "#!/bin/bash",
                "set -euo pipefail",
                "cd /app",
                "python3 /tests/grade.py --repo-dir /app --tests-dir /tests --logs-dir /logs/verifier",
            ]
        ),
    )
    _write_lf(
        task_dir / "task_provenance.json",
        spec.model_dump_json(indent=2),
    )

    return task_dir


def run_harbor_lint(task_dir: Path) -> list[LintFinding]:
    """Run Harbor v0.25.x default static linter checks on a generated task directory."""
    return lint_task(task_dir, selected_rules=DEFAULT_RULES)
