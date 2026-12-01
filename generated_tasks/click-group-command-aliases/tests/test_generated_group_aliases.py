import pytest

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
        """Deploy the application."""
        click.echo(f"deploying:{env}")

    @cli.group(aliases=["db"])
    def database():
        """Database tools."""

    @database.command(aliases=["m"])
    def migrate():
        click.echo("migrated")

    res_canon = runner.invoke(cli, ["deploy", "--env", "staging"])
    assert res_canon.exit_code == 0
    assert res_canon.output == "deploying:staging\n"

    res_alias = runner.invoke(cli, ["d", "--env", "qa"])
    assert res_alias.exit_code == 0
    assert res_alias.output == "deploying:qa\n"
    assert seen[-1] == ("group", "deploy")

    res_nested = runner.invoke(cli, ["db", "m"])
    assert res_nested.exit_code == 0
    assert res_nested.output == "migrated\n"


def test_group_aliases_help_display_no_duplicates(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls", "l"])
    def list_items():
        """List available items."""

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
