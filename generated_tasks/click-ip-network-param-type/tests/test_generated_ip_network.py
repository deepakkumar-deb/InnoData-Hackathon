import ipaddress
import pytest

import click


def test_ip_network_v4_and_v6_parsing(runner):
    @click.command()
    @click.option("--subnet", type=click.IPNetwork())
    def cli(subnet):
        click.echo(f"{type(subnet).__name__}:{subnet}")

    res4 = runner.invoke(cli, ["--subnet", " 192.168.1.42/24 "])
    assert res4.exit_code == 0
    assert res4.output == "IPv4Network:192.168.1.0/24\n"

    res6 = runner.invoke(cli, ["--subnet", "2001:db8::/32"])
    assert res6.exit_code == 0
    assert res6.output == "IPv6Network:2001:db8::/32\n"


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
    assert ok.output == "10.0.0.0/24|::1/128\n"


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
