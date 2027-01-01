"""Un programme donne du travail à son rôle : une demande non lue, donc un réveil, et une seule à la fois."""
import os
import sys
from pathlib import Path

import psycopg
import pytest

from conftest import actor, quoted, sid
from yah.rules import SID

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import reveiller  # noqa: E402

BODY = {"kind": "demande", "to": {"actor": "atelier cto"}, "subject": "x", "text": "y", "about": "x", "isProgramme": True}


@pytest.fixture
def yah(machines, monkeypatch):
    server, session = machines["serveur"], sid()
    for role in ("chief alpha", "atelier cto"):
        assert actor(server, role).is_success

    def call(method, path, body=None, **headers):
        answer = server.call(method, path, role=quoted("atelier cto"), session=session, headers=headers, json=body)
        return answer.status_code, answer.headers, answer.json()
    monkeypatch.setattr(reveiller.yahapi, "call", call)
    monkeypatch.setenv("YAH_ROLE", "atelier cto")
    monkeypatch.setenv("YAH_PROGRAMMES", "1")
    return server


def test_off_no_programme_wakes_anyone(yah, monkeypatch, database):
    monkeypatch.delenv("YAH_PROGRAMMES")
    with pytest.raises(RuntimeError, match="programme_off"):
        reveiller.wake("machine", "La machine de tests ne répond plus", "Rouge.")
    with psycopg.connect(database) as owner:
        assert owner.execute("SELECT count(*) FROM threads").fetchone()[0] == 0


def test_a_programme_wakes_its_role_once_until_it_is_closed(yah, database):
    first = reveiller.wake("machine", "La machine de tests ne répond plus", "Rouge depuis 9 h 04.")
    one, = yah.call("GET", "/threads?since=0&limit=50").json()["threads"]
    assert (one["id"], one["assignee"], one["queue"], one["priority"]) == (first, "atelier cto", "now", "P2")
    # Non lue par son porteur : c'est ce qui rouvre sa session.
    assert [(r["actor"], r["unread"]) for r in one["readers"]] == [("atelier cto", 1)]
    assert reveiller.wake("machine", "La machine de tests ne répond plus", "Encore.") == first
    assert reveiller.wake("disque", "Le disque est plein", "91 %.") != first
    closed = yah.call("POST", f"/threads/{first}/close", role=quoted("atelier cto"), session=sid(), headers={"If-Match": f'"{one["version"]}"'},
                      json={"status": "faite", "result": "relancée"})
    assert closed.status_code == 200, closed.text
    # La cause dure : le programme ne la rouvre pas aussitôt.
    with pytest.raises(reveiller.TooSoon, match="6 heures"):
        reveiller.wake("machine", "La machine de tests ne répond plus", "Rouge depuis 11 h.")
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE threads SET closed_at = now() - interval '7 hours' WHERE id = %s", (first,))
    assert reveiller.wake("machine", "La machine de tests ne répond plus", "Rouge depuis 17 h.", "P1") != first


def test_a_role_is_woken_six_times_a_day_at_most(yah):
    for n in range(6):
        reveiller.wake(f"sujet-{n}", "x", "y")
    with pytest.raises(reveiller.TooSoon, match="plafond"):
        reveiller.wake("sujet-6", "x", "y")
    # Celle déjà ouverte se retrouve toujours.
    assert reveiller.wake("sujet-0", "x", "y")


def test_a_programme_only_writes_to_its_own_role(yah):
    answer = yah.call("POST", "/threads", role=quoted("chief alpha"), session=sid(), json=BODY)
    assert answer.status_code == 422 and "son propre rôle" in answer.text
    # Sans sujet, rien ne limiterait ses demandes.
    bare = {name: said for name, said in BODY.items() if name != "about"}
    assert yah.call("POST", "/threads", role=quoted("atelier cto"), session=sid(), json=bare).status_code == 422


def test_a_plain_task_to_oneself_is_already_read(yah):
    assert yah.call("POST", "/threads", role=quoted("atelier cto"), session=sid(), json={**BODY, "isProgramme": False}).status_code == 201
    one, = yah.call("GET", "/threads?since=0&limit=50").json()["threads"]
    assert [r["unread"] for r in one["readers"]] == [0]


def test_it_takes_the_connection_of_its_machine(tmp_path, monkeypatch):
    for name in ("YAH_URL", "YAH_TOKEN", "YAH_ROLE", "YAH_SESSION", "CF_ACCESS_CLIENT_ID", "CF_ACCESS_CLIENT_SECRET"):
        monkeypatch.setenv(name, "avant")
    kept = tmp_path / "client.json"
    kept.write_text('{"url": "https://yah.exemple", "token": "t", "accessId": "i", "accessSecret": "s", "machine": "serveur"}')
    found = []
    for role in ("atelier cto", "atelier cto", "chief alpha"):
        reveiller.yahapi.from_machine(role, str(kept))
        found.append(os.environ["YAH_SESSION"])
    # Un identifiant par rôle, toujours le même, de la forme que yah attend.
    assert found[0] == found[1] != found[2] and SID.fullmatch(found[0])
    assert (os.environ["YAH_URL"], os.environ["YAH_ROLE"]) == ("https://yah.exemple", "chief alpha")
