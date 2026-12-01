"""Deterministic AST-grounded blueprint synthesis driver for offline validation
and zero-API-key smoke generation on pallets/click.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from task_factory.models import FileEdit, GeneratedTaskSpec, RepoProfile, VariationSpec
from task_factory.synthesizer import (
    apply_edits_and_diff,
    collect_test_nodeids,
    quick_gate_check,
)


@dataclass(frozen=True)
class _Blueprint:
    title: str
    summary: str
    modified_symbols: list[str]
    instruction_md: str
    edits: list[FileEdit]
    test_rel_path: str
    test_code: str
    assumptions: list[str]


def _blueprint_option_conflicts_with() -> _Blueprint:
    instruction = """# Feature: Declarative Mutual Exclusion (`conflicts_with`) on Parameters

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
"""

    edits = [
        FileEdit(
            path="src/click/core.py",
            search="""        # Collect the remaining args
        ctx.args = args""",
            replace="""        # Collect the remaining args
        ctx.args = args""",
        ),
    ]
    # Use clean, exact blocks from core.py.
    edits = [
        FileEdit(
            path="src/click/core.py",
            search="""        for param in iter_params_for_processing(param_order, self.get_params(ctx)):
            _, args = param.handle_parse_result(ctx, opts, args)

        # We now have all parameters' values into `ctx.params`, but the data may contain""",
            replace="""        params = self.get_params(ctx)
        for param in iter_params_for_processing(param_order, params):
            _, args = param.handle_parse_result(ctx, opts, args)

        if not ctx.resilient_parsing:
            _validate_parameter_conflicts(ctx, params)

        # We now have all parameters' values into `ctx.params`, but the data may contain""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""    deprecated: bool | str
    help: str | None

    def __init__(""",
            replace="""    deprecated: bool | str
    help: str | None
    conflicts_with: tuple[str, ...]

    def __init__(""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        deprecated: bool | str = False,
        help: str | None = None,
    ) -> None:""",
            replace="""        deprecated: bool | str = False,
        help: str | None = None,
        conflicts_with: cabc.Sequence[str] | None = None,
    ) -> None:""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        self._custom_shell_complete = shell_complete
        self.deprecated = deprecated""",
            replace="""        self._custom_shell_complete = shell_complete
        self.deprecated = deprecated
        self.conflicts_with = _normalize_conflicts_with(conflicts_with)
        if self.name and self.name in self.conflicts_with:
            raise ValueError(
                f"Parameter {self.name!r} cannot conflict with itself."
            )""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        if "required" in extra:
            extra_items.append(_(extra["required"]))

        if extra_items:""",
            replace="""        if "required" in extra:
            extra_items.append(_(extra["required"]))
        if "conflicts_with" in extra:
            extra_items.append(
                _("conflicts with: {names}").format(names=extra["conflicts_with"])
            )

        if extra_items:""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        if self.required:
            extra["required"] = "required"

        return extra""",
            replace="""        if self.required:
            extra["required"] = "required"

        if self.conflicts_with:
            extra["conflicts_with"] = ", ".join(self.conflicts_with)

        return extra""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""class ParameterSource(enum.IntEnum):""",
            replace="""def _normalize_conflicts_with(
    conflicts_with: cabc.Sequence[str] | None,
) -> tuple[str, ...]:
    if not conflicts_with:
        return ()
    seen: list[str] = []
    for item in conflicts_with:
        norm = item.lstrip("-").replace("-", "_").strip()
        if norm and norm not in seen:
            seen.append(norm)
    return tuple(seen)


def _validate_parameter_conflicts(
    ctx: Context, params: cabc.Sequence[Parameter]
) -> None:
    by_name = {param.name: param for param in params if param.name}

    def _is_explicit(name: str) -> bool:
        source = ctx.get_parameter_source(name)
        return source is not None and source < ParameterSource.DEFAULT_MAP

    for param in params:
        if not param.name or not param.conflicts_with:
            continue
        if not _is_explicit(param.name):
            continue
        for other_name in param.conflicts_with:
            other = by_name.get(other_name)
            if other is None:
                continue
            if _is_explicit(other.name):
                raise UsageError(
                    _(
                        "Illegal usage: {first} cannot be used together with {second}."
                    ).format(
                        first=param.get_error_hint(ctx),
                        second=other.get_error_hint(ctx),
                    ),
                    ctx=ctx,
                )


class ParameterSource(enum.IntEnum):""",
        ),
    ]

    test_code = """import pytest

import click


def test_conflicts_with_cli_raises_usage_error(runner):
    @click.command()
    @click.option("--json", "as_json", is_flag=True, conflicts_with=["yaml"])
    @click.option("--yaml", is_flag=True)
    def cli(as_json, yaml):
        click.echo(f"{as_json}:{yaml}")

    ok = runner.invoke(cli, ["--json"])
    assert ok.exit_code == 0
    assert ok.output == "True:False\\n"

    bad = runner.invoke(cli, ["--json", "--yaml"])
    assert bad.exit_code == 2
    assert "--json" in bad.output
    assert "--yaml" in bad.output


def test_conflicts_with_ignores_defaults_and_default_map(runner):
    @click.command()
    @click.option("--token", default="abc", conflicts_with=["--user"])
    @click.option("--user", default="alice")
    def cli(token, user):
        click.echo(f"{token}:{user}")

    # Default values do not conflict.
    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output == "abc:alice\\n"

    # default_map values also do not trigger conflicts.
    res_map = runner.invoke(cli, [], default_map={"token": "xyz", "user": "bob"})
    assert res_map.exit_code == 0
    assert res_map.output == "xyz:bob\\n"

    # Explicit CLI overrides for only one option do not conflict with the other's default.
    res_one = runner.invoke(cli, ["--token", "override"])
    assert res_one.exit_code == 0
    assert res_one.output == "override:alice\\n"


def test_conflicts_with_envvar_and_cli_combination(runner):
    @click.command()
    @click.option("--fast", is_flag=True, envvar="APP_FAST", conflicts_with=["slow"])
    @click.option("--slow", is_flag=True)
    def cli(fast, slow):
        click.echo("ok")

    res = runner.invoke(cli, ["--slow"], env={"APP_FAST": "1"})
    assert res.exit_code == 2
    assert "--fast" in res.output
    assert "--slow" in bad_output(res)


def bad_output(res):
    return res.output


def test_conflicts_with_help_metadata_and_self_conflict_validation(runner):
    with pytest.raises(ValueError, match="cannot conflict with itself"):
        click.Option(["--dup"], conflicts_with=["dup"])

    @click.command()
    @click.option("--alpha", is_flag=True, help="Alpha mode.", conflicts_with=["beta"])
    @click.option("--beta", is_flag=True, help="Beta mode.")
    def cli(alpha, beta):
        pass

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "conflicts with: beta" in help_res.output
"""

    return _Blueprint(
        title="Declarative Option Mutual Exclusion (`conflicts_with`)",
        summary="Adds `conflicts_with` parameter validation across CLI/env sources and surfaces conflicts in option help output.",
        modified_symbols=[
            "click.core.Parameter",
            "click.core.Command.parse_args",
            "click.core.Option.get_help_record",
            "click.core.Option.get_help_extra",
        ],
        instruction_md=instruction,
        edits=edits,
        test_rel_path="tests/test_generated_conflicts_with.py",
        test_code=test_code,
        assumptions=[
            "Conflicts apply only to explicitly supplied inputs (PROMPT, COMMANDLINE, ENVIRONMENT), not defaults.",
            "Parameter.to_info_dict() keys remain unchanged to preserve existing introspection contracts.",
        ],
    )


