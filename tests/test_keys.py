"""Les clés de machine : inscrites par la personne, des jetons d'une heure, une demande qui ne sert qu'une fois."""
import base64
import time
import uuid

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import HTTPException
from fastapi.testclient import TestClient
from conftest import assertion, make_app
from psycopg.rows import dict_row
from starlette.websockets import WebSocketDisconnect
from yah import cli, keys
from yah.space import Space

HERE = {"Cf-Access-Jwt-Assertion": assertion(expires_in=3600)}


class Desk:
    """Une machine et sa clé."""

    def __init__(self, client, name="atelier"):
        self.client, self.name, self.key = client, name, Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    def enrol(self):
        return self.client.post("/machines/enrol", headers=HERE, json={"machine": self.name, "publicKey": base64.b64encode(self.public).decode()})

    def signed(self, key=None, **changed) -> str:
        now = int(time.time())
        claims = {"iss": keys.fingerprint(self.public), "aud": keys.audience(), "iat": now, "exp": now + 60, "jti": uuid.uuid4().hex, **changed}
        return jwt.encode({name: value for name, value in claims.items() if value is not None}, key or self.key, algorithm="EdDSA")

    def ask(self, signed=None):
        return self.client.post("/machines/token", headers=HERE, json={"assertion": signed or self.signed()})

    def token(self) -> str:
        answer = self.ask()
        assert answer.status_code == 200, answer.text
        return answer.json()["token"]


def use(client, token, path="/team"):
    return client.get(path, headers={**HERE, "Authorization": f"Bearer {token}"}).status_code


@pytest.fixture
def db(app_client, app_database):
    """La base sous le rôle du service, pour les gestes de la personne."""
    with psycopg.connect(app_database, row_factory=dict_row, autocommit=True) as conn:
        yield conn


@pytest.fixture
def owner(database):
    with psycopg.connect(database, row_factory=dict_row, autocommit=True) as conn:
        yield conn


def approved(db, desk, replaces=False):
    made = desk.enrol().json()
    with db.transaction():
        keys.approve(db, "Camille", made["code"], made["fingerprint"], replaces)
    return desk


def refused(status, gesture, *given):
    with pytest.raises(HTTPException) as error:
        gesture(*given)
    assert error.value.status_code == status


def test_a_machine_enters_only_once_approved(app_client, db):
    desk = Desk(app_client)
    made = desk.enrol()
    assert made.status_code == 201 and made.json()["audience"] == keys.audience() and made.headers["cache-control"] == "no-store"
    assert desk.ask().status_code == 401
    code, seen = made.json()["code"], made.json()["fingerprint"]
    refused(404, keys.approve, db, "Camille", "2" * 10, seen, False)
    refused(409, keys.approve, db, "Camille", code, "0" * 64, False)
    # Tapé à la main : ni la casse ni les espaces ne comptent.
    assert keys.approve(db, "Camille", f" {code[:5].lower()}-{code[5:]} ", seen, False) == "atelier"
    refused(404, keys.approve, db, "Camille", code, seen, True)
    token = desk.token()
    assert use(app_client, token) == 200 and desk.enrol().status_code == 409


def test_a_code_expires_and_waiting_ones_are_bounded(app_client, db, owner):
    made = Desk(app_client).enrol().json()
    owner.execute("UPDATE machine_enrolments SET expires_at = now()")
    refused(404, keys.approve, db, "Camille", made["code"], made["fingerprint"], False)
    answers = [Desk(app_client, f"m{rank}").enrol().status_code for rank in range(keys.WAITING_HERE + 1)]
    assert answers == [201] * keys.WAITING_HERE + [429]
    assert app_client.post("/machines/enrol", headers=HERE, json={"machine": "x", "publicKey": "AAAA"}).status_code == 422


def test_a_known_name_is_replaced_only_knowingly(app_client, db, owner):
    first, second = approved(db, Desk(app_client)), Desk(app_client)
    old = first.token()
    made = second.enrol().json()
    refused(409, keys.approve, db, "Camille", made["code"], made["fingerprint"], False)
    keys.approve(db, "Camille", made["code"], made["fingerprint"], True)
    app_client.app.state.tokens.clear()
    assert use(app_client, old) == 401 and first.ask().status_code == 401 and use(app_client, second.token()) == 200
    assert [row["revoked_at"] is None for row in db.execute("SELECT revoked_at FROM machine_keys ORDER BY id")] == [False, True]
    # Retirée par l'administration : son nom ne sert plus.
    owner.execute("UPDATE machines SET revoked_at = now()")
    third = Desk(app_client).enrol().json()
    refused(409, keys.approve, db, "Camille", third["code"], third["fingerprint"], True)


def test_the_lasting_token_ends_with_the_first_key(app_client, db, machines, database, monkeypatch):
    lasting = machines["portable"].token
    assert use(app_client, lasting) == 200
    desk = approved(db, Desk(app_client, "portable"), replaces=True)
    app_client.app.state.tokens.clear()
    assert use(app_client, lasting) == 401 and use(app_client, desk.token()) == 200 and use(app_client, machines["serveur"].token) == 200
    # Révoquer la clé ne le ranime pas, et l'administration n'en refait pas.
    keys.revoke(db, "portable")
    app_client.app.state.tokens.clear()
    assert use(app_client, lasting) == 401
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    with pytest.raises(SystemExit, match="clé approuvée"):
        cli.main(["machine", "rotate", "portable"])


