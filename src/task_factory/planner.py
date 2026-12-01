"""Variation planner and diversity verifier for automated task synthesis."""

from __future__ import annotations

import random
import re
from typing import Any

from task_factory.models import GeneratedTaskSpec, RepoProfile, VariationSpec


_CLICK_VARIATION_AXES: list[dict[str, Any]] = [
    {
        "task_id": "click-option-conflicts-with",
        "subsystem": "parameter_parsing_and_constraints",
        "feature_category": "cross_parameter_validation",
        "interaction_surface": "Option/Parameter parsing + help metadata + UsageError",
        "difficulty": "medium",
        "target_files": ["src/click/core.py"],
        "suggested_test_files": [
            "tests/test_options.py",
            "tests/test_commands.py",
            "tests/test_formatting.py",
        ],
        "directive": (
            "Add declarative mutual-exclusion constraints (`conflicts_with`) on Click "
            "parameters/options, enforcing runtime CLI/envvar conflicts with UsageError "
            "and surfacing conflicts in option help metadata."
        ),
    },
    {
        "task_id": "click-ip-network-param-type",
        "subsystem": "type_conversion_and_validation",
        "feature_category": "domain_param_type_normalization",
        "interaction_surface": "ParamType subclass + public export + info_dict/metavar",
        "difficulty": "easy",
        "target_files": ["src/click/types.py", "src/click/__init__.py"],
        "suggested_test_files": [
            "tests/test_types/test_ParamType.py",
            "tests/test_types/test_convert_type.py",
            "tests/test_info_dict.py",
            "tests/test_imports.py",
        ],
        "directive": (
            "Introduce a new `IPNetwork` ParamType (exported from `click` and `click.types`) "
            "supporting IPv4/IPv6 CIDR parsing, strict host-bit enforcement, IP-version "
            "filtering, dynamic metavar generation, and info-dict serialization."
        ),
    },
    {
        "task_id": "click-help-examples-section",
        "subsystem": "help_and_terminal_formatting",
        "feature_category": "help_output_formatting",
        "interaction_surface": "HelpFormatter + Command help rendering + ANSI/width wrapping",
        "difficulty": "medium",
        "target_files": ["src/click/formatting.py", "src/click/core.py"],
        "suggested_test_files": [
            "tests/test_formatting.py",
            "tests/test_commands.py",
            "tests/test_info_dict.py",
        ],
        "directive": (
            "Add structured usage examples support to `HelpFormatter` (`write_examples`) "
            "and `Command` (`examples` parameter / `@command(examples=...)`), rendering a "
            "dedicated Examples section before the epilog with proper wrapping and indentation."
        ),
    },
    {
        "task_id": "click-group-command-aliases",
        "subsystem": "decorators_and_command_composition",
        "feature_category": "command_routing_and_dispatch",
        "interaction_surface": "Group dispatch + command registration + help/info_dict",
        "difficulty": "hard",
        "target_files": ["src/click/core.py", "src/click/decorators.py"],
        "suggested_test_files": [
            "tests/test_commands.py",
            "tests/test_command_decorators.py",
            "tests/test_chain.py",
        ],
        "directive": (
            "Add first-class command alias resolution to `Group` (`add_command(..., aliases=...)` "
            "and `@group.command(aliases=...)`) so subcommands resolve by alias without duplicating "
            "top-level help rows, while displaying aliases next to the primary command."
        ),
    },
    {
        "task_id": "click-choice-completion-descriptions",
        "subsystem": "shell_completion_and_testing",
        "feature_category": "shell_completion_metadata_and_filtering",
        "interaction_surface": "Choice ParamType + shell_complete + CompletionItem metadata",
        "difficulty": "medium",
        "target_files": ["src/click/types.py", "src/click/shell_completion.py"],
        "suggested_test_files": [
            "tests/test_shell_completion.py",
            "tests/test_options.py",
        ],
        "directive": (
            "Enhance `Choice` and shell completion formatting so `Choice` accepts optional "
            "per-choice help descriptions (`dict[str, str]` or mapping) and `CompletionItem` "
            "help metadata is emitted across `Choice.shell_complete` and completion backends."
        ),
    },
]


def _choose_regression_tests(profile: RepoProfile, suggested: list[str]) -> list[str]:
    existing = set(profile.all_test_files)
    picked = [path for path in suggested if path in existing]
    if not picked:
        picked = profile.all_test_files[:3]
    return picked