def _blueprint_ip_network_param_type() -> _Blueprint:
    instruction = """# Feature: `IPNetwork` Parameter Type (`click.IPNetwork`)

## Goal
Introduce a built-in `IPNetwork` `ParamType` in `click.types` (and re-export it at top-level `click.IPNetwork`) for parsing and validating IPv4/IPv6 CIDR networks using Python's standard `ipaddress` library.

## Requirements
1. **Class Definition & Exports (`click.types.IPNetwork`, `click.IPNetwork`)**:
   - Create `class IPNetwork(ParamType[ipaddress.IPv4Network | ipaddress.IPv6Network])` in `src/click/types.py`.
   - Re-export `IPNetwork` from `src/click/__init__.py`.
   - **Important import constraint:** Keep `click` lightweight at import time—import `ipaddress` lazily (inside `convert()` and/or under `if t.TYPE_CHECKING:`), **not** as a top-level runtime import in `click/types.py`.
2. **Initialization & Configuration**:
   - Signature: `def __init__(self, version: t.Literal[4, 6] | None = None, strict: bool = False) -> None`
   - Validate `version`: if `version not in (None, 4, 6)`, raise `ValueError`.
   - Store `self.version = version` and `self.strict = strict`.
   - Class attribute `name = "cidr"`.
3. **Metavar, `to_info_dict`, and `__repr__`**:
   - `get_metavar(self, param: Parameter, ctx: Context) -> str`:
     - Return `"IPv4_CIDR"` when `self.version == 4`, `"IPv6_CIDR"` when `self.version == 6`, and `"CIDR"` when `self.version is None`.
   - `to_info_dict(self) -> dict[str, t.Any]`:
     - Return `{"version": self.version, "strict": self.strict, **super().to_info_dict()}`.
   - `__repr__(self) -> str`:
     - Return `"IPNetwork()"` when default, or include configured non-default args cleanly (e.g., `f"IPNetwork(version={self.version!r}, strict={self.strict!r})"`).
4. **Conversion & Validation (`convert`)**:
   - Accept either an already-instantiated `ipaddress.IPv4Network` / `ipaddress.IPv6Network` or a `str` (strip surrounding whitespace before parsing).
   - When `self.version == 4`, parse with `ipaddress.IPv4Network(value, strict=self.strict)` (and reject `IPv6Network` instances via `self.fail(...)`).
   - When `self.version == 6`, parse with `ipaddress.IPv6Network(value, strict=self.strict)` (and reject `IPv4Network` instances via `self.fail(...)`).
   - When `self.version is None`, parse with `ipaddress.ip_network(value, strict=self.strict)`.
   - On `ValueError` or `TypeError` (or version mismatch), call `self.fail(...)` with a clear error message mentioning the invalid value.
"""

    edits = [
        FileEdit(
            path="src/click/types.py",
            search="""if t.TYPE_CHECKING:
    import typing_extensions as te""",
            replace="""if t.TYPE_CHECKING:
    import ipaddress

    import typing_extensions as te""",
        ),
        FileEdit(
            path="src/click/types.py",
            search="""class UUIDParameterType(ParamType[uuid.UUID]):""",
            replace="""class IPNetworkInfoDict(ParamTypeInfoDict):
    version: t.Literal[4, 6] | None
    strict: bool


class IPNetwork(ParamType["ipaddress.IPv4Network | ipaddress.IPv6Network"]):
    \"\"\"The IPNetwork type converts CIDR strings into ``ipaddress`` network objects.

    :param version: Restrict accepted networks to IPv4 (``4``) or IPv6 (``6``).
        Defaults to ``None``, accepting either version.
    :param strict: If ``True``, host bits must not be set in the CIDR input.
    \"\"\"

    name = "cidr"
    version: t.Literal[4, 6] | None
    strict: bool

    def __init__(
        self, version: t.Literal[4, 6] | None = None, strict: bool = False
    ) -> None:
        if version not in (None, 4, 6):
            raise ValueError(f"Invalid IP version {version!r}; expected None, 4, or 6.")
        self.version = version
        self.strict = strict

    def to_info_dict(self) -> IPNetworkInfoDict:
        return {
            "version": self.version,
            "strict": self.strict,
            **super().to_info_dict(),
        }

    def get_metavar(self, param: Parameter, ctx: Context) -> str:
        if self.version == 4:
            return "IPv4_CIDR"
        if self.version == 6:
            return "IPv6_CIDR"
        return "CIDR"

    def convert(
        self,
        value: t.Any,
        param: Parameter | None,
        ctx: Context | None,
    ) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
        import ipaddress

        if isinstance(value, ipaddress.IPv4Network):
            if self.version == 6:
                self.fail(
                    _("{value!r} is not a valid IPv6 network.").format(value=str(value)),
                    param,
                    ctx,
                )
            return value

        if isinstance(value, ipaddress.IPv6Network):
            if self.version == 4:
                self.fail(
                    _("{value!r} is not a valid IPv4 network.").format(value=str(value)),
                    param,
                    ctx,
                )
            return value

        if not isinstance(value, str):
            self.fail(
                _("{value!r} is not a valid CIDR network.").format(value=value),
                param,
                ctx,
            )

        cleaned = value.strip()
        try:
            if self.version == 4:
                return ipaddress.IPv4Network(cleaned, strict=self.strict)
            if self.version == 6:
                return ipaddress.IPv6Network(cleaned, strict=self.strict)
            return ipaddress.ip_network(cleaned, strict=self.strict)
        except ValueError as exc:
            self.fail(
                _("{value!r} is not a valid CIDR network: {reason}").format(
                    value=value, reason=exc
                ),
                param,
                ctx,
            )

    def __repr__(self) -> str:
        return f"IPNetwork(version={self.version!r}, strict={self.strict!r})"


class UUIDParameterType(ParamType[uuid.UUID]):""",
        ),
        FileEdit(
            path="src/click/__init__.py",
            search="""from .types import IntRange as IntRange
from .types import ParamType as ParamType""",
            replace="""from .types import IntRange as IntRange
from .types import IPNetwork as IPNetwork
from .types import ParamType as ParamType""",
        ),
    ]

    test_code = """import ipaddress
import pytest

import click


def test_ip_network_v4_and_v6_parsing(runner):
    @click.command()
    @click.option("--subnet", type=click.IPNetwork())
    def cli(subnet):
        click.echo(f"{type(subnet).__name__}:{subnet}")

    res4 = runner.invoke(cli, ["--subnet", " 192.168.1.42/24 "])
    assert res4.exit_code == 0
    assert res4.output == "IPv4Network:192.168.1.0/24\\n"

    res6 = runner.invoke(cli, ["--subnet", "2001:db8::/32"])
    assert res6.exit_code == 0
    assert res6.output == "IPv6Network:2001:db8::/32\\n"


def test_ip_network_version_and_strict_enforcement(runner):
    @click.command()
    @click.option("--v4", type=click.IPNetwork(version=4, strict=True))
    @click.option("--v6", type=click.IPNetwork(version=6))
    def cli(v4, v6):
        click.echo(f"{v4}|{v6}")

    # Strict rejects host bits set.
    bad_strict = runner.invoke(cli, ["--v4", "10.0.0.5/24"])
    assert bad_strict.exit_code == 2
    assert "not a valid CIDR network" in bad_strict.output

    # Version 4 rejects IPv6.
    bad_ver = runner.invoke(cli, ["--v4", "2001:db8::/32"])
    assert bad_ver.exit_code == 2

    # Valid strict v4 and v6 pass.
    ok = runner.invoke(cli, ["--v4", "10.0.0.0/24", "--v6", "::1/128"])
    assert ok.exit_code == 0
    assert ok.output == "10.0.0.0/24|::1/128\\n"


def test_ip_network_metavar_info_dict_and_direct_instance():
    with pytest.raises(ValueError):
        click.IPNetwork(version=5)  # type: ignore[arg-type]

    t_any = click.IPNetwork()
    t_v4 = click.IPNetwork(version=4, strict=True)
    t_v6 = click.IPNetwork(version=6)

    @click.command()
    @click.option("--a", type=t_any)
    @click.option("--b", type=t_v4)
    @click.option("--c", type=t_v6)
    def cli(a, b, c):
        pass

    with click.Context(cli) as ctx:
        assert cli.params[0].make_metavar(ctx) == "CIDR"
        assert cli.params[1].make_metavar(ctx) == "IPv4_CIDR"
        assert cli.params[2].make_metavar(ctx) == "IPv6_CIDR"

    assert t_v4.to_info_dict() == {
        "param_type": "IPNetwork",
        "name": "cidr",
        "version": 4,
        "strict": True,
    }
    net = ipaddress.IPv4Network("10.0.0.0/8")
    assert t_v4.convert(net, None, None) == net
    with pytest.raises(click.BadParameter):
        t_v6.convert(net, None, None)
"""

    return _Blueprint(
        title="`IPNetwork` Parameter Type (`click.IPNetwork`)",
        summary="Adds a lazy-importing `IPNetwork` ParamType supporting IPv4/IPv6 CIDR validation, strict host-bit checks, version filtering, and custom metavars.",
        modified_symbols=[
            "click.types.IPNetwork",
            "click.types.IPNetworkInfoDict",
            "click.IPNetwork",
        ],
        instruction_md=instruction,
        edits=edits,
        test_rel_path="tests/test_generated_ip_network.py",
        test_code=test_code,
        assumptions=[
            "Uses Python stdlib `ipaddress` lazily inside `convert()` to respect `tests/test_imports.py`.",
        ],
    )


