import pytest

from conftest import assertion
from yah import cli


def test_machine_add_prints_a_token_that_opens_the_api(app_client, database, monkeypatch, capsys):
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    cli.main(["machine", "add", "portable"])
    token = capsys.readouterr().out.strip()
    headers = {"Authorization": f"Bearer {token}", "Cf-Access-Jwt-Assertion": assertion()}
    assert app_client.get("/reservations", headers=headers).status_code == 200
    cli.main(["machine", "rotate", "portable"])
    assert capsys.readouterr().out.strip() != token
    app_client.app.state.tokens.clear()
    assert app_client.get("/reservations", headers=headers).status_code == 401
    with pytest.raises(SystemExit, match="navigateur"):
        cli.main(["machine", "add", "navigateur"])


def test_pause_from_the_server(machines, database, monkeypatch, capsys):
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    cli.main(["pause", "on"])
    assert machines["serveur"].call("GET", "/delivery").json()["paused"]["by"] == "administration"
    cli.main(["pause", "off"])
    assert machines["serveur"].call("GET", "/delivery").json()["paused"] is None
    assert "pause levée" in capsys.readouterr().out


def test_settings_are_checked_before_the_database_is_touched(monkeypatch, capsys):
    """Sans base ni compte de migration : la livraison le lance avant « migrate »."""
    monkeypatch.delenv("YAH_MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.setenv("YAH_ACCESS_ISSUER", "https://equipe.cloudflareaccess.com")
    monkeypatch.setenv("YAH_ACCESS_AUDIENCE", "aud")
    cli.main(["check"])
    assert "Cloudflare Access" in capsys.readouterr().out
    monkeypatch.delenv("YAH_WORKSPACE_ROOT")
    with pytest.raises(SystemExit, match="YAH_WORKSPACE_ROOT"):
        cli.main(["check"])
