# Feature: Structured `Examples` Help Section (`HelpFormatter.write_examples` & `Command.examples`)

## Goal
Allow Click commands and `HelpFormatter` to render a structured, width-wrapped `Examples:` help section cleanly separated from the main help text and epilog.

## Requirements
1. **`HelpFormatter.write_examples` (`src/click/formatting.py`)**:
   - Add method:
     `def write_examples(self, examples: cabc.Sequence[tuple[str, str]], title: str = "Examples") -> None`
   - If `examples` is empty, do nothing (do not emit a blank heading).
   - Otherwise, open `with self.section(_(title)):` and format each `(command_text, description)` row using `self.write_dl(...)` where the first column prefixes `$ ` onto `command_text` (unless `command_text` already starts with `$ `) and the second column is `description` (wrapped cleanly to `self.width`).
2. **`Command.examples` Integration (`src/click/core.py`)**:
   - Add optional `examples: cabc.Sequence[tuple[str, str]] | None = None` to `Command.__init__`, storing `self.examples: list[tuple[str, str]] = list(examples) if examples else []`.
   - Add method `Command.format_examples(self, ctx: Context, formatter: HelpFormatter) -> None` which delegates to `formatter.write_examples(self.examples)` when `self.examples` is non-empty.
   - Update `Command.format_help(self, ctx: Context, formatter: HelpFormatter)` to invoke `self.format_examples(ctx, formatter)` **after** `self.format_options(ctx, formatter)` and **before** `self.format_epilog(ctx, formatter)`.
   - Keep `Command.to_info_dict()` unchanged so existing introspection contracts remain intact.
