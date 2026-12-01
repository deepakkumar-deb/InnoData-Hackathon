# Feature: Per-Choice Completion Descriptions (`Choice` Metadata in Shell Completion)

## Goal
Extend `click.Choice` so developers can attach per-choice help descriptions (either by passing a mapping as `choices` or via an explicit `descriptions` mapping) and surface those descriptions on `CompletionItem.help` during shell completion.

## Requirements
1. **`Choice.__init__` (`src/click/types.py`)**:
   - Update signature:
     `def __init__(self, choices: cabc.Iterable[_ValueT_co] | cabc.Mapping[_ValueT_co, str], case_sensitive: bool = True, descriptions: cabc.Mapping[_ValueT_co, str] | None = None) -> None`
   - Preserve `self.choices = tuple(choices)` (for a `Mapping`, `tuple(choices)` captures its keys in insertion order, preserving backward compatibility).
   - Store `self.descriptions: dict[_ValueT_co, str]`:
     - If `isinstance(choices, cabc.Mapping)`, initialize descriptions from `{k: str(v) for k, v in choices.items() if v}` (skipping empty strings).
     - If `descriptions is not None`, update/override with `{k: str(v) for k, v in descriptions.items() if v}`.
   - Keep `Choice.to_info_dict()` returning the exact existing keys (`choices`, `case_sensitive`, `param_type`, `name`) so existing introspection schemas remain untouched.
2. **Completion Integration (`Choice.shell_complete` & `Choice.get_description`)**:
   - Add `def get_description(self, choice: object, ctx: Context | None = None) -> str | None` to look up the description for a choice (supporting direct key lookup and normalized lookup when `case_sensitive=False`).
   - Update `Choice.shell_complete(self, ctx: Context, param: Parameter, incomplete: str) -> list[CompletionItem]`:
     - Match choices identically to existing behavior (`case_sensitive` vs case-insensitive prefix matching).
     - For each matched choice, attach `help=self.get_description(original_choice, ctx)` to the returned `CompletionItem(normalized_value, help=...)`.
     - Ensure that when no description was provided for a choice, `CompletionItem.help` remains `None`.