def plan_variations(
    profile: RepoProfile,
    count: int = 5,
    seed: int = 42,
    existing_task_ids: set[str] | None = None,
) -> list[VariationSpec]:
    """Plan `count` substantively different task variations spanning distinct subsystems."""
    rng = random.Random(seed)
    existing_ids = set(existing_task_ids or set())
    planned: list[VariationSpec] = []

    available = [axis for axis in _CLICK_VARIATION_AXES if axis["task_id"] not in existing_ids]
    for idx, axis in enumerate(available[:count]):
        planned.append(
            VariationSpec(
                slot_index=idx + 1,
                task_id=axis["task_id"],
                subsystem=axis["subsystem"],
                feature_category=axis["feature_category"],
                interaction_surface=axis["interaction_surface"],
                difficulty=axis["difficulty"],
                target_files=list(axis["target_files"]),
                suggested_test_files=_choose_regression_tests(
                    profile, axis["suggested_test_files"]
                ),
                seed=rng.randint(1000, 999999),
                directive=axis["directive"],
            )
        )

    # For continuous generation beyond the core 5 slots, synthesize new subsystem-rotated
    # variation directives grounded directly in the profiled AST modules.
    if len(planned) < count:
        modules = [m for m in profile.modules if not m.rel_path.endswith("__init__.py")]
        categories = [
            "new_parameter_option_rule",
            "formatter_layout_extension",
            "context_lifecycle_hook",
            "param_type_conversion_mode",
            "cli_runner_isolation_feature",
        ]
        difficulties: list[str] = ["easy", "medium", "hard"]
        while len(planned) < count and modules:
            idx = len(planned)
            mod = modules[idx % len(modules)]
            cat = categories[idx % len(categories)]
            diff = difficulties[idx % len(difficulties)]
            task_id = f"{profile.repo_name}-auto-{PathSafe(mod.import_name)}-{idx + 1}"
            while task_id in existing_ids:
                idx += 1
                task_id = f"{profile.repo_name}-auto-{PathSafe(mod.import_name)}-{idx + 1}"
            existing_ids.add(task_id)
            symbol_names = ", ".join(s.name for s in mod.symbols[:6])
            planned.append(
                VariationSpec(
                    slot_index=len(planned) + 1,
                    task_id=task_id,
                    subsystem=mod.import_name,
                    feature_category=cat,
                    interaction_surface=f"AST symbols in {mod.rel_path}: {symbol_names}",
                    difficulty=diff,  # type: ignore[arg-type]
                    target_files=[mod.rel_path],
                    suggested_test_files=_choose_regression_tests(
                        profile, mod.mapped_test_files
                    ),
                    seed=rng.randint(1000, 999999),
                    directive=(
                        f"Design a novel, realistic feature enhancement in `{mod.rel_path}` "
                        f"under category `{cat}` interacting with symbols ({symbol_names}). "
                        "Ensure new behavior, rules, and edge-case validation—never a bug fix."
                    ),
                )
            )

    return planned


def PathSafe(name: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-zA-Z_]{3,}", text.lower())
        if tok not in {"the", "and", "for", "with", "that", "this", "from", "when", "must"}
    }


def check_substantive_variation(specs: list[GeneratedTaskSpec]) -> dict[str, Any]:
    """Compute objective variation metrics proving tasks are not rewordings or duplicates."""
    subsystems = {s.subsystem for s in specs}
    categories = {s.feature_category for s in specs}
    all_target_files = sorted({f for s in specs for f in s.target_files})
    all_symbols = sorted({sym for s in specs for sym in s.modified_symbols})

    pairwise_text_sim: list[float] = []
    pairwise_symbol_sim: list[float] = []
    max_text_sim = 0.0
    max_symbol_sim = 0.0

    for i in range(len(specs)):
        toks_i = _tokenize(specs[i].instruction_md)
        syms_i = set(specs[i].modified_symbols)
        for j in range(i + 1, len(specs)):
            t_sim = _jaccard(toks_i, _tokenize(specs[j].instruction_md))
            s_sim = _jaccard(syms_i, set(specs[j].modified_symbols))
            pairwise_text_sim.append(round(t_sim, 4))
            pairwise_symbol_sim.append(round(s_sim, 4))
            max_text_sim = max(max_text_sim, t_sim)
            max_symbol_sim = max(max_symbol_sim, s_sim)

    avg_text_sim = (
        round(sum(pairwise_text_sim) / len(pairwise_text_sim), 4)
        if pairwise_text_sim
        else 0.0
    )
    avg_symbol_sim = (
        round(sum(pairwise_symbol_sim) / len(pairwise_symbol_sim), 4)
        if pairwise_symbol_sim
        else 0.0
    )

    return {
        "task_count": len(specs),
        "unique_subsystems": len(subsystems),
        "subsystems": sorted(subsystems),
        "unique_feature_categories": len(categories),
        "feature_categories": sorted(categories),
        "distinct_target_files": all_target_files,
        "distinct_modified_symbols_count": len(all_symbols),
        "avg_instruction_jaccard": avg_text_sim,
        "max_instruction_jaccard": round(max_text_sim, 4),
        "avg_symbol_jaccard": avg_symbol_sim,
        "max_symbol_jaccard": round(max_symbol_sim, 4),
        "substantive_variation_verified": (
            len(subsystems) == len(specs)
            and max_text_sim < 0.45
            and max_symbol_sim < 0.50
        ),
    }
