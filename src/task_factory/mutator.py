"""AST-based mutation testing engine for validating generated feature test suites."""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from task_factory.models import MutantResult, MutationReport


@dataclass
class _CandidateMutant:
    file_path: str
    line: int
    operator: str
    description: str
    start_line: int
    start_col: int
    end_line: int
    end_col: int
    replacement: str


def extract_modified_lines_from_patch(patch_diff: str) -> dict[str, set[int]]:
    """Parse a unified git diff and return added/modified 1-based line numbers per file."""
    modified: dict[str, set[int]] = {}
    current_file: str | None = None
    cur_new_line = 0
    in_hunk = False

    for line in patch_diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            modified.setdefault(current_file, set())
            in_hunk = False
        elif line.startswith("@@ ") and current_file is not None:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if match:
                cur_new_line = int(match.group(1))
                in_hunk = True
        elif in_hunk and current_file is not None:
            if line.startswith("+") and not line.startswith("+++"):
                modified[current_file].add(cur_new_line)
                cur_new_line += 1
            elif line.startswith("-") and not line.startswith("---"):
                continue
            else:
                cur_new_line += 1

    return modified


def _byte_slice_replace(
    source: str,
    start_line: int,
    start_col: int,
    end_line: int,
    end_col: int,
    replacement: str,
) -> str:
    """Replace an AST span using exact UTF-8 byte column offsets."""
    lines = source.splitlines(keepends=True)
    prefix_lines = "".join(lines[: start_line - 1])
    suffix_lines = "".join(lines[end_line:])

    if start_line == end_line:
        line_bytes = lines[start_line - 1].encode("utf-8")
        new_mid = (
            line_bytes[:start_col].decode("utf-8")
            + replacement
            + line_bytes[end_col:].decode("utf-8")
        )
    else:
        first_bytes = lines[start_line - 1].encode("utf-8")
        last_bytes = lines[end_line - 1].encode("utf-8")
        new_mid = (
            first_bytes[:start_col].decode("utf-8")
            + replacement
            + last_bytes[end_col:].decode("utf-8")
        )

    return prefix_lines + new_mid + suffix_lines


def _collect_ast_mutants(
    source: str,
    rel_file: str,
    target_lines: set[int],
    max_mutants: int = 8,
) -> list[_CandidateMutant]:
    tree = ast.parse(source, filename=rel_file)
    candidates: list[_CandidateMutant] = []

    def add(node: ast.AST, operator: str, desc: str, replacement: str) -> None:
        if (
            node.lineno in target_lines
            and hasattr(node, "end_lineno")
            and node.end_lineno is not None
            and node.end_col_offset is not None
        ):
            candidates.append(
                _CandidateMutant(
                    file_path=rel_file,
                    line=node.lineno,
                    operator=operator,
                    description=desc,
                    start_line=node.lineno,
                    start_col=node.col_offset,
                    end_line=node.end_lineno,
                    end_col=node.end_col_offset,
                    replacement=replacement,
                )
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.If) and node.test.lineno in target_lines:
            orig = ast.unparse(node.test)
            add(
                node.test,
                "negate_branch",
                f"Negate if condition: `{orig}` -> `not ({orig})`",
                f"not ({orig})",
            )
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and node.lineno in target_lines:
            op = node.ops[0]
            op_map = {
                ast.Eq: "!=",
                ast.NotEq: "==",
                ast.Lt: ">=",
                ast.LtE: ">",
                ast.Gt: "<=",
                ast.GtE: "<",
                ast.Is: "is not",
                ast.IsNot: "is",
                ast.In: "not in",
                ast.NotIn: "in",
            }
            for cls, flipped in op_map.items():
                if isinstance(op, cls):
                    left = ast.unparse(node.left)
                    right = ast.unparse(node.comparators[0])
                    add(
                        node,
                        "flip_comparison",
                        f"Swap comparison: `{ast.unparse(node)}` -> `{left} {flipped} {right}`",
                        f"({left} {flipped} {right})",
                    )
                    break
        elif isinstance(node, ast.BoolOp) and node.lineno in target_lines:
            if isinstance(node.op, ast.And):
                joined = " or ".join(f"({ast.unparse(v)})" for v in node.values)
                add(node, "flip_bool_op", "Replace `and` with `or`", f"({joined})")
            elif isinstance(node.op, ast.Or):
                joined = " and ".join(f"({ast.unparse(v)})" for v in node.values)
                add(node, "flip_bool_op", "Replace `or` with `and`", f"({joined})")
        elif isinstance(node, ast.Raise) and node.lineno in target_lines:
            add(node, "drop_raise", f"Suppress exception raise: `{ast.unparse(node)}` -> `pass`", "pass")
        elif isinstance(node, ast.Constant) and node.lineno in target_lines:
            if isinstance(node.value, bool):
                flipped = "False" if node.value else "True"
                add(node, "flip_bool", f"Flip boolean constant `{node.value}` -> `{flipped}`", flipped)
            elif isinstance(node.value, int) and node.value in (0, 1, 2, 4, 6):
                perturbed = node.value + 1
                add(node, "perturb_int", f"Perturb int `{node.value}` -> `{perturbed}`", str(perturbed))

    # Deduplicate by (line, operator) while keeping diverse operators across lines.
    deduped: list[_CandidateMutant] = []
    seen_keys: set[tuple[int, str]] = set()
    for cand in candidates:
        key = (cand.line, cand.operator)
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append(cand)
        if len(deduped) >= max_mutants:
            break
    return deduped