def _blueprint_help_examples_section() -> _Blueprint:
    instruction = """# Feature: Structured `Examples` Help Section (`HelpFormatter.write_examples` & `Command.examples`)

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
"""

    edits = [
        FileEdit(
            path="src/click/formatting.py",
            search="""    @contextmanager
    def section(self, name: str) -> cabc.Generator[None]:""",
            replace="""    def write_examples(
        self,
        examples: cabc.Sequence[tuple[str, str]],
        title: str = "Examples",
    ) -> None:
        \"\"\"Writes a formatted Examples section into the buffer.

        :param examples: sequence of ``(command, description)`` pairs.
        :param title: heading title for the section.
        \"\"\"
        if not examples:
            return

        rows: list[tuple[str, str]] = []
        for cmd_text, desc in examples:
            prefix_cmd = cmd_text if cmd_text.startswith("$ ") else f"$ {cmd_text}"
            rows.append((prefix_cmd, desc))

        with self.section(_(title)):
            self.write_dl(rows)

    @contextmanager
    def section(self, name: str) -> cabc.Generator[None]:""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""    no_args_is_help: bool
    hidden: bool
    deprecated: bool | str""",
            replace="""    no_args_is_help: bool
    hidden: bool
    deprecated: bool | str
    examples: list[tuple[str, str]]""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        no_args_is_help: bool = False,
        hidden: bool = False,
        deprecated: bool | str = False,
    ) -> None:""",
            replace="""        no_args_is_help: bool = False,
        hidden: bool = False,
        deprecated: bool | str = False,
        examples: cabc.Sequence[tuple[str, str]] | None = None,
    ) -> None:""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        self.no_args_is_help = no_args_is_help
        self.hidden = hidden
        self.deprecated = deprecated""",
            replace="""        self.no_args_is_help = no_args_is_help
        self.hidden = hidden
        self.deprecated = deprecated
        self.examples = list(examples) if examples else []""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        self.format_options(ctx, formatter)
        self.format_epilog(ctx, formatter)""",
            replace="""        self.format_options(ctx, formatter)
        self.format_examples(ctx, formatter)
        self.format_epilog(ctx, formatter)""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""    def format_epilog(self, ctx: Context, formatter: HelpFormatter) -> None:""",
            replace="""    def format_examples(self, ctx: Context, formatter: HelpFormatter) -> None:
        \"\"\"Writes structured usage examples into the formatter if provided.\"\"\"
        if self.examples:
            formatter.write_examples(self.examples)

    def format_epilog(self, ctx: Context, formatter: HelpFormatter) -> None:""",
        ),
    ]

    test_code = """import click
from click.formatting import HelpFormatter


def test_help_formatter_write_examples_renders_and_skips_empty():
    empty_fmt = HelpFormatter(width=80)
    empty_fmt.write_examples([])
    assert empty_fmt.getvalue() == ""

    fmt = HelpFormatter(width=60)
    fmt.write_examples(
        [
            ("app init", "Initialize a new workspace"),
            ("$ app build --prod", "Compile release artifacts with optimizations enabled"),
        ],
        title="Usage Examples",
    )
    out = fmt.getvalue()
    assert "Usage Examples:" in out
    assert "  $ app init" in out
    assert "  $ app build --prod" in out
    assert "$ $ app build" not in out
    assert "Initialize a new workspace" in out


def test_command_examples_rendered_between_options_and_epilog(runner):
    @click.command(
        epilog="See docs for more details.",
        examples=[
            ("greet --name Ada", "Greet Ada by name."),
            ("greet --count 3", "Repeat greeting three times."),
        ],
    )
    @click.option("--name", default="world", help="Target name.")
    @click.option("--count", default=1, help="Repeat count.")
    def greet(name, count):
        \"\"\"Say hello.\"\"\"
        click.echo(name)

    res = runner.invoke(greet, ["--help"])
    assert res.exit_code == 0
    out = res.output
    assert "Options:" in out
    assert "Examples:" in out
    assert "$ greet --name Ada" in out
    assert "Greet Ada by name." in out
    assert out.index("Options:") < out.index("Examples:") < out.index("See docs for more details.")


def test_command_without_examples_attribute_and_empty_list(runner):
    @click.command(examples=[])
    def plain():
        \"\"\"Plain command.\"\"\"

    assert plain.examples == []
    res = runner.invoke(plain, ["--help"])
    assert res.exit_code == 0
    assert "Examples:" not in res.output
"""

    return _Blueprint(
        title="Structured Examples Help Section (`Command.examples` & `HelpFormatter.write_examples`)",
        summary="Adds `HelpFormatter.write_examples` and `Command(examples=...)` so CLI help pages render wrapped usage examples cleanly before the epilog.",
        modified_symbols=[
            "click.formatting.HelpFormatter.write_examples",
            "click.core.Command",
            "click.core.Command.format_examples",
            "click.core.Command.format_help",
        ],
        instruction_md=instruction,
        edits=edits,
        test_rel_path="tests/test_generated_help_examples.py",
        test_code=test_code,
        assumptions=[
            "Existing `Command.to_info_dict()` structure is preserved so legacy introspection assertions pass untouched.",
        ],
    )


