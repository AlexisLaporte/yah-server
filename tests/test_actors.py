"""Les acteurs : créer, déplacer, ranger, archiver et rouvrir un rôle d'une seule écriture, et ce que
l'ancien mod en lit dans la même transaction."""
import psycopg
import pytest

from conftest import actor, based_on, found, project, quoted, seat, sid, text
from test_sessions import publish, session

CENTRE = {"Yah-Surface": "centre"}


@pytest.fixture
def harness(machines):
    """harness : chief alpha, et sous lui yah cto (et sous elle yah client) puis chief beta."""
    vps = machines["serveur"]
    seat(vps, "harness", "yah cto", "chief beta")
    seat(vps, "harness", "yah client", boss="yah cto")
    return vps


def order(machine, group="harness") -> list[str]:
    rows = [one for one in found(machine, "/actors?status=active")["actors"] if one["group"] == group]
    assert rows == sorted(rows, key=lambda one: one["rank"])
    return [one["name"] for one in rows]


def test_a_role_is_created_with_its_group_and_its_manager(harness):
    read = harness.call("GET", "/actors/Yah%20CTO")
    assert read.headers["ETag"] == '"1"'
    one = read.json()
    assert (one["kind"], one["name"], one["group"], one["manager"], one["status"], one["card"]) == (
        "role", "yah cto", "harness", "chief alpha", "active", None)
    assert one["manages"] and not found(harness, "/actors/yah%20client")["manages"]
    # Sans manager, un rôle en est un ; un rôle transverse n'a pas de groupe.
    seat(harness, "_", "maman")
    maman = found(harness, "/actors/maman")
    assert (maman["group"], maman["manager"], maman["manages"]) == (None, None, True)
    assert harness.call("GET", "/actors/inconnu").status_code == 404
    assert [one["name"] for one in found(harness, "/actors")["actors"] if one["kind"] == "person"] == ["personne"]


def test_a_write_says_the_whole_state_and_rests_on_a_version(harness):
    whole = {"group": "harness", "manager": "chief alpha", "status": "active"}
    path = "/actors/yah%20cto"
    assert harness.call("PUT", path, role="x", session=sid(), json=whole).status_code == 428
    stale = harness.call("PUT", path, role="x", session=sid(), headers=based_on(None), json=whole)
    assert stale.status_code == 412
    for missing in whole:
        partial = {k: v for k, v in whole.items() if k != missing}
        assert harness.call("PUT", path, role="x", session=sid(), headers=based_on(1), json=partial).status_code == 422
    assert harness.call("PUT", path, session=sid(), headers=based_on(1), json=whole).status_code == 400  # sans rôle
    written = harness.call("PUT", path, role="x", session=sid(), headers=based_on(1), json=whole)
    assert written.json()["version"] == 2 and written.json()["manages"]
    assert harness.call("PUT", "/actors/personne", role="x", session=sid(), headers=based_on(1), json=whole).status_code == 409


def test_managers_are_active_roles_without_a_cycle(harness):
    for manager, said in (("inconnu", "inconnu ou archivé"), ("personne", "inconnu ou archivé"),
                          ("yah cto", "cycle"), ("Yah Client", "cycle")):
        refused = actor(harness, "yah cto", manager=manager)
        assert refused.status_code == 422 and said in refused.json()["detail"], manager
    assert actor(harness, "neuf", group="inconnu").status_code == 422
    assert actor(harness, "yah client", status="archived").status_code == 200
    assert actor(harness, "chief beta", manager="yah client").status_code == 422
    assert found(harness, "/actors/yah%20cto")["version"] == 1


def test_after_places_a_role_in_its_group(harness):
    assert order(harness) == ["chief alpha", "yah cto", "chief beta", "yah client"]
    others = {name: found(harness, f"/actors/{quoted(name)}")["version"] for name in ("chief alpha", "yah cto", "chief beta")}
    assert actor(harness, "yah client", after="chief alpha").status_code == 200
    assert order(harness) == ["chief alpha", "yah client", "yah cto", "chief beta"]
    assert actor(harness, "yah client", after=None).status_code == 200
    assert order(harness)[0] == "yah client"
    # Sans « after », la place ne change pas ; ranger un rôle n'écrit que sur sa version.
    assert actor(harness, "yah client", manager="chief alpha").json()["version"] == 4
    assert order(harness)[0] == "yah client"
    assert others == {name: found(harness, f"/actors/{quoted(name)}")["version"] for name in others}
    for after in ("inconnu", "yah client"):
        assert actor(harness, "yah client", after=after).status_code == 422


def test_ranks_are_renumbered_when_there_is_no_room_left(harness):
    """Toujours entre les deux mêmes voisins : l'écart se referme, yah renumérote seul."""
    for turn in range(14):
        moved = ("yah client", "chief beta")[turn % 2]
        assert actor(harness, moved, after="chief alpha").status_code == 200
        assert order(harness)[:2] == ["chief alpha", moved]
    assert sorted(order(harness)) == ["chief alpha", "chief beta", "yah client", "yah cto"]
    assert found(harness, "/actors/yah%20cto")["version"] == 1


