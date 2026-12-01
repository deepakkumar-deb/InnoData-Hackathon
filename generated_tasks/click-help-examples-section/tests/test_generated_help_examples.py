import click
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
        """Say hello."""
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
        """Plain command."""

    assert plain.examples == []
    res = runner.invoke(plain, ["--help"])
    assert res.exit_code == 0
    assert "Examples:" not in res.output