def _blueprint_group_command_aliases() -> _Blueprint:
    instruction = """# Feature: First-Class Subcommand Aliases on `Group`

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
"""

    edits = [
        FileEdit(
            path="src/click/core.py",
            search="""    commands: cabc.MutableMapping[str, Command]
    invoke_without_command: bool
    subcommand_metavar: str
    chain: bool
    _result_callback: t.Callable[..., t.Any] | None""",
            replace="""    commands: cabc.MutableMapping[str, Command]
    invoke_without_command: bool
    subcommand_metavar: str
    chain: bool
    _result_callback: t.Callable[..., t.Any] | None
    _aliases: dict[str, str]
    _command_aliases: dict[str, list[str]]""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        #: The registered subcommands by their exported names.
        self.commands = commands""",
            replace="""        #: The registered subcommands by their exported names.
        self.commands = commands
        self._aliases = {}
        self._command_aliases = {}""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""    def add_command(self, cmd: Command, name: str | None = None) -> None:
        \"\"\"Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        \"\"\"
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_nested_chain(self, name, cmd, register=True)
        self.commands[name] = cmd""",
            replace="""    def add_command(
        self,
        cmd: Command,
        name: str | None = None,
        aliases: cabc.Sequence[str] | None = None,
    ) -> None:
        \"\"\"Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        \"\"\"
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_nested_chain(self, name, cmd, register=True)
        if name in self._aliases:
            raise ValueError(
                f"Command name {name!r} conflicts with an existing alias."
            )

        clean_aliases: list[str] = []
        for raw_alias in aliases or ():
            alias = raw_alias.strip()
            if not alias:
                raise ValueError("Command alias must not be empty.")
            if alias == name:
                raise ValueError(
                    f"Command {name!r} cannot register itself as an alias."
                )
            if alias in self.commands:
                raise ValueError(
                    f"Alias {alias!r} conflicts with existing command {alias!r}."
                )
            existing_target = self._aliases.get(alias)
            if existing_target is not None and existing_target != name:
                raise ValueError(
                    f"Alias {alias!r} is already registered for {existing_target!r}."
                )
            if alias not in clean_aliases:
                clean_aliases.append(alias)

        self.commands[name] = cmd
        if clean_aliases:
            stored = self._command_aliases.setdefault(name, [])
            for alias in clean_aliases:
                self._aliases[alias] = name
                if alias not in stored:
                    stored.append(alias)""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        if self.command_class and kwargs.get("cls") is None:
            kwargs["cls"] = self.command_class

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd)
            return cmd""",
            replace="""        if self.command_class and kwargs.get("cls") is None:
            kwargs["cls"] = self.command_class

        aliases = kwargs.pop("aliases", None)

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd, aliases=aliases)
            return cmd""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        if self.group_class is not None and kwargs.get("cls") is None:
            if self.group_class is type:
                kwargs["cls"] = type(self)
            else:
                kwargs["cls"] = self.group_class

        def decorator(f: t.Callable[..., t.Any]) -> Group:
            cmd: Group = group(*args, **kwargs)(f)
            self.add_command(cmd)
            return cmd""",
            replace="""        if self.group_class is not None and kwargs.get("cls") is None:
            if self.group_class is type:
                kwargs["cls"] = type(self)
            else:
                kwargs["cls"] = self.group_class

        aliases = kwargs.pop("aliases", None)

        def decorator(f: t.Callable[..., t.Any]) -> Group:
            cmd: Group = group(*args, **kwargs)(f)
            self.add_command(cmd, aliases=aliases)
            return cmd""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        \"\"\"Given a context and a command name, this returns a :class:`Command`
        object if it exists or returns ``None``.
        \"\"\"
        return self.commands.get(cmd_name)""",
            replace="""    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        \"\"\"Given a context and a command name, this returns a :class:`Command`
        object if it exists or returns ``None``.
        \"\"\"
        cmd = self.commands.get(cmd_name)
        if cmd is not None:
            return cmd
        canonical = self._aliases.get(cmd_name)
        if canonical is not None:
            return self.commands.get(canonical)
        return None""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        # allow for 3 times the default spacing
        if len(commands):
            limit = formatter.width - 6 - max(len(cmd[0]) for cmd in commands)

            rows = []
            for subcommand, cmd in commands:
                help = cmd.get_short_help_str(limit)
                rows.append((subcommand, help))""",
            replace="""        # allow for 3 times the default spacing
        if len(commands):
            labeled: list[tuple[str, Command]] = []
            for subcommand, cmd in commands:
                aliases = self._command_aliases.get(subcommand)
                label = (
                    f"{subcommand} ({', '.join(aliases)})" if aliases else subcommand
                )
                labeled.append((label, cmd))

            limit = formatter.width - 6 - max(len(label) for label, _ in labeled)

            rows = []
            for label, cmd in labeled:
                help = cmd.get_short_help_str(limit)
                rows.append((label, help))""",
        ),
        FileEdit(
            path="src/click/core.py",
            search="""        if cmd is None and not ctx.resilient_parsing:
            if _split_opt(cmd_name)[0]:
                self.parse_args(ctx, args)
            raise NoSuchCommand(cmd_name, possibilities=self.commands, ctx=ctx)
        return cmd_name if cmd else None, cmd, args[1:]""",
            replace="""        if cmd is None and not ctx.resilient_parsing:
            if _split_opt(cmd_name)[0]:
                self.parse_args(ctx, args)
            possibilities = [*self.commands, *self._aliases]
            raise NoSuchCommand(cmd_name, possibilities=possibilities, ctx=ctx)
        resolved_name = self._aliases.get(cmd_name, cmd_name) if cmd else None
        return resolved_name, cmd, args[1:]""",
        ),
    ]

    test_code = """import pytest

import click


def test_group_command_aliases_dispatch_and_canonical_invoked_name(runner):
    seen = []

    @click.group()
    @click.pass_context
    def cli(ctx):
        seen.append(("group", ctx.invoked_subcommand))

    @cli.command(aliases=["d", "dep"])
    @click.option("--env", default="prod")
    def deploy(env):
        \"\"\"Deploy the application.\"\"\"
        click.echo(f"deploying:{env}")

    @cli.group(aliases=["db"])
    def database():
        \"\"\"Database tools.\"\"\"

    @database.command(aliases=["m"])
    def migrate():
        click.echo("migrated")

    res_canon = runner.invoke(cli, ["deploy", "--env", "staging"])
    assert res_canon.exit_code == 0
    assert res_canon.output == "deploying:staging\\n"

    res_alias = runner.invoke(cli, ["d", "--env", "qa"])
    assert res_alias.exit_code == 0
    assert res_alias.output == "deploying:qa\\n"
    assert seen[-1] == ("group", "deploy")

    res_nested = runner.invoke(cli, ["db", "m"])
    assert res_nested.exit_code == 0
    assert res_nested.output == "migrated\\n"


def test_group_aliases_help_display_no_duplicates(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls", "l"])
    def list_items():
        \"\"\"List available items.\"\"\"

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "list-items (ls, l)" in help_res.output
    assert help_res.output.count("List available items.") == 1


def test_group_alias_collision_and_validation_errors():
    @click.group()
    def cli():
        pass

    @cli.command()
    def status():
        pass

    @click.command()
    def check():
        pass

    with pytest.raises(ValueError, match="empty"):
        cli.add_command(check, aliases=["  "])

    with pytest.raises(ValueError, match="itself"):
        cli.add_command(check, aliases=["check"])

    with pytest.raises(ValueError, match="conflicts with existing command"):
        cli.add_command(check, aliases=["status"])

    cli.add_command(check, aliases=["chk"])
    with pytest.raises(ValueError, match="already registered"):
        @cli.command(aliases=["chk"])
        def other():
            pass

    with pytest.raises(ValueError, match="conflicts with an existing alias"):
        @cli.command(name="chk")
        def conflicting_cmd():
            pass
"""

    return _Blueprint(
        title="First-Class Subcommand Aliases on `Group`",
        summary="Adds `aliases` registration, canonical command dispatch, collision validation, and inline help display on `click.Group`.",
        modified_symbols=[
            "click.core.Group",
            "click.core.Group.add_command",
            "click.core.Group.command",
            "click.core.Group.group",
            "click.core.Group.get_command",
            "click.core.Group.resolve_command",
            "click.core.Group.format_commands",
        ],
        instruction_md=instruction,
        edits=edits,
        test_rel_path="tests/test_generated_group_aliases.py",
        test_code=test_code,
        assumptions=[
            "Aliases resolve to canonical command names in `ctx.invoked_subcommand` and render inline in `Commands:` without duplicating entries.",
        ],
    )


