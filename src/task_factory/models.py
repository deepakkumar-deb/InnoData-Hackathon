"""Pydantic schemas for repository profiling, task generation, validation, and mutation testing."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SymbolInfo(BaseModel):
    """Represents a top-level class or function discovered in a source module."""

    name: str
    kind: Literal["class", "function"]
    module_path: str
    lineno: int
    end_lineno: int
    methods: list[str] = Field(default_factory=list)
    bases: list[str] = Field(default_factory=list)
    docstring_summary: str = ""


class ModuleProfile(BaseModel):
    """AST summary and test mapping for a single Python source file."""

    rel_path: str
    import_name: str
    line_count: int
    symbols: list[SymbolInfo] = Field(default_factory=list)
    mapped_test_files: list[str] = Field(default_factory=list)


class RepoProfile(BaseModel):
    """Repository baseline profile extracted from git and AST inspection."""

    repo_url: str
    repo_name: str
    local_path: str
    base_commit: str
    tag_or_ref: str
    python_requires: str = ">=3.10"
    modules: list[ModuleProfile] = Field(default_factory=list)
    all_test_files: list[str] = Field(default_factory=list)
    baseline_test_count: int = 0
    extension_surfaces: dict[str, list[str]] = Field(default_factory=dict)


class VariationSpec(BaseModel):
    """Controlled variation blueprint along distinct engineering dimensions."""

    slot_index: int
    task_id: str
    subsystem: str
    feature_category: str
    interaction_surface: str
    difficulty: Literal["easy", "medium", "hard"]
    target_files: list[str]
    suggested_test_files: list[str]
    seed: int
    directive: str


class FileEdit(BaseModel):
    """Represents a deterministic text replacement or file creation on top of base_commit."""

    path: str
    search: str | None = Field(
        default=None,
        description="Exact existing substring to replace. If None and full_content is set, writes full_content.",
    )
    replace: str | None = Field(
        default=None,
        description="Replacement text for `search`.",
    )
    full_content: str | None = Field(
        default=None,
        description="Complete file contents (used for new files or whole-file edits).",
    )


class GeneratedTaskSpec(BaseModel):
    """Complete generated feature task before and after Harbor packaging."""

    task_id: str
    title: str
    subsystem: str
    feature_category: str
    difficulty: Literal["easy", "medium", "hard"]
    summary: str
    instruction_md: str
    target_files: list[str]
    modified_symbols: list[str] = Field(default_factory=list)
    patch_diff: str
    test_rel_path: str = "tests/test_generated_feature.py"
    test_code: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    generator_mode: Literal["llm", "blueprint"]
    generator_model: str
    assumptions: list[str] = Field(default_factory=list)
    repair_attempts: int = 0
    repair_history: list[str] = Field(default_factory=list)


class GateResult(BaseModel):
    """Result of one Harbor/sandbox validation pass (nop or oracle)."""

    mode: Literal["nop", "oracle"]
    passed_f2p: int
    total_f2p: int
    passed_p2p: int
    total_p2p: int
    reward: float
    expected_reward: float
    matched_expectation: bool
    duration_sec: float
    stdout_tail: str = ""


class MutantResult(BaseModel):
    """Result of evaluating generated feature tests against a single AST mutant."""

    mutant_id: str
    file_path: str
    line: int
    operator: str
    description: str
    killed: bool
    status: Literal["killed", "survived", "error", "timeout"]


class MutationReport(BaseModel):
    """Aggregated AST mutation testing report for a task package."""

    task_id: str
    total_mutants: int
    killed_mutants: int
    survived_mutants: int
    error_mutants: int
    mutation_score: float
    mutants: list[MutantResult] = Field(default_factory=list)


class TaskValidationReport(BaseModel):
    """Complete validation evidence bundle for one generated Harbor task."""

    task_id: str
    task_dir: str
    harbor_lint_passed: bool
    harbor_lint_findings: list[str] = Field(default_factory=list)
    nop_runs: list[GateResult] = Field(default_factory=list)
    oracle_runs: list[GateResult] = Field(default_factory=list)
    repeatable_nop: bool = False
    repeatable_oracle: bool = False
    docker_nop_reward: float | None = None
    docker_oracle_reward: float | None = None
    mutation_report: MutationReport | None = None
    overall_valid: bool = False
    notes: list[str] = Field(default_factory=list)


class FactoryRunSummary(BaseModel):
    """Top-level report covering generated tasks, validation matrix, and variation analysis."""

    repo_url: str
    base_commit: str
    generator_mode: str
    generator_model: str
    tasks_generated: int
    tasks_validated: int
    tasks_passed: int
    variation_metrics: dict[str, Any] = Field(default_factory=dict)
    reports: list[TaskValidationReport] = Field(default_factory=list)


class BenchmarkTaskResult(BaseModel):
    """Benchmark score of one agent/model evaluated against a single Harbor task."""

    task_id: str
    agent_name: str
    reward: float
    passed_f2p: int
    total_f2p: int
    passed_p2p: int
    total_p2p: int
    duration_sec: float
    patch_applied: bool = False
    error: str = ""


class BenchmarkAgentSummary(BaseModel):
    """Aggregate benchmark metrics for one agent across the task suite."""

    agent_name: str
    tasks_evaluated: int
    mean_reward: float
    full_pass_count: int
    partial_credit_count: int
    zero_reward_count: int
    mean_duration_sec: float


class BenchmarkReport(BaseModel):
    """Multi-agent comparison report proving task validity and discriminative power."""

    repo_url: str
    base_commit: str
    agents: list[BenchmarkAgentSummary] = Field(default_factory=list)
    results: list[BenchmarkTaskResult] = Field(default_factory=list)