def test_a_request_serves_once_even_after_a_restart(app_client, app_database, db):
    desk = approved(db, Desk(app_client))
    signed = desk.signed()
    assert desk.ask(signed).status_code == 200 and desk.ask(signed).status_code == 401
    with TestClient(make_app(app_database)) as again:
        desk.client = again
        assert desk.ask(signed).status_code == 401 and desk.ask().status_code == 200


def test_every_forged_or_dated_request_is_refused(app_client, db):
    desk, now = approved(db, Desk(app_client)), int(time.time())
    forged = [desk.signed(key=Ed25519PrivateKey.generate()), desk.signed(iss="0" * 64), "x.y.z",
              desk.signed(aud="https://ailleurs.test/machines/token#"), desk.signed(aud=keys.audience() + "lou"), desk.signed(aud=[keys.audience()]),
              desk.signed(iat=now - 200, exp=now - 140), desk.signed(iat=now + 120, exp=now + 180), desk.signed(exp=now + 3600),
              desk.signed(exp=now - 5, iat=now + 5), desk.signed(jti="court"), desk.signed(jti="\x00" * 20), desk.signed(iss="\x00" * 64), desk.signed(iss="é" * 64), *(desk.signed(**{one: None}) for one in keys.CLAIMS),
              jwt.encode(jwt.decode(desk.signed(), options={"verify_signature": False}), None, algorithm="none"),
              jwt.encode(jwt.decode(desk.signed(), options={"verify_signature": False}), desk.public, algorithm="HS256")]
    assert {desk.ask(one).status_code for one in forged} == {401} and desk.ask().status_code == 200
    # Le même espace ailleurs dans le service n'a pas la même adresse.
    from yah import space
    space.enter(Space("lou"))
    try:
        assert keys.audience().endswith("#lou")
    finally:
        space.enter(Space())


def test_a_token_ends_and_yields_to_the_next(app_client, db, owner):
    desk = approved(db, Desk(app_client))
    first, second = desk.token(), desk.token()
    left = {row["left"] <= keys.RETIRE_S for row in db.execute("SELECT extract(epoch FROM expires_at - now()) AS left FROM machine_tokens")}
    assert left == {True, False} and use(app_client, first) == use(app_client, second) == 200
    owner.execute("UPDATE machine_tokens SET expires_at = now()")
    app_client.app.state.tokens.clear()
    assert use(app_client, second) == 401
    # Gardé en mémoire, il ne dépasse pas sa fin.
    third = desk.token()
    owner.execute("UPDATE machine_tokens SET expires_at = now() + interval '1 second'")
    assert use(app_client, third) == 200
    time.sleep(1.1)
    assert use(app_client, third) == 401 and app_client.app.state.tokens == {}
    owner.execute("UPDATE machine_keys SET last_at = now() - interval '31 days'")
    assert desk.ask().status_code == 403


def test_a_machine_token_opens_neither_mcp_nor_the_person(app_client, db):
    token = approved(db, Desk(app_client)).token()
    headers = {**HERE, "Authorization": f"Bearer {token}"}
    assert app_client.post("/mcp", headers=headers, json={}).status_code == 403
    assert app_client.get("/equipe", headers=headers, follow_redirects=False).status_code == 403


def test_a_revoked_machine_loses_its_socket(app_client, db, monkeypatch):
    monkeypatch.setattr("yah.routes.screens.CHECK_S", 0.05)
    desk = approved(db, Desk(app_client))
    headers = {**HERE, "Authorization": f"Bearer {desk.token()}"}
    with app_client.websocket_connect("/machines/atelier/screens/live", headers=headers) as socket:
        with db.transaction():
            assert keys.revoke(db, "atelier")
        app_client.app.state.tokens.clear()
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_text()
    assert closed.value.code == 4403 and desk.ask().status_code == 401


def test_two_networks_warn_and_a_pinned_machine_speaks_from_home_only(app_client, db, owner):
    desk = approved(db, Desk(app_client))
    key = db.execute("SELECT * FROM machine_keys").fetchone()
    alerts = lambda: [(row["kind"], row["network"]) for row in db.execute("SELECT kind, network FROM machine_alerts ORDER BY id")]  # noqa: E731
    assert keys.noted(db, key, "192.0.2.1") and alerts() == []
    assert keys.noted(db, key, "192.0.2.2") and keys.noted(db, key, "192.0.2.1") and keys.noted(db, key, "192.0.2.2")
    assert alerts() == [("reseau", "192.0.2.2"), ("ensemble", "192.0.2.2"), ("ensemble", "192.0.2.1")]
    # Un troisième se voit pendant que les deux premiers alternent.
    assert keys.noted(db, key, "192.0.2.4") and ("reseau", "192.0.2.4") in alerts()
    before = len(alerts())
    owner.execute("UPDATE machine_networks SET last_at = now() - interval '2 hours'")
    assert keys.noted(db, key, "192.0.2.3") and alerts()[before:] == [("reseau", "192.0.2.3")]
    token = desk.token()
    left = db.execute("SELECT expires_at, last_at FROM machine_tokens JOIN machine_keys ON id = key_id").fetchall()
    keys.pin(db, "atelier", ["192.0.2.1"])
    # D'ailleurs, une demande bien signée n'a rien, ne touche à aucun jeton, et laisse son alerte.
    assert desk.ask().status_code == 403 and alerts()[-1][0] == "refuse"
    assert db.execute("SELECT expires_at, last_at FROM machine_tokens JOIN machine_keys ON id = key_id").fetchall() == left
    assert use(app_client, token) == 403
    keys.pin(db, "atelier", [])
    assert use(app_client, desk.token()) == 200