def _blueprint_choice_completion_descriptions() -> _Blueprint:
    instruction = """# Feature: Per-Choice Completion Descriptions (`Choice` Metadata in Shell Completion)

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
"""

    edits = [
        FileEdit(
            path="src/click/types.py",
            search="""    choices: tuple[_ValueT_co, ...]
    case_sensitive: bool

    def __init__(
        self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True
    ) -> None:
        self.choices = tuple(choices)
        self.case_sensitive = case_sensitive""",
            replace="""    choices: tuple[_ValueT_co, ...]
    case_sensitive: bool
    descriptions: dict[_ValueT_co, str]

    def __init__(
        self,
        choices: cabc.Iterable[_ValueT_co] | cabc.Mapping[_ValueT_co, str],
        case_sensitive: bool = True,
        descriptions: cabc.Mapping[_ValueT_co, str] | None = None,
    ) -> None:
        self.choices = tuple(choices)
        self.case_sensitive = case_sensitive
        self.descriptions = {}
        if isinstance(choices, cabc.Mapping):
            for key, desc in choices.items():
                if desc:
                    self.descriptions[key] = str(desc)
        if descriptions is not None:
            for key, desc in descriptions.items():
                if desc:
                    self.descriptions[key] = str(desc)""",
        ),
        FileEdit(
            path="src/click/types.py",
            search="""    def shell_complete(
        self, ctx: Context, param: Parameter, incomplete: str
    ) -> list[CompletionItem]:
        \"\"\"Complete choices that start with the incomplete value.

        :param ctx: Invocation context for this command.
        :param param: The parameter that is requesting completion.
        :param incomplete: Value being completed. May be empty.

        .. versionadded:: 8.0
        \"\"\"
        from click.shell_completion import CompletionItem

        str_choices = [self.normalize_choice(choice, ctx) for choice in self.choices]
        if self.case_sensitive:
            matched = (c for c in str_choices if c.startswith(incomplete))
        else:
            incomplete = incomplete.lower()
            matched = (c for c in str_choices if c.lower().startswith(incomplete))

        return [CompletionItem(c) for c in matched]""",
            replace="""    def get_description(
        self, choice: object, ctx: Context | None = None
    ) -> str | None:
        \"\"\"Return the optional description configured for ``choice``.\"\"\"
        if choice in self.descriptions:
            return self.descriptions[choice]  # type: ignore[index]
        target = self.normalize_choice(choice, ctx)
        for key, desc in self.descriptions.items():
            if self.normalize_choice(key, ctx) == target:
                return desc
        return None

    def shell_complete(
        self, ctx: Context, param: Parameter, incomplete: str
    ) -> list[CompletionItem]:
        \"\"\"Complete choices that start with the incomplete value.

        :param ctx: Invocation context for this command.
        :param param: The parameter that is requesting completion.
        :param incomplete: Value being completed. May be empty.

        .. versionadded:: 8.0
        \"\"\"
        from click.shell_completion import CompletionItem

        pairs = [
            (choice, self.normalize_choice(choice, ctx)) for choice in self.choices
        ]
        if self.case_sensitive:
            matched = [
                (orig, normed) for orig, normed in pairs if normed.startswith(incomplete)
            ]
        else:
            incomplete_low = incomplete.lower()
            matched = [
                (orig, normed)
                for orig, normed in pairs
                if normed.lower().startswith(incomplete_low)
            ]

        return [
            CompletionItem(normed, help=self.get_description(orig, ctx))
            for orig, normed in matched
        ]""",
        ),
    ]

    test_code = """import click
from click.shell_completion import ShellComplete


def test_choice_mapping_attaches_completion_descriptions():
    choice = click.Choice(
        {
            "json": "Machine-readable JSON output",
            "table": "Aligned terminal table",
            "csv": "",
        }
    )

    @click.command()
    @click.option("--format", "fmt", type=choice)
    def cli(fmt):
        click.echo(fmt)

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    items = comp.get_completions(["--format"], "")
    by_val = {item.value: item.help for item in items}
    assert by_val == {
        "json": "Machine-readable JSON output",
        "table": "Aligned terminal table",
        "csv": None,
    }

    filtered = comp.get_completions(["--format"], "j")
    assert [(i.value, i.help) for i in filtered] == [
        ("json", "Machine-readable JSON output")
    ]


def test_choice_explicit_descriptions_and_case_insensitive():
    choice = click.Choice(
        ["Fast", "Slow"],
        case_sensitive=False,
        descriptions={"Fast": "Low latency mode"},
    )

    @click.command()
    @click.option("--mode", type=choice)
    def cli(mode):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    items = comp.get_completions(["--mode"], "F")
    assert len(items) == 1
    assert items[0].value == "fast"
    assert items[0].help == "Low latency mode"


def test_choice_descriptions_preserve_to_info_dict():
    choice = click.Choice({"a": "first", "b": "second"})
    assert choice.descriptions == {"a": "first", "b": "second"}
    assert choice.to_info_dict() == {
        "param_type": "Choice",
        "name": "choice",
        "choices": ("a", "b"),
        "case_sensitive": True,
    }
"""

    return _Blueprint(
        title="Per-Choice Shell Completion Descriptions (`Choice.descriptions`)",
        summary="Enables `click.Choice` to accept choice-to-help mappings and surface choice descriptions through `CompletionItem.help`.",
        modified_symbols=[
            "click.types.Choice",
            "click.types.Choice.__init__",
            "click.types.Choice.get_description",
            "click.types.Choice.shell_complete",
        ],
        instruction_md=instruction,
        edits=edits,
        test_rel_path="tests/test_generated_choice_descriptions.py",
        test_code=test_code,
        assumptions=[
            "Existing `Choice.to_info_dict()` schema is unchanged for backward compatibility.",
        ],
    )


