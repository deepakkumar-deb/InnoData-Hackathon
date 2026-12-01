"""Harbor & local verifier grading script computing SWE-bench style rewards.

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
    (logs_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8", newline="\n")
    (logs_dir / "reward_details.json").write_text(
        json.dumps(details, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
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
