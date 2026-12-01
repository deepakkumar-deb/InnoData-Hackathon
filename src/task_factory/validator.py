"""Validation matrix runner: Harbor lint, nop/oracle checks, repeatability, mutation, and Docker."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from typing import Any

from task_factory.models import GateResult, MutationReport, TaskValidationReport
from task_factory.mutator import run_mutation_testing
from task_factory.packager import run_harbor_lint


def evaluate_task_in_worktree(
    repo_dir: Path,
    base_commit: str,
    task_dir: Path,
    python_exe: str,
    patch_diff: str | None = None,
) -> tuple[dict[str, Any] | None, float, float, str]:
    """Clone `repo_dir` at `base_commit`, optionally apply `patch_diff`, and run `tests/grade.py`."""
    repo_dir = repo_dir.resolve()
    task_dir = task_dir.resolve()
    work_root = Path(tempfile.mkdtemp(prefix="tf_eval_"))
    started = time.perf_counter()
    try:
        work_repo = work_root / "app"
        logs_dir = work_root / "logs"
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

        if patch_diff is not None and patch_diff.strip():
            subprocess.run(
                ["git", "-C", str(work_repo), "apply", "-"],
                input=patch_diff,
                check=True,
                capture_output=True,
                text=True,
            )

        grade_script = task_dir / "tests" / "grade.py"
        env = {**os.environ, "PYTHONPATH": str(work_repo / "src")}
        proc = subprocess.run(
            [
                python_exe,
                str(grade_script),
                "--repo-dir",
                str(work_repo),
                "--tests-dir",
                str(task_dir / "tests"),
                "--logs-dir",
                str(logs_dir),
            ],
            cwd=str(work_repo),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        duration = round(time.perf_counter() - started, 3)

        details_path = logs_dir / "reward_details.json"
        reward_path = logs_dir / "reward.txt"
        tail = (proc.stdout + "\n" + proc.stderr)[-1000:].strip()
        if not details_path.is_file() or not reward_path.is_file():
            return None, -1.0, duration, tail

        details = json.loads(details_path.read_text(encoding="utf-8"))
        reward = float(reward_path.read_text(encoding="utf-8").strip())
        return details, reward, duration, tail[-800:].strip()
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


def _run_grade_in_worktree(
    repo_dir: Path,
    base_commit: str,
    task_dir: Path,
    mode: str,
    python_exe: str,
) -> GateResult:
    """Execute one isolated nop or oracle pass using tests/grade.py in a clean git clone."""
    patch_diff = (
        (task_dir / "solution" / "reference.patch").read_text(encoding="utf-8")
        if mode == "oracle"
        else None
    )
    details, reward, duration, tail = evaluate_task_in_worktree(
        repo_dir=repo_dir,
        base_commit=base_commit,
        task_dir=task_dir,
        python_exe=python_exe,
        patch_diff=patch_diff,
    )
    expected = 0.0 if mode == "nop" else 1.0

    if details is None:
        return GateResult(
            mode=mode,  # type: ignore[arg-type]
            passed_f2p=0,
            total_f2p=0,
            passed_p2p=0,
            total_p2p=0,
            reward=-1.0,
            expected_reward=expected,
            matched_expectation=False,
            duration_sec=duration,
            stdout_tail=tail,
        )

    if mode == "nop":
        matched = (
            reward == 0.0
            and details["pass_to_pass_passed"] == details["pass_to_pass_total"]
            and details["fail_to_pass_passed"] == 0
            and details["fail_to_pass_total"] > 0
        )
    else:
        matched = (
            reward == 1.0
            and details["pass_to_pass_passed"] == details["pass_to_pass_total"]
            and details["fail_to_pass_passed"] == details["fail_to_pass_total"]
            and details["fail_to_pass_total"] > 0
        )

    return GateResult(
        mode=mode,  # type: ignore[arg-type]
        passed_f2p=details["fail_to_pass_passed"],
        total_f2p=details["fail_to_pass_total"],
        passed_p2p=details["pass_to_pass_passed"],
        total_p2p=details["pass_to_pass_total"],
        reward=reward,
        expected_reward=expected,
        matched_expectation=matched,
        duration_sec=duration,
        stdout_tail=tail,
    )


def _run_harbor_docker(
    harbor_cmd: list[str] | str,
    task_dir: Path,
    agent: str,
    out_dir: Path,
) -> float | None:
    """Invoke `harbor run -p <task_dir> -a <agent> -k 1 -o <out_dir> --no-delete -y`."""
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = [harbor_cmd] if isinstance(harbor_cmd, str) else list(harbor_cmd)
    env = os.environ.copy()
    win_docker_bin = Path(r"C:\Program Files\Docker\Docker\resources\bin")
    if win_docker_bin.is_dir() and str(win_docker_bin) not in env.get("PATH", ""):
        env["PATH"] = f"{win_docker_bin}{os.pathsep}{env.get('PATH', '')}"
    proc = subprocess.run(
        [
            *prefix,
            "run",
            "-p",
            str(task_dir),
            "-a",
            agent,
            "-k",
            "1",
            "-o",
            str(out_dir),
            "--no-delete",
            "-y",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode != 0:
        return None
    reward_files = sorted(
        out_dir.rglob("reward.txt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for reward_file in reward_files:
        try:
            return float(reward_file.read_text(encoding="utf-8").strip())
        except ValueError:
            continue
    return None


def validate_task_package(
    repo_dir: Path,
    base_commit: str,
    task_dir: Path,
    python_exe: str,
    repeat: int = 2,
    run_mutate: bool = True,
    use_docker: bool = False,
    harbor_exe: str | list[str] | None = None,
    docker_out_dir: Path | None = None,
) -> TaskValidationReport:
    """Run full Harbor lint, nop/oracle validation, repeatability, and AST mutation checks."""
    task_dir = task_dir.resolve()
    task_id = task_dir.name

    findings = run_harbor_lint(task_dir)
    lint_messages = [f"{f.rule.value}: {f.message}" for f in findings]
    lint_ok = len(findings) == 0

    nop_runs: list[GateResult] = []
    oracle_runs: list[GateResult] = []
    for _ in range(repeat):
        nop_runs.append(_run_grade_in_worktree(repo_dir, base_commit, task_dir, "nop", python_exe))
        oracle_runs.append(
            _run_grade_in_worktree(repo_dir, base_commit, task_dir, "oracle", python_exe)
        )

    repeatable_nop = bool(nop_runs) and all(r.matched_expectation for r in nop_runs)
    repeatable_oracle = bool(oracle_runs) and all(r.matched_expectation for r in oracle_runs)

    mutation_report: MutationReport | None = None
    if run_mutate:
        patch_diff = (task_dir / "solution" / "reference.patch").read_text(encoding="utf-8")
        meta = json.loads((task_dir / "tests" / "task_test_meta.json").read_text(encoding="utf-8"))
        test_rel_path = meta["test_rel_path"]
        test_file = task_dir / "tests" / Path(test_rel_path).name
        test_code = test_file.read_text(encoding="utf-8")
        fail_to_pass = json.loads(
            (task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8")
        )
        mutation_report = run_mutation_testing(
            repo_dir=repo_dir,
            base_commit=base_commit,
            patch_diff=patch_diff,
            test_rel_path=test_rel_path,
            test_code=test_code,
            fail_to_pass=fail_to_pass,
            python_exe=python_exe,
            task_id=task_id,
        )

    docker_nop: float | None = None
    docker_oracle: float | None = None
    notes: list[str] = []
    if use_docker:
        cmd_prefix: list[str] | str = harbor_exe or [python_exe, "-m", "harbor.cli.main"]
        base_out = docker_out_dir or (task_dir.parent / ".harbor_validation")
        docker_nop = _run_harbor_docker(cmd_prefix, task_dir, "nop", base_out / task_id / "nop")
        docker_oracle = _run_harbor_docker(
            cmd_prefix, task_dir, "oracle", base_out / task_id / "oracle"
        )
        if docker_nop != 0.0 or docker_oracle != 1.0:
            notes.append(
                f"Docker Harbor validation mismatch or error (nop={docker_nop}, oracle={docker_oracle})."
            )

    mutation_ok = (
        True
        if mutation_report is None
        else (mutation_report.total_mutants == 0 or mutation_report.mutation_score >= 0.6)
    )
    docker_ok = True if not use_docker else (docker_nop == 0.0 and docker_oracle == 1.0)
    overall_valid = lint_ok and repeatable_nop and repeatable_oracle and mutation_ok and docker_ok

    return TaskValidationReport(
        task_id=task_id,
        task_dir=str(task_dir),
        harbor_lint_passed=lint_ok,
        harbor_lint_findings=lint_messages,
        nop_runs=nop_runs,
        oracle_runs=oracle_runs,
        repeatable_nop=repeatable_nop,
        repeatable_oracle=repeatable_oracle,
        docker_nop_reward=docker_nop,
        docker_oracle_reward=docker_oracle,
        mutation_report=mutation_report,
        overall_valid=overall_valid,
        notes=notes,
    )