_BLUEPRINTS: dict[str, _Blueprint] = {
    "click-option-conflicts-with": _blueprint_option_conflicts_with(),
    "click-ip-network-param-type": _blueprint_ip_network_param_type(),
    "click-help-examples-section": _blueprint_help_examples_section(),
    "click-group-command-aliases": _blueprint_group_command_aliases(),
    "click-choice-completion-descriptions": _blueprint_choice_completion_descriptions(),
}


def synthesize_task_from_blueprint(
    repo_dir: Path,
    profile: RepoProfile,
    variation: VariationSpec,
    python_exe: str,
) -> GeneratedTaskSpec:
    """Apply an AST-grounded feature blueprint in a clean git clone, verify nop/oracle,
    and collect exact regression + feature node IDs.
    """
    bp = _BLUEPRINTS.get(variation.task_id)
    if bp is None:
        raise KeyError(
            f"No offline blueprint registered for variation {variation.task_id!r}. "
            "Set an LLM API key and run with `--mode llm` for open-ended generation."
        )

    patch_diff = apply_edits_and_diff(repo_dir, profile.base_commit, bp.edits)
    fail_to_pass = collect_test_nodeids(
        repo_dir=repo_dir,
        base_commit=profile.base_commit,
        test_files=[],
        python_exe=python_exe,
        patch_diff=patch_diff,
        extra_test_file=(bp.test_rel_path, bp.test_code),
    )
    ok, msg = quick_gate_check(
        repo_dir=repo_dir,
        base_commit=profile.base_commit,
        patch_diff=patch_diff,
        test_rel_path=bp.test_rel_path,
        test_code=bp.test_code,
        fail_to_pass=fail_to_pass,
        pass_to_pass_files=variation.suggested_test_files,
        python_exe=python_exe,
    )
    if not ok:
        raise RuntimeError(f"Blueprint pre-validation failed for {variation.task_id}: {msg}")

    pass_to_pass = collect_test_nodeids(
        repo_dir=repo_dir,
        base_commit=profile.base_commit,
        test_files=variation.suggested_test_files,
        python_exe=python_exe,
    )

    return GeneratedTaskSpec(
        task_id=variation.task_id,
        title=bp.title,
        subsystem=variation.subsystem,
        feature_category=variation.feature_category,
        difficulty=variation.difficulty,
        summary=bp.summary,
        instruction_md=bp.instruction_md,
        target_files=sorted({e.path for e in bp.edits}),
        modified_symbols=bp.modified_symbols,
        patch_diff=patch_diff,
        test_rel_path=bp.test_rel_path,
        test_code=bp.test_code,
        fail_to_pass=fail_to_pass,
        pass_to_pass=pass_to_pass,
        generator_mode="blueprint",
        generator_model="ast-blueprint-catalog-v1",
        assumptions=bp.assumptions,
    )