def test_moving_a_role_takes_its_card_along(harness):
    seat(harness, "atelier", boss="atelier coo")
    assert text(harness, "/actors/yah%20client/card", "# yah client").status_code == 200
    mark = found(harness, "/texts")["seq"]
    assert actor(harness, "yah client", group="atelier", manager="atelier coo").status_code == 200
    card = found(harness, "/actors/yah%20client/card")
    # Les versions se suivent d'un groupe à l'autre : jamais un numéro déjà lu.
    assert (card["group"], card["body"], card["version"]) == ("atelier", "# yah client", 3)
    assert [(one["role"], one["version"]) for one in found(harness, f"/texts?since={mark}")["texts"]] == [("yah client", 3)]
    assert "yah client" not in order(harness) and order(harness, "atelier") == ["atelier coo", "yah client"]


def test_a_group_can_be_led_from_another_group(harness):
    assert project(harness, "atelier").status_code == 200
    assert actor(harness, "atelier coo", group="atelier", manager="chief alpha").status_code == 200
    # Il est manager de ce groupe : il en écrit l'en cours.
    assert text(harness, "/projects/atelier/current", "Cap").status_code == 200
    assert text(harness, "/projects/atelier/current", "Cap 2", 1, by="atelier coo").status_code == 403


def test_archiving_deletes_nothing_and_a_role_reopens(harness):
    text(harness, "/actors/yah%20client/card", "# yah client")
    refused = actor(harness, "yah cto", status="archived")
    assert refused.status_code == 409 and "yah client" in refused.json()["detail"]
    publish(harness, session("yah client"))
    busy = actor(harness, "yah client", status="archived")
    assert busy.status_code == 409 and "serveur" in busy.json()["detail"]
    publish(harness, session("yah client", closed=True))
    assert actor(harness, "yah client", status="archived", manager="chief alpha").status_code == 422
    assert actor(harness, "yah client", status="archived").status_code == 200
    # Sa fiche se relit, et ne s'écrit plus.
    assert found(harness, "/actors/yah%20client/card")["body"] == "# yah client"
    assert text(harness, "/actors/yah%20client/card", "x", 1).status_code == 409
    assert not found(harness, "/actors/yah%20cto")["manages"]
    assert [one["name"] for one in found(harness, "/actors?status=archived")["actors"]] == ["yah client"]
    assert "yah client" in [one["name"] for one in found(harness, "/actors")["actors"]]
    again = actor(harness, "yah client", status="active")
    assert again.status_code == 200 and order(harness)[-1] == "yah client"
    assert found(harness, "/actors/yah%20client/card")["body"] == "# yah client"
    assert [one["status"] for one in found(harness, "/actors/yah%20client/history")["versions"]] == [
        "active", "archived", "active"]


def test_the_centre_writes_actors_and_nothing_else(harness, machines):
    portable = machines["portable"]
    whole = {"group": "harness", "manager": "chief alpha", "status": "active", "after": None}
    moved = portable.call("PUT", "/actors/chief%20beta", headers={**CENTRE, **based_on(1)}, json=whole)
    assert moved.status_code == 200, moved.text
    signed = {"machine": "portable", "role": None, "session": None, "surface": "centre"}
    assert found(portable, "/actors/chief%20beta/history")["versions"][0]["author"] == signed
    assert portable.call("PUT", "/actors/chief%20beta", headers={"Yah-Surface": "autre", **based_on(2)},
                         json=whole).status_code == 400
    assert portable.call("PUT", "/actors/chief%20beta", role="x", session=sid(), headers={**CENTRE, **based_on(2)},
                         json=whole).status_code == 400
    for path, body in (("/actors/chief%20beta/card", {"body": "x"}), ("/projects/harness/brief", {"body": "x"}),
                       ("/projects/harness/current", {"body": "x"}), ("/projects/neuf", {"status": "active", "folder": None})):
        for who in ({}, {"role": "chief alpha", "session": sid()}):
            refused = portable.call("PUT", path, headers={**CENTRE, **based_on(None)}, json=body, **who)
            assert refused.status_code == 403, path


def test_reading_since_a_mark(harness):
    seen = found(harness, "/actors")["seq"]
    assert harness.call("GET", f"/actors?since={seen}").status_code == 304
    text(harness, "/actors/yah%20client/card", "# yah client")
    (one,) = found(harness, f"/actors?since={seen}")["actors"]
    assert (one["name"], one["version"], one["card"]) == ("yah client", 1, 1)
    seen = found(harness, "/actors")["seq"]
    # chief beta devient manager sans qu'on écrive sur lui : il est rendu aussi.
    actor(harness, "yah client", manager="chief beta")
    changed = {one["name"]: one["manages"] for one in found(harness, f"/actors?since={seen}")["actors"]}
    assert changed == {"yah client": False, "chief beta": True, "yah cto": False}


def test_a_refused_write_changes_nothing(harness, database):
    count = "SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM actor_history), (SELECT count(*) FROM project_history)"
    with psycopg.connect(database, autocommit=True) as conn:
        before = conn.execute(count).fetchone()
        assert actor(harness, "neuf", group="harness", manager="inconnu").status_code == 422
        assert project(harness, "harness", status="archived").status_code == 409
        assert conn.execute(count).fetchone() == before
