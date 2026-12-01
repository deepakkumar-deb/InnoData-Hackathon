"""AST and test-suite profiler for Python repositories (targeting pallets/click)."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from task_factory.models import ModuleProfile, RepoProfile, SymbolInfo


def _run_git(repo_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _first_docstring_line(node: ast.AST) -> str:
    doc = ast.get_docstring(node)  # type: ignore[arg-type]
    if not doc:
        return ""
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:140]
    return ""


def _parse_module_symbols(file_path: Path, rel_path: str, import_name: str) -> ModuleProfile:
    text = file_path.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(file_path))
    symbols: list[SymbolInfo] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                child.name
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            bases = [ast.unparse(base) for base in node.bases]
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="class",
                    module_path=rel_path,
                    lineno=node.lineno,
                    end_lineno=node.end_lineno or node.lineno,
                    methods=methods,
                    bases=bases,
                    docstring_summary=_first_docstring_line(node),
                )
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="function",
                    module_path=rel_path,
                    lineno=node.lineno,
                    end_lineno=node.end_lineno or node.lineno,
                    docstring_summary=_first_docstring_line(node),
                )
            )

    return ModuleProfile(
        rel_path=rel_path,
        import_name=import_name,
        line_count=len(text.splitlines()),
        symbols=symbols,
    )


def _discover_test_imports(test_file: Path) -> set[str]:
    text = test_file.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(text, filename=str(test_file))
    except SyntaxError:
        return set()

    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    return imported


def _infer_extension_surfaces(modules: list[ModuleProfile]) -> dict[str, list[str]]:
    surfaces: dict[str, list[str]] = {
        "parameter_parsing_and_constraints": [],
        "type_conversion_and_validation": [],
        "help_and_terminal_formatting": [],
        "decorators_and_command_composition": [],
        "shell_completion_and_testing": [],
    }
    for mod in modules:
        name = Path(mod.rel_path).stem
        if name in {"core", "parser"}:
            surfaces["parameter_parsing_and_constraints"].append(mod.rel_path)
        elif name in {"types", "exceptions"}:
            surfaces["type_conversion_and_validation"].append(mod.rel_path)
        elif name in {"formatting", "termui", "_textwrap"}:
            surfaces["help_and_terminal_formatting"].append(mod.rel_path)
        elif name in {"decorators", "globals", "utils"}:
            surfaces["decorators_and_command_composition"].append(mod.rel_path)
        elif name in {"shell_completion", "testing"}:
            surfaces["shell_completion_and_testing"].append(mod.rel_path)
    return {k: v for k, v in surfaces.items() if v}


def profile_repository(repo_dir: Path, python_exe: str | None = None) -> RepoProfile:
    """Profile a local git repository using git metadata and Python AST analysis."""
    repo_dir = repo_dir.resolve()
    base_commit = _run_git(repo_dir, "rev-parse", "HEAD")
    try:
        tag_or_ref = _run_git(repo_dir, "describe", "--tags", "--exact-match")
    except subprocess.CalledProcessError:
        tag_or_ref = _run_git(repo_dir, "rev-parse", "--abbrev-ref", "HEAD")
    try:
        repo_url = _run_git(repo_dir, "remote", "get-url", "origin")
    except subprocess.CalledProcessError:
        repo_url = str(repo_dir)

    src_root = repo_dir / "src"
    if not src_root.is_dir():
        src_root = repo_dir

    tests_root = repo_dir / "tests"
    all_test_files: list[str] = []
    test_import_map: dict[str, set[str]] = {}
    if tests_root.is_dir():
        for test_path in sorted(tests_root.rglob("test_*.py")):
            if "typing" in test_path.parts:
                continue
            rel = test_path.relative_to(repo_dir).as_posix()
            all_test_files.append(rel)
            test_import_map[rel] = _discover_test_imports(test_path)

    modules: list[ModuleProfile] = []
    for py_file in sorted(src_root.rglob("*.py")):
        rel_path = py_file.relative_to(repo_dir).as_posix()
        rel_src = py_file.relative_to(src_root)
        parts = list(rel_src.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        import_name = ".".join(parts) if parts else py_file.stem
        mod_profile = _parse_module_symbols(py_file, rel_path, import_name)

        stem = py_file.stem.lstrip("_")
        mapped: list[str] = []
        for test_rel, imports in test_import_map.items():
            if (
                import_name in imports
                or stem in Path(test_rel).stem
                or any(imp.endswith(f".{stem}") for imp in imports)
            ):
                mapped.append(test_rel)
        if not mapped and all_test_files:
            mapped = [t for t in all_test_files if "basic" in t or "commands" in t][:2]
        mod_profile.mapped_test_files = sorted(set(mapped))
        modules.append(mod_profile)

    baseline_test_count = 0
    if python_exe and tests_root.is_dir():
        proc = subprocess.run(
            [python_exe, "-m", "pytest", "tests", "--collect-only", "-q"],
            cwd=str(repo_dir),
            env={**dict(__import__("os").environ), "PYTHONPATH": str(src_root)},
            capture_output=True,
            text=True,
        )
        for line in proc.stdout.splitlines():
            if "tests collected" in line or "selected" in line:
                for token in line.split():
                    if token.isdigit():
                        baseline_test_count = int(token)
                        break

    return RepoProfile(
        repo_url=repo_url,
        repo_name=repo_dir.name,
        local_path=str(repo_dir),
        base_commit=base_commit,
        tag_or_ref=tag_or_ref,
        modules=modules,
        all_test_files=all_test_files,
        baseline_test_count=baseline_test_count,
        extension_surfaces=_infer_extension_surfaces(modules),
    )
