"""Self-contained interactive HTML validation & benchmark dashboard generator."""

from __future__ import annotations

import html
import json
from pathlib import Path

from task_factory.models import (
    BenchmarkReport,
    FactoryRunSummary,
    GeneratedTaskSpec,
    TaskValidationReport,
)


def _format_diff_html(patch_diff: str) -> str:
    rows: list[str] = []
    for raw_line in patch_diff.splitlines():
        esc = html.escape(raw_line)
        if raw_line.startswith(("diff ", "--- ", "+++ ", "index ")):
            cls = "diff-hdr"
        elif raw_line.startswith("@@"):
            cls = "diff-hunk"
        elif raw_line.startswith("+"):
            cls = "diff-add"
        elif raw_line.startswith("-"):
            cls = "diff-del"
        else:
            cls = "diff-ctx"
        rows.append(f'<div class="diff-line {cls}">{esc or " "}</div>')
    return "\n".join(rows)


def _render_benchmark_section(benchmark: BenchmarkReport | None) -> str:
    if benchmark is None or not benchmark.agents:
        return (
            '<section class="panel">'
            '<h2>AI Agent Benchmark Scoreboard</h2>'
            '<p class="muted">No external solver benchmark run yet. Run '
            '<code>python -m task_factory benchmark --repo repos/click --tasks-dir generated_tasks</code> '
            '(with <code>--model</code> or an API key set) to compare real LLM pass@1 against '
            '<code>nop</code> (0.0) and <code>oracle</code> (1.0).</p>'
            "</section>"
        )

    agent_rows = "\n".join(
        f"<tr>"
        f"<td><strong>{html.escape(a.agent_name)}</strong></td>"
        f"<td>{a.tasks_evaluated}</td>"
        f"<td><span class='pill {'ok' if a.mean_reward >= 0.8 else 'warn' if a.mean_reward > 0 else 'bad'}'>{a.mean_reward:.4f}</span></td>"
        f"<td>{a.full_pass_count}</td>"
        f"<td>{a.partial_credit_count}</td>"
        f"<td>{a.zero_reward_count}</td>"
        f"<td>{a.mean_duration_sec:.2f}s</td>"
        f"</tr>"
        for a in benchmark.agents
    )
    return (
        '<section class="panel">'
        "<h2>AI Agent Benchmark Scoreboard</h2>"
        "<table><thead><tr>"
        "<th>Agent / Solver</th><th>Tasks</th><th>Mean Reward</th>"
        "<th>Full Pass (1.0)</th><th>Partial Credit</th><th>Zero (0.0)</th><th>Avg Time</th>"
        "</tr></thead>"
        f"<tbody>{agent_rows}</tbody></table>"
        "</section>"
    )


