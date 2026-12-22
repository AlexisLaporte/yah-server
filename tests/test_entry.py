"""L'entrée par mot de passe, et une installation mal réglée qui ne démarre pas."""
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from conftest import ORIGIN
from fastapi import HTTPException
from fastapi.testclient import TestClient

from yah import entry as entries, settings
from yah.app import create_app
from yah.auth import new_token, token_digest
from yah.push import Push

PASSWORD = "un mot de passe d'essai"


@pytest.fixture
def entry():
    return entries.ByPassword("Camille", entries.new_hash(PASSWORD))


@pytest.fixture
def client(app_database, entry):
    app = create_app(app_database, entry=entry, notifier=Push(None))
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as opened:
        yield opened


def enter(client, password=PASSWORD, target="/equipe", origin=ORIGIN):
    return client.post("/entrer", data={"password": password, "vers": target}, headers={"Origin": origin})


def test_the_person_logs_in_and_out(client):
    asked = client.get("/edit?q=ship")
    assert asked.status_code == 303 and asked.headers["location"] == "/entrer?vers=%2Fedit%3Fq%3Dship"
    assert "Mot de passe" in client.get(asked.headers["location"]).text
    assert enter(client, "autre").status_code == 401 and client.get("/equipe").status_code == 303
    opened = enter(client, target="/edit?q=ship")
    assert opened.status_code == 303 and opened.headers["location"] == "/edit?q=ship"
    cookie = opened.headers["set-cookie"]
    assert cookie.startswith("__Host-yah=") and all(one in cookie for one in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    assert "Camille" in client.get("/equipe").text
    # Se déconnecter ferme la connexion chez yah : le cookie, même gardé ailleurs, ne vaut plus rien.
    kept = dict(client.cookies)
    client.post("/sortir", headers={"Origin": ORIGIN})
    assert client.get("/equipe").status_code == 303
    client.cookies.update(kept)
    assert client.get("/equipe").status_code == 303


def test_login_refuses_forged_requests_and_foreign_targets(client, database):
    assert enter(client, origin="https://ailleurs.test").status_code == 403
    for target in ("https://ailleurs.test", "//ailleurs.test", "/\\ailleurs.test", "/a\r\nb"):
        assert enter(client, target=target).headers["location"] == "/equipe"
    assert client.get("/equipe").status_code == 200
    # Expirée, ou ouverte sous un autre mot de passe : elle ne vaut plus rien.
    for change in ("expires_at = now()", "expires_at = now() + interval '1 day', password_key = '\\x00'"):
        with psycopg.connect(database) as conn:
            conn.execute(f"UPDATE logins SET {change}")
        assert client.get("/equipe").status_code == 303


def test_password_tries_are_limited_by_address(entry):
    for _ in range(entries.TRIES):
        assert not entry.try_password("faux", "2001:db8::1")
    for same in ("2001:db8::1", "2001:db8::2"):
        with pytest.raises(HTTPException, match="429"):
            entry.try_password(PASSWORD, same)
    # Celui qui insiste ne bloque pas la personne, qui vient d'ailleurs.
    assert entry.try_password(PASSWORD, "192.0.2.7")


def test_an_ipv6_block_does_not_multiply_the_tries(entry):
    """Un /48 tient 65 536 fois un /64 : changer de /64 à chaque essai ne suffit pas."""
    for rank in range(entries.AROUND):
        entry._count_try(entries._networks(f"2001:db8:0:{rank:x}::1"))
    with pytest.raises(HTTPException, match="429"):
        entry._count_try(entries._networks("2001:db8:0:ffff::1"))
    entry._count_try(entries._networks("2001:db8:1::1"))


def test_simultaneous_tries_each_count(entry):
    """Cinquante essais à la fois depuis une adresse : dix comptent, pas un de plus."""
    def one(_):
        try:
            return entry._count_try(entries._networks("192.0.2.9")) is None
        except HTTPException:
            return False
    with ThreadPoolExecutor(50) as pool:
        assert sum(pool.map(one, range(50))) == entries.TRIES


def test_a_machine_needs_only_its_token(client, database):
    token = new_token()
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO machines (name, token_sha256) VALUES ('poste', %s)", (token_digest(token),))
    assert client.get("/models").status_code == 401
    assert client.get("/models", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    # Le jeton d'une machine n'ouvre jamais les pages de la personne.
    assert client.get("/equipe", headers={"Authorization": f"Bearer {token}"}).status_code == 303
    assert client.get("/openapi.json").status_code == 404 and client.get("/docs").status_code == 404


def test_the_login_page_exists_only_with_a_password(app_client):
    assert app_client.get("/entrer").status_code == 404


ALL = ("YAH_ACCESS_ISSUER", "YAH_ACCESS_AUDIENCE", "YAH_PASSWORD_HASH", "YAH_PERSON", "YAH_PEOPLE")


@pytest.mark.parametrize("given, said", [
    ({}, "aucune entrée"),
    ({"YAH_ACCESS_ISSUER": "https://e.test"}, "YAH_ACCESS_AUDIENCE"),
    ({"YAH_ACCESS_AUDIENCE": "a", "YAH_PASSWORD_HASH": "b"}, "deux entrées"),
    ({"YAH_PASSWORD_HASH": "motdepasse", "YAH_PERSON": "Camille"}, "yah password"),
    ({"YAH_PASSWORD_HASH": "motdepasse"}, "YAH_PERSON"),
])
def test_a_bad_entry_does_not_start(monkeypatch, given, said):
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    for name, value in given.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=said):
        entries.from_env()


def test_missing_settings_are_all_named(monkeypatch):
    monkeypatch.delenv("YAH_ORIGIN")
    monkeypatch.delenv("YAH_TIMEZONE")
    with pytest.raises(RuntimeError, match="YAH_ORIGIN, YAH_TIMEZONE"):
        settings.check()