def run_mutation_testing(
    repo_dir: Path,
    base_commit: str,
    patch_diff: str,
    test_rel_path: str,
    test_code: str,
    fail_to_pass: list[str],
    python_exe: str,
    task_id: str,
    max_mutants: int = 8,
) -> MutationReport:
    """Apply `patch_diff` in a clean temp workspace, generate AST mutants on changed lines,
    and verify whether `fail_to_pass` tests kill each mutant.
    """
    modified_lines = extract_modified_lines_from_patch(patch_diff)
    work_root = Path(tempfile.mkdtemp(prefix="tf_mutate_"))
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
        subprocess.run(
            ["git", "-C", str(work_repo), "apply", "-"],
            input=patch_diff,
            check=True,
            capture_output=True,
            text=True,
        )

        test_file = work_repo / test_rel_path
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(test_code, encoding="utf-8", newline="\n")

        all_candidates: list[_CandidateMutant] = []
        for rel_file, lines in modified_lines.items():
            if not rel_file.endswith(".py") or not lines:
                continue
            target_path = work_repo / rel_file
            if not target_path.is_file():
                continue
            source = target_path.read_text(encoding="utf-8")
            all_candidates.extend(
                _collect_ast_mutants(source, rel_file, lines, max_mutants=max_mutants)
            )
        all_candidates = all_candidates[:max_mutants]

        results: list[MutantResult] = []
        env = {**os.environ, "PYTHONPATH": str(work_repo / "src")}

        for idx, cand in enumerate(all_candidates, start=1):
            target_path = work_repo / cand.file_path
            original_source = target_path.read_text(encoding="utf-8")
            mutated_source = _byte_slice_replace(
                original_source,
                cand.start_line,
                cand.start_col,
                cand.end_line,
                cand.end_col,
                cand.replacement,
            )
            mutant_id = f"M{idx:02d}"
            try:
                ast.parse(mutated_source)
            except SyntaxError:
                results.append(
                    MutantResult(
                        mutant_id=mutant_id,
                        file_path=cand.file_path,
                        line=cand.line,
                        operator=cand.operator,
                        description=cand.description,
                        killed=False,
                        status="error",
                    )
                )
                continue

            try:
                target_path.write_text(mutated_source, encoding="utf-8", newline="\n")
                proc = subprocess.run(
                    [python_exe, "-m", "pytest", *fail_to_pass, "-q"],
                    cwd=str(work_repo),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                killed = proc.returncode != 0
                results.append(
                    MutantResult(
                        mutant_id=mutant_id,
                        file_path=cand.file_path,
                        line=cand.line,
                        operator=cand.operator,
                        description=cand.description,
                        killed=killed,
                        status="killed" if killed else "survived",
                    )
                )
            except subprocess.TimeoutExpired:
                results.append(
                    MutantResult(
                        mutant_id=mutant_id,
                        file_path=cand.file_path,
                        line=cand.line,
                        operator=cand.operator,
                        description=cand.description,
                        killed=True,
                        status="timeout",
                    )
                )
            finally:
                target_path.write_text(original_source, encoding="utf-8", newline="\n")

        killed_count = sum(1 for r in results if r.killed)
        error_count = sum(1 for r in results if r.status == "error")
        effective_total = max(len(results) - error_count, 0)
        survived_count = sum(1 for r in results if r.status == "survived")
        score = round(killed_count / effective_total, 4) if effective_total else 0.0

        return MutationReport(
            task_id=task_id,
            total_mutants=len(results),
            killed_mutants=killed_count,
            survived_mutants=survived_count,
            error_mutants=error_count,
            mutation_score=score,
            mutants=results,
        )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)
