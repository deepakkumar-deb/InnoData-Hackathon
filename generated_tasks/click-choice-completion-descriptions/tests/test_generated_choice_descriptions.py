import click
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
