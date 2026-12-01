import pytest

import click


def test_conflicts_with_cli_raises_usage_error(runner):
    @click.command()
    @click.option("--json", "as_json", is_flag=True, conflicts_with=["yaml"])
    @click.option("--yaml", is_flag=True)
    def cli(as_json, yaml):
        click.echo(f"{as_json}:{yaml}")

    ok = runner.invoke(cli, ["--json"])
    assert ok.exit_code == 0
    assert ok.output == "True:False\n"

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
    assert res.output == "abc:alice\n"

    # default_map values also do not trigger conflicts.
    res_map = runner.invoke(cli, [], default_map={"token": "xyz", "user": "bob"})
    assert res_map.exit_code == 0
    assert res_map.output == "xyz:bob\n"

    # Explicit CLI overrides for only one option do not conflict with the other's default.
    res_one = runner.invoke(cli, ["--token", "override"])
    assert res_one.exit_code == 0
    assert res_one.output == "override:alice\n"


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