def _render_task_card(report: TaskValidationReport, tasks_dir: Path) -> str:
    tdir = Path(report.task_dir)
    if not tdir.is_dir():
        tdir = tasks_dir / report.task_id

    prov_path = tdir / "task_provenance.json"
    spec = (
        GeneratedTaskSpec.model_validate_json(prov_path.read_text(encoding="utf-8"))
        if prov_path.is_file()
        else None
    )
    instruction = (
        (tdir / "instruction.md").read_text(encoding="utf-8")
        if (tdir / "instruction.md").is_file()
        else ""
    )
    patch = (
        (tdir / "solution" / "reference.patch").read_text(encoding="utf-8")
        if (tdir / "solution" / "reference.patch").is_file()
        else ""
    )
    f2p = (
        json.loads((tdir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        if (tdir / "tests" / "fail_to_pass.json").is_file()
        else []
    )
    p2p = (
        json.loads((tdir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
        if (tdir / "tests" / "pass_to_pass.json").is_file()
        else []
    )

    mut_rows = ""
    if report.mutation_report and report.mutation_report.mutants:
        mut_rows = "\n".join(
            f"<tr>"
            f"<td><code>{html.escape(m.mutant_id)}</code></td>"
            f"<td><code>{html.escape(m.file_path)}:{m.line}</code></td>"
            f"<td><code>{html.escape(m.operator)}</code></td>"
            f"<td>{html.escape(m.description)}</td>"
            f"<td><span class='pill {'ok' if m.killed else 'bad'}'>{html.escape(m.status.upper())}</span></td>"
            f"</tr>"
            for m in report.mutation_report.mutants
        )
    else:
        mut_rows = "<tr><td colspan='5' class='muted'>No AST mutants recorded.</td></tr>"

    subsystem = html.escape(spec.subsystem if spec else "unknown")
    category = html.escape(spec.feature_category if spec else "feature-development")
    mode_tag = html.escape(
        f"{spec.generator_mode}:{spec.generator_model}" if spec else "harbor-package"
    )
    f2p_items = "".join(f"<li><code>{html.escape(n)}</code></li>" for n in f2p)
    p2p_preview = "".join(f"<li><code>{html.escape(n)}</code></li>" for n in p2p[:12])
    p2p_more = (
        f"<li class='muted'>... and {len(p2p) - 12} more regression checks</li>"
        if len(p2p) > 12
        else ""
    )

    nop_str = " / ".join(str(x.reward) for x in report.nop_runs)
    orc_str = " / ".join(str(x.reward) for x in report.oracle_runs)
    mut_summary = (
        f"{report.mutation_report.killed_mutants}/{report.mutation_report.total_mutants} "
        f"({report.mutation_report.mutation_score:.0%})"
        if report.mutation_report
        else "n/a"
    )

    return f"""
    <details class="task-card">
      <summary>
        <span class="task-title">{html.escape(report.task_id)}</span>
        <span class="tag">{subsystem}</span>
        <span class="tag tag-soft">{category}</span>
        <span class="tag tag-soft">{mode_tag}</span>
        <span class="badges">
          <span class="pill {'ok' if report.harbor_lint_passed else 'bad'}">Lint: {'PASS' if report.harbor_lint_passed else 'FAIL'}</span>
          <span class="pill ok">nop: {html.escape(nop_str)}</span>
          <span class="pill ok">oracle: {html.escape(orc_str)}</span>
          <span class="pill ok">Mutants: {html.escape(mut_summary)}</span>
        </span>
      </summary>
      <div class="task-body">
        <div class="cols-2">
          <div>
            <h4>Specification (<code>instruction.md</code>)</h4>
            <pre class="code-box">{html.escape(instruction)}</pre>
          </div>
          <div>
            <h4>Verified Unified Diff (<code>solution/reference.patch</code>)</h4>
            <div class="diff-box">{_format_diff_html(patch)}</div>
          </div>
        </div>
        <div class="cols-2" style="margin-top:14px;">
          <div>
            <h4>Feature Tests (<code>fail_to_pass.json</code>: {len(f2p)})</h4>
            <ul class="node-list">{f2p_items}</ul>
          </div>
          <div>
            <h4>Regression Guard (<code>pass_to_pass.json</code>: {len(p2p)})</h4>
            <ul class="node-list">{p2p_preview}{p2p_more}</ul>
          </div>
        </div>
        <h4 style="margin-top:16px;">AST Mutation Kill Matrix ({html.escape(mut_summary)})</h4>
        <table>
          <thead><tr><th>ID</th><th>Location</th><th>Operator</th><th>Description</th><th>Status</th></tr></thead>
          <tbody>{mut_rows}</tbody>
        </table>
      </div>
    </details>
    """


def render_dashboard_html(
    summary: FactoryRunSummary,
    tasks_dir: Path,
    benchmark: BenchmarkReport | None = None,
) -> str:
    """Render a self-contained interactive HTML validation & benchmark report."""
    total_mutants = sum(
        r.mutation_report.total_mutants for r in summary.reports if r.mutation_report
    )
    killed_mutants = sum(
        r.mutation_report.killed_mutants for r in summary.reports if r.mutation_report
    )
    mut_pct = f"{(killed_mutants / total_mutants * 100):.0f}%" if total_mutants else "n/a"

    total_p2p = sum(
        r.oracle_runs[0].total_p2p for r in summary.reports if r.oracle_runs
    )
    var = summary.variation_metrics or {}
    subsystems_count = var.get("unique_subsystems", len(summary.reports))
    max_jacc = var.get("max_instruction_jaccard", "n/a")
    max_sym_jacc = var.get("max_symbol_jaccard", "n/a")

    summary_rows = "\n".join(
        f"<tr>"
        f"<td><strong>{html.escape(r.task_id)}</strong></td>"
        f"<td><span class='pill {'ok' if r.harbor_lint_passed else 'bad'}'>{'PASS' if r.harbor_lint_passed else 'FAIL'}</span></td>"
        f"<td>{' / '.join(str(x.reward) for x in r.nop_runs)}</td>"
        f"<td>{' / '.join(str(x.reward) for x in r.oracle_runs)}</td>"
        f"<td>{r.oracle_runs[0].total_f2p if r.oracle_runs else 0}</td>"
        f"<td>{r.oracle_runs[0].total_p2p if r.oracle_runs else 0}</td>"
        f"<td>{f'{r.mutation_report.killed_mutants}/{r.mutation_report.total_mutants} ({r.mutation_report.mutation_score:.0%})' if r.mutation_report else 'n/a'}</td>"
        f"<td>{'Docker: ' + str(r.docker_nop_reward) + ' / ' + str(r.docker_oracle_reward) if r.docker_oracle_reward is not None else 'Worktree verified'}</td>"
        f"<td><span class='pill {'ok' if r.overall_valid else 'bad'}'>{'VALID' if r.overall_valid else 'INVALID'}</span></td>"
        f"</tr>"
        for r in summary.reports
    )

    task_cards = "\n".join(_render_task_card(r, tasks_dir) for r in summary.reports)
    benchmark_html = _render_benchmark_section(benchmark)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>DeepThink Coding Task Factory — Harbor Validation Dashboard</title>
<style>
  :root {{ --navy:#0a192f; --blue:#196eb6; --orange:#d97706; --bg:#f4f7fb; --card:#ffffff; --border:#dbe4ef; --text:#0f172a; --muted:#475569; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: "Segoe UI", system-ui, sans-serif; background:var(--bg); color:var(--text); }}
  header {{ background:linear-gradient(110deg, #06101f 0%, #0d2b4e 70%, #196eb6 100%); color:#fff; padding:22px 32px; border-bottom:4px solid var(--orange); }}
  header h1 {{ margin:0 0 6px; font-size:24px; }}
  header .sub {{ font-size:13px; color:#cbd5e1; }}
  header code {{ background:rgba(255,255,255,0.16); color:#ffffff; }}
  main {{ max-width:1280px; margin:24px auto 48px; padding:0 24px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:14px; margin-bottom:20px; }}
  @media (max-width:800px) {{ .kpis {{ grid-template-columns:repeat(2, minmax(0, 1fr)); }} }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-top:3px solid var(--blue); border-radius:10px; padding:16px; }}
  .kpi.orange {{ border-top-color:var(--orange); }}
  .kpi .val {{ font-size:26px; font-weight:700; color:var(--navy); }}
  .kpi .lbl {{ font-size:12px; color:var(--muted); margin-top:4px; }}
  .panel {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:18px 20px; margin-bottom:18px; }}
  h2 {{ margin:0 0 12px; font-size:18px; color:var(--navy); }}
  h4 {{ margin:0 0 8px; font-size:13px; color:var(--navy); }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid var(--border); }}
  th {{ background:#f1f5f9; color:var(--navy); font-weight:600; }}
  code {{ font-family: Consolas, "Courier New", monospace; font-size:12px; background:#f1f5f9; padding:1px 4px; border-radius:4px; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .pill.ok {{ background:#dcfce7; color:#166534; }}
  .pill.warn {{ background:#fef3c7; color:#92400e; }}
  .pill.bad {{ background:#fee2e2; color:#991b1b; }}
  .tag {{ display:inline-block; background:#e0f2fe; color:#0369a1; font-size:11px; font-weight:600; padding:2px 8px; border-radius:6px; margin-left:6px; }}
  .tag-soft {{ background:#f1f5f9; color:#334155; }}
  .task-card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; margin-bottom:12px; overflow:hidden; }}
  .task-card summary {{ cursor:pointer; padding:14px 18px; display:flex; align-items:center; flex-wrap:wrap; gap:6px; background:#fafcff; list-style:none; }}
  .task-card summary:hover {{ background:#f0f6ff; }}
  .task-title {{ font-weight:700; font-size:14px; color:var(--navy); }}
  .badges {{ margin-left:auto; display:flex; gap:6px; flex-wrap:wrap; }}
  .task-body {{ padding:16px 18px; border-top:1px solid var(--border); }}
  .cols-2 {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
  @media (max-width:900px) {{ .cols-2 {{ grid-template-columns:1fr; }} }}
  .code-box, .diff-box {{ background:#0b1220; color:#e2e8f0; border-radius:8px; padding:12px; font-family:Consolas, monospace; font-size:12px; max-height:320px; overflow:auto; white-space:pre-wrap; margin:0; }}
  .diff-line {{ white-space:pre; }}
  .diff-add {{ background:rgba(34,197,94,0.18); color:#86efac; }}
  .diff-del {{ background:rgba(239,68,68,0.18); color:#fca5a5; }}
  .diff-hunk {{ color:#38bdf8; font-weight:700; }}
  .diff-hdr {{ color:#94a3b8; }}
  .node-list {{ margin:0; padding-left:18px; font-size:12px; max-height:180px; overflow:auto; }}
  .node-list li {{ margin-bottom:3px; }}
  .muted {{ color:var(--muted); font-size:13px; }}
</style>
</head>
<body>
<header>
  <h1>Innodata AI Hackathon — Coding Task Factory Dashboard</h1>
  <div class="sub">Team <strong>DeepThink</strong> (Deepak Kumar &amp; Shivansh Gautam) &middot; Repo: <code>{html.escape(summary.repo_url)}</code> @ <code>{html.escape(summary.base_commit[:12])}</code> &middot; Mode: <code>{html.escape(summary.generator_mode)}</code> ({html.escape(summary.generator_model)})</div>
</header>
<main>
  <section class="kpis">
    <div class="kpi"><div class="val">{summary.tasks_passed} / {summary.tasks_validated}</div><div class="lbl">Harbor v0.25.x Tasks Valid</div></div>
    <div class="kpi orange"><div class="val">{subsystems_count} / {summary.tasks_generated}</div><div class="lbl">Distinct Subsystems (max Jaccard {html.escape(str(max_jacc))})</div></div>
    <div class="kpi"><div class="val">{killed_mutants} / {total_mutants} ({mut_pct})</div><div class="lbl">AST Mutants Killed</div></div>
    <div class="kpi orange"><div class="val">{total_p2p}</div><div class="lbl">Regression Guard Checks (max sym overlap {html.escape(str(max_sym_jacc))})</div></div>
  </section>

  <section class="panel">
    <h2>Harbor Task Validation &amp; Mutation Matrix</h2>
    <table>
      <thead><tr><th>Task ID</th><th>Harbor Lint</th><th>nop (2x)</th><th>oracle (2x)</th><th>f2p</th><th>p2p</th><th>AST Mutants</th><th>Execution</th><th>Status</th></tr></thead>
      <tbody>{summary_rows}</tbody>
    </table>
  </section>

  {benchmark_html}

  <section>
    <h2 style="margin:18px 0 12px;">Inspect Generated Task Packages (Click to Expand Diffs, Tests &amp; Mutants)</h2>
    {task_cards}
  </section>
</main>
</body>
</html>
"""


def write_validation_dashboard(
    summary: FactoryRunSummary,
    tasks_dir: Path,
    out_path: Path | None = None,
    benchmark: BenchmarkReport | None = None,
) -> Path:
    """Write `validation_dashboard.html` into `tasks_dir` (or `out_path`)."""
    bench = benchmark
    if bench is None:
        bench_file = tasks_dir / "benchmark_report.json"
        if bench_file.is_file():
            bench = BenchmarkReport.model_validate_json(bench_file.read_text(encoding="utf-8"))

    target = out_path or (tasks_dir / "validation_dashboard.html")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_dashboard_html(summary, tasks_dir, benchmark=bench),
        encoding="utf-8",
        newline="\n",
    )
    return target
