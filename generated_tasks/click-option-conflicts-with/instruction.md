# Feature: Declarative Mutual Exclusion (`conflicts_with`) on Parameters

## Goal
Add declarative mutual-exclusion validation to Click `Parameter` and `Option` declarations via a `conflicts_with` parameter, and surface declared conflicts in option help metadata.

## Requirements
1. **`Parameter` / `Option` Initialization (`click.core.Parameter`)**:
   - Accept an optional keyword parameter `conflicts_with: cabc.Sequence[str] | None = None` on `Parameter.__init__` (which `Option` and `Argument` inherit and accept via `@click.option(..., conflicts_with=...)`).
   - Store `self.conflicts_with: tuple[str, ...]` (empty tuple `()` when `None` or empty). Strip leading dashes if a user passes an option flag or accept parameter attribute names cleanly: specifically, normalize names by converting `name.lstrip("-").replace("-", "_")` if passed with leading dashes, or storing normalized parameter names in declaration order without duplicates.
   - If a parameter declares a conflict with its own `self.name` (when `self.name` is non-empty), raise `ValueError` in `Parameter.__init__`.
2. **Runtime Conflict Enforcement (`Command.parse_args`)**:
   - After parsing parameters in `Command.parse_args(ctx, args)` (and before converting `UNSET` to `None`), check whether any two conflicting parameters were both explicitly provided by the user.
   - A parameter is considered explicitly provided when `ctx.get_parameter_source(param.name)` is not `None` and `< ParameterSource.DEFAULT_MAP` (i.e., `PROMPT`, `COMMANDLINE`, or `ENVIRONMENT`). Parameters resolved only from `DEFAULT` or `DEFAULT_MAP` must **not** trigger a conflict.
   - Support bidirectional enforcement: if `A` declares `conflicts_with=["b"]` (even if `B` does not list `A`), providing both `A` and `B` explicitly must raise `click.UsageError` (with `ctx=ctx`) whose message mentions both parameters' error hints (`get_error_hint(ctx)`).
   - If a conflict name references a parameter that does not exist on the command, ignore it safely without crashing.
   - When `ctx.resilient_parsing` is `True` (e.g., during shell completion), do not raise `UsageError` for conflicts.
3. **Help Formatting (`Option.get_help_extra` & `Option.get_help_record`)**:
   - In `Option.get_help_extra(ctx)`, when `self.conflicts_with` is non-empty, include `"conflicts_with": ", ".join(self.conflicts_with)`.
   - In `Option.get_help_record(ctx)`, append `conflicts with: <names>` into the bracketed `[...]` metadata section alongside existing items (`env var`, `default`, `range`, `required`).
   - Do **not** alter existing `Parameter.to_info_dict()` / `Option.to_info_dict()` keys when no changes are requested, preserving backward compatibility.
