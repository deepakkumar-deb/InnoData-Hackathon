"""Command-line interface for the Innodata Harbor v0.25.x Coding Task Factory."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Literal

import typer
from rich.console import Console
from rich.table import Table

from task_factory.benchmark import run_benchmark_suite
from task_factory.blueprint_driver import synthesize_task_from_blueprint
from task_factory.dashboard import write_validation_dashboard
from task_factory.models import FactoryRunSummary, GeneratedTaskSpec, TaskValidationReport
from task_factory.packager import write_harbor_task
from task_factory.planner import check_substantive_variation, plan_variations
from task_factory.profiler import profile_repository
from task_factory.synthesizer import detect_available_llm_model, synthesize_task_via_llm
from task_factory.validator import validate_task_package

app = typer.Typer(
    name="task-factory",
    help="Automated Harbor v0.25.x coding task factory for Innodata AI Hackathon.",
    no_args_is_help=True,
)
console = Console()


def _resolve_mode_and_model(
    mode: Literal["auto", "llm", "blueprint"], model: str | None
) -> tuple[Literal["llm", "blueprint"], str]:
    if mode == "blueprint":
        return "blueprint", "ast-blueprint-catalog-v1"
    if mode == "llm":
        chosen = model or detect_available_llm_model()
        if not chosen:
            raise typer.BadParameter(
                "LLM mode requested, but no provider API key was found in environment "
                "(ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY) "
                "and no --model was passed."
            )
        return "llm", chosen
    # auto mode
    if model:
        return "llm", model
    detected = detect_available_llm_model()
    if detected:
        return "llm", detected
    return "blueprint", "ast-blueprint-catalog-v1"


def _find_harbor_exe() -> list[str]:
    """Run Harbor via `python -m harbor.cli.main` to avoid Windows `.exe` shim blocks."""
    return [sys.executable, "-m", "harbor.cli.main"]


@app.command()
def profile(
    repo: Path = typer.Option(Path("repos/click"), help="Path to local target git repo."),
    out: Path | None = typer.Option(None, help="Optional path to write profile JSON."),
) -> None:
    """Profile a target repository using git metadata and Python AST analysis."""
    repo_profile = profile_repository(repo, python_exe=sys.executable)
    table = Table(title=f"Repository Profile: {repo_profile.repo_name}")
    table.add_column("Module")
    table.add_column("Lines", justify="right")
    table.add_column("Symbols", justify="right")
    table.add_column("Mapped Tests", justify="right")
    for mod in repo_profile.modules:
        table.add_row(
            mod.rel_path,
            str(mod.line_count),
            str(len(mod.symbols)),
            str(len(mod.mapped_test_files)),
        )
    console.print(table)
    console.print(
        f"Base Commit: [bold]{repo_profile.base_commit}[/bold] "
        f"({repo_profile.tag_or_ref}) | Baseline Tests Collected: {repo_profile.baseline_test_count}"
    )
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(repo_profile.model_dump_json(indent=2), encoding="utf-8", newline="\n")
        console.print(f"Wrote profile to {out}")


@app.command()
def generate(
    repo: Path = typer.Option(Path("repos/click"), help="Path to local target git repo."),
    out: Path = typer.Option(Path("generated_tasks"), help="Output directory for Harbor tasks."),
    count: int = typer.Option(5, min=1, help="Number of distinct tasks to generate."),
    seed: int = typer.Option(42, help="Deterministic planner seed."),
    mode: Literal["auto", "llm", "blueprint"] = typer.Option(
        "auto", help="Generation mode: auto (LLM if key set, else blueprint), llm, or blueprint."
    ),
    model: str | None = typer.Option(None, help="LiteLLM model identifier for LLM mode."),
) -> None:
    """Generate substantively distinct Harbor v0.25.x feature task packages."""
    resolved_mode, resolved_model = _resolve_mode_and_model(mode, model)
    repo_profile = profile_repository(repo, python_exe=sys.executable)
    variations = plan_variations(repo_profile, count=count, seed=seed)

    console.print(
        f"Generating {len(variations)} tasks for [bold]{repo_profile.repo_name}[/bold] "
        f"@{repo_profile.base_commit[:12]} using mode=[cyan]{resolved_mode}[/cyan] ({resolved_model})"
    )

    generated: list[GeneratedTaskSpec] = []
    out.mkdir(parents=True, exist_ok=True)
    for var in variations:
        if resolved_mode == "llm":
            spec = synthesize_task_via_llm(
                repo_dir=repo,
                profile=repo_profile,
                variation=var,
                python_exe=sys.executable,
                model_name=resolved_model,
            )
        else:
            spec = synthesize_task_from_blueprint(
                repo_dir=repo,
                profile=repo_profile,
                variation=var,
                python_exe=sys.executable,
            )
        task_dir = write_harbor_task(spec, repo_profile, out)
        generated.append(spec)
        console.print(
            f"  [green]✓[/green] {spec.task_id} -> {task_dir} "
            f"(f2p={len(spec.fail_to_pass)}, p2p={len(spec.pass_to_pass)})"
        )

    variation_metrics = check_substantive_variation(generated)
    (out / "variation_report.json").write_text(
        json.dumps(variation_metrics, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    console.print(
        f"Variation Verified: [bold]{variation_metrics['substantive_variation_verified']}[/bold] "
        f"(subsystems={variation_metrics['unique_subsystems']}/{len(generated)}, "
        f"max_instruction_jaccard={variation_metrics['max_instruction_jaccard']})"
    )


@app.command()
def validate(
    repo: Path = typer.Option(Path("repos/click"), help="Path to local target git repo."),
    tasks_dir: Path = typer.Option(
        Path("generated_tasks"), help="Directory containing Harbor task packages."
    ),
    repeat: int = typer.Option(2, min=1, help="Number of clean nop/oracle runs per task."),
    mutate: bool = typer.Option(True, help="Run AST mutation testing on each task."),
    docker: bool = typer.Option(
        False, help="Also execute native `harbor run -a nop/oracle` inside Docker."
    ),
) -> None:
    """Run Harbor lint, nop/oracle validation matrix, repeatability, and AST mutation testing."""
    repo_profile = profile_repository(repo)
    harbor_exe = _find_harbor_exe()
    task_dirs = sorted(
        p for p in tasks_dir.iterdir() if p.is_dir() and (p / "task.toml").is_file()
    )
    if not task_dirs:
        raise typer.BadParameter(f"No Harbor task directories found in {tasks_dir}")

    reports: list[TaskValidationReport] = []
    specs: list[GeneratedTaskSpec] = []
    for tdir in task_dirs:
        prov = tdir / "task_provenance.json"
        if prov.is_file():
            specs.append(GeneratedTaskSpec.model_validate_json(prov.read_text(encoding="utf-8")))
        report = validate_task_package(
            repo_dir=repo,
            base_commit=repo_profile.base_commit,
            task_dir=tdir,
            python_exe=sys.executable,
            repeat=repeat,
            run_mutate=mutate,
            use_docker=docker,
            harbor_exe=harbor_exe,
        )
        reports.append(report)

    table = Table(title="Harbor Task Validation Matrix")
    table.add_column("Task ID")
    table.add_column("Lint")
    table.add_column("nop (expect 0.0)")
    table.add_column("oracle (expect 1.0)")
    table.add_column("Mutation Score")
    if docker:
        table.add_column("Docker (nop/orc)")
    table.add_column("Status")

    for r in reports:
        nop_str = "/".join(str(x.reward) for x in r.nop_runs)
        orc_str = "/".join(str(x.reward) for x in r.oracle_runs)
        mut_str = (
            f"{r.mutation_report.killed_mutants}/{r.mutation_report.total_mutants} "
            f"({r.mutation_report.mutation_score:.0%})"
            if r.mutation_report
            else "skipped"
        )
        row_cells = [
            r.task_id,
            "PASS" if r.harbor_lint_passed else "FAIL",
            f"{nop_str} ({'OK' if r.repeatable_nop else 'FAIL'})",
            f"{orc_str} ({'OK' if r.repeatable_oracle else 'FAIL'})",
            mut_str,
        ]
        if docker:
            row_cells.append(f"{r.docker_nop_reward} / {r.docker_oracle_reward}")
        row_cells.append("[green]VALID[/green]" if r.overall_valid else "[red]INVALID[/red]")
        table.add_row(*row_cells)
    console.print(table)

    variation_metrics = check_substantive_variation(specs) if specs else {}
    summary = FactoryRunSummary(
        repo_url=repo_profile.repo_url,
        base_commit=repo_profile.base_commit,
        generator_mode=specs[0].generator_mode if specs else "unknown",
        generator_model=specs[0].generator_model if specs else "unknown",
        tasks_generated=len(specs) or len(reports),
        tasks_validated=len(reports),
        tasks_passed=sum(1 for r in reports if r.overall_valid),
        variation_metrics=variation_metrics,
        reports=reports,
    )
    summary_path = tasks_dir / "validation_summary.json"
    summary_path.write_text(summary.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")

    evidence_lines = [
        "# Harbor v0.25.x Validation & Mutation Evidence",
        "",
        f"- **Repository:** `{summary.repo_url}`",
        f"- **Base Commit:** `{summary.base_commit}`",
        f"- **Generator Mode:** `{summary.generator_mode}` (`{summary.generator_model}`)",
        f"- **Tasks Validated:** `{summary.tasks_passed}/{summary.tasks_validated}`",
    ]
    if variation_metrics:
        evidence_lines.extend(
            [
                f"- **Distinct Subsystems:** `{variation_metrics.get('unique_subsystems')}/{variation_metrics.get('task_count')}`",
                f"- **Instruction Token Jaccard:** avg=`{variation_metrics.get('avg_instruction_jaccard')}`, max=`{variation_metrics.get('max_instruction_jaccard')}`",
                f"- **Modified Symbol Jaccard:** max=`{variation_metrics.get('max_symbol_jaccard')}` (`{variation_metrics.get('distinct_modified_symbols_count')}` unique symbols)",
            ]
        )
    evidence_lines.extend(
        [
            "",
            "| Task ID | Harbor Lint | `nop` (2x) | `oracle` (2x) | Mutation Score | Docker (`nop`/`oracle`) | Valid |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for r in reports:
        nop_str = " / ".join(str(x.reward) for x in r.nop_runs)
        orc_str = " / ".join(str(x.reward) for x in r.oracle_runs)
        mut_str = (
            f"{r.mutation_report.killed_mutants}/{r.mutation_report.total_mutants} "
            f"({r.mutation_report.mutation_score:.0%})"
            if r.mutation_report
            else "n/a"
        )
        doc_str = (
            f"`{r.docker_nop_reward} / {r.docker_oracle_reward}`"
            if (r.docker_nop_reward is not None or r.docker_oracle_reward is not None)
            else "not run"
        )
        evidence_lines.append(
            f"| `{r.task_id}` | {'PASS' if r.harbor_lint_passed else 'FAIL'} | "
            f"`{nop_str}` | `{orc_str}` | `{mut_str}` | {doc_str} | {'YES' if r.overall_valid else 'NO'} |"
        )
    for r in reports:
        evidence_lines.extend(
            [
                "",
                f"## `{r.task_id}`",
                f"- **Harbor Lint Findings:** {len(r.harbor_lint_findings)}",
                f"- **nop Run 1 (`{r.nop_runs[0].passed_f2p}/{r.nop_runs[0].total_f2p}` f2p, `{r.nop_runs[0].passed_p2p}/{r.nop_runs[0].total_p2p}` p2p, `{r.nop_runs[0].duration_sec}s`):** reward `{r.nop_runs[0].reward}`",
                f"- **oracle Run 1 (`{r.oracle_runs[0].passed_f2p}/{r.oracle_runs[0].total_f2p}` f2p, `{r.oracle_runs[0].passed_p2p}/{r.oracle_runs[0].total_p2p}` p2p, `{r.oracle_runs[0].duration_sec}s`):** reward `{r.oracle_runs[0].reward}`",
            ]
        )
        if r.docker_nop_reward is not None or r.docker_oracle_reward is not None:
            evidence_lines.append(
                f"- **Docker Harbor Run (`harbor run -a nop/oracle`):** nop=`{r.docker_nop_reward}`, oracle=`{r.docker_oracle_reward}`"
            )
        if r.mutation_report:
            evidence_lines.append(
                f"- **AST Mutants ({r.mutation_report.killed_mutants}/{r.mutation_report.total_mutants} killed):**"
            )
            for m in r.mutation_report.mutants:
                evidence_lines.append(
                    f"  - `{m.mutant_id}` (`{m.file_path}:{m.line}`, `{m.operator}`): **{m.status.upper()}** — {m.description}"
                )

    evidence_path = tasks_dir / "VALIDATION_EVIDENCE.md"
    evidence_path.write_text("\n".join(evidence_lines) + "\n", encoding="utf-8", newline="\n")
    dashboard_path = write_validation_dashboard(summary, tasks_dir)
    console.print(
        f"Wrote validation summary to {summary_path}, {evidence_path}, and {dashboard_path}"
    )

    if summary.tasks_passed != summary.tasks_validated:
        raise typer.Exit(code=1)


@app.command()
def benchmark(
    repo: Path = typer.Option(Path("repos/click"), help="Path to local target git repo."),
    tasks_dir: Path = typer.Option(
        Path("generated_tasks"), help="Directory containing Harbor task packages."
    ),
    model: list[str] | None = typer.Option(
        None, "--model", "-m", help="Optional LLM model identifier(s) to evaluate alongside nop & oracle."
    ),
    auto_llm: bool = typer.Option(
        True, help="Auto-detect provider API key in environment when --model is not given."
    ),
) -> None:
    """Benchmark `nop`, optional live LLM solver(s), and `oracle` across generated tasks."""
    repo_profile = profile_repository(repo)
    models = list(model or [])
    if not models and auto_llm:
        detected = detect_available_llm_model()
        if detected:
            models.append(detected)

    report = run_benchmark_suite(
        repo_dir=repo,
        profile=repo_profile,
        tasks_dir=tasks_dir,
        python_exe=sys.executable,
        models=models,
    )

    table = Table(title="Coding Task Factory — Agent Benchmark Scoreboard")
    table.add_column("Agent / Solver")
    table.add_column("Tasks", justify="right")
    table.add_column("Mean Reward", justify="right")
    table.add_column("Full Pass", justify="right")
    table.add_column("Partial", justify="right")
    table.add_column("Zero", justify="right")
    table.add_column("Avg Time", justify="right")

    for summary in report.agents:
        table.add_row(
            summary.agent_name,
            str(summary.tasks_evaluated),
            f"{summary.mean_reward:.4f}",
            str(summary.full_pass_count),
            str(summary.partial_credit_count),
            str(summary.zero_reward_count),
            f"{summary.mean_duration_sec:.2f}s",
        )
    console.print(table)

    bench_path = tasks_dir / "benchmark_report.json"
    bench_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    console.print(f"Wrote benchmark report to {bench_path}")

    summary_path = tasks_dir / "validation_summary.json"
    if summary_path.is_file():
        run_summary = FactoryRunSummary.model_validate_json(
            summary_path.read_text(encoding="utf-8")
        )
        dash_path = write_validation_dashboard(run_summary, tasks_dir, benchmark=report)
        console.print(f"Updated interactive dashboard at {dash_path}")


@app.command()
def dashboard(
    tasks_dir: Path = typer.Option(
        Path("generated_tasks"), help="Directory containing validation_summary.json."
    ),
    out: Path | None = typer.Option(None, help="Optional HTML output path."),
) -> None:
    """Build interactive `validation_dashboard.html` from existing validation/benchmark JSON."""
    summary_path = tasks_dir / "validation_summary.json"
    if not summary_path.is_file():
        raise typer.BadParameter(f"Missing {summary_path}; run `task-factory validate` first.")
    summary = FactoryRunSummary.model_validate_json(summary_path.read_text(encoding="utf-8"))
    out_path = write_validation_dashboard(summary, tasks_dir, out_path=out)
    console.print(f"Wrote interactive dashboard to {out_path}")


@app.command()
def pipeline(
    repo: Path = typer.Option(Path("repos/click"), help="Path to local target git repo."),
    out: Path = typer.Option(Path("generated_tasks"), help="Output directory for Harbor tasks."),
    count: int = typer.Option(5, min=1, help="Number of distinct tasks to generate."),
    seed: int = typer.Option(42, help="Deterministic planner seed."),
    mode: Literal["auto", "llm", "blueprint"] = typer.Option("auto"),
    model: str | None = typer.Option(None),
    repeat: int = typer.Option(2, min=1),
    mutate: bool = typer.Option(True),
    docker: bool = typer.Option(False),
) -> None:
    """Run the full end-to-end task factory pipeline: profile -> generate -> validate -> mutate."""
    generate(repo=repo, out=out, count=count, seed=seed, mode=mode, model=model)
    validate(repo=repo, tasks_dir=out, repeat=repeat, mutate=mutate, docker=docker)


if __name__ == "__main__":
    app()
