# Feature: First-Class Subcommand Aliases on `Group`

## Goal
Add native subcommand alias registration, dispatch, validation, and help display to `click.Group`.

## Requirements
1. **`Group.add_command` & Decorator Support (`src/click/core.py`)**:
   - Update `Group.__init__` to track aliases (`self._aliases: dict[str, str] = {}` and `self._command_aliases: dict[str, list[str]] = {}`).
   - Update `Group.add_command(self, cmd: Command, name: str | None = None, aliases: cabc.Sequence[str] | None = None) -> None`:
     - Register each alias pointing to the canonical command `name`.
     - Raise `ValueError` if:
       - an alias is empty or whitespace-only,
       - an alias equals `name`,
       - an alias collides with any existing registered canonical command name in `self.commands`, or
       - an alias is already registered for a different command.
   - Update `Group.command(...)` and `Group.group(...)` decorators to accept `aliases` (popping `aliases` from `kwargs` and forwarding it to `self.add_command(cmd, aliases=aliases)`).
2. **Command Resolution & Dispatch (`Group.get_command`, `Group.resolve_command`)**:
   - `Group.get_command(self, ctx: Context, cmd_name: str) -> Command | None`: return `self.commands.get(cmd_name)` if present, otherwise resolve `canonical = self._aliases.get(cmd_name)` and return `self.commands.get(canonical)` if present.
   - `Group.resolve_command(self, ctx: Context, args: list[str])`: resolve commands (and aliases, including via `ctx.token_normalize_func`), returning `(canonical_name, cmd, rest)` where `canonical_name` is the canonical command name (`self._aliases.get(cmd_name, cmd_name)`) so `ctx.invoked_subcommand` is normalized to the canonical name.
   - When raising `NoSuchCommand`, include both canonical names and registered aliases in `possibilities`.
3. **Help Formatting (`Group.list_commands`, `Group.format_commands`)**:
   - `Group.list_commands(self, ctx: Context)` must still return only canonical command names (do not duplicate commands in the Commands list).
   - In `Group.format_commands(self, ctx: Context, formatter: HelpFormatter)`, display any aliases beside the canonical name as `<name> (<alias1>, <alias2>)`, adjusting the width calculation for `limit` so descriptions wrap cleanly.
