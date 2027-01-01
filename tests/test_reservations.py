"""Un groupe réservé à une machine : ici « infra-coffre », réservé à « serveur » ; « portable »
joue la machine d'où une session se ferait passer pour « infra coffre »."""
import time

import pytest

from conftest import actor, found, project, seat, sid, text
from test_tools import refused as turned_down, said
from yah import cli

ROOT, OTHER, CTO = sid(), sid(), sid()


def now() -> int:
    return int(time.time() * 1000)


def session(role, closed=False):
    return {"sid": sid(), "role": role, "name": role, "group": "infra-coffre", "state": "idle",
            "at": now(), "typedAt": None, "closedAt": now() if closed else None}


@pytest.fixture
def reserved(machines, database, monkeypatch, capsys):
    vps = machines["serveur"]
    seat(vps, "infra-coffre", "gardien", boss="infra coffre")
    assert text(vps, "/actors/infra%20coffre/card", "# infra coffre\nRôle : root.\n").status_code == 200
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    cli.main(["group", "reserve", "infra-coffre", "serveur"])
    assert "réservé" in capsys.readouterr().out
    return machines


def test_texts_of_a_reserved_group_are_written_only_from_its_machine(reserved):
    portable, vps = reserved["portable"], reserved["serveur"]
    for refused in (text(portable, "/projects/infra-coffre/brief", "x"), text(portable, "/projects/infra-coffre/current", "x"),
                    text(portable, "/actors/infra%20coffre/card", "réécrite", 1),
                    project(portable, "infra-coffre", folder="/data/infra")):
        assert refused.status_code == 403 and "serveur" in refused.json()["detail"], refused.text
    batch = portable.call("POST", "/batch", role="chief alpha", session=CTO, json={"writes": [
        {"group": "infra-coffre", "kind": "current", "body": "x", "version": 0}]})
    assert batch.status_code == 403
    assert text(vps, "/projects/infra-coffre/current", "Priorités", by="infra coffre").status_code == 200
    assert portable.call("GET", "/reservations").json() == {"reservations": [{"group": "infra-coffre", "machine": "serveur"}]}


def test_the_team_of_a_reserved_group_changes_only_from_its_machine(reserved):
    portable, vps = reserved["portable"], reserved["serveur"]
    seat(portable, "harness", "chief beta", boss="chief alpha")
    for change in ({"new_name": "prise"}, {"lead": "chief beta"}):
        assert "réservé" in turned_down(portable, "role", "chief alpha", equipe="infra-coffre", **change), change
    assert "réservé" in turned_down(portable, "role", "chief alpha", move="chief beta", helps="infra-coffre")
    assert "Équipe « coffre »" in said(vps, "role", "infra coffre", equipe="infra-coffre", new_name="coffre")


def test_no_role_enters_leaves_or_changes_in_a_reserved_group_from_another_machine(reserved):
    portable, vps = reserved["portable"], reserved["serveur"]
    seat(portable, "harness")
    for change in ({"status": "archived"}, {"group": "harness"}, {"group": None, "manager": None}, {"after": None},
                   {"manager": "chief alpha"}):
        assert actor(portable, "gardien", **change).status_code == 403, change
    assert actor(portable, "intrus", group="infra-coffre").status_code == 403
    assert actor(portable, "chief alpha", group="infra-coffre").status_code == 403
    # Le centre des sessions n'y fait pas exception.
    centre = {"Yah-Surface": "centre", "If-Match": '"1"'}
    whole = {"group": "infra-coffre", "manager": "infra coffre", "status": "active", "after": None}
    assert portable.call("PUT", "/actors/gardien", headers=centre, json=whole).status_code == 403
    assert vps.call("PUT", "/actors/gardien", headers=centre, json=whole).status_code == 200
    assert found(portable, "/actors/gardien")["group"] == "infra-coffre"


def test_nothing_is_done_in_the_name_of_a_reserved_role_from_another_machine(reserved):
    portable, vps = reserved["portable"], reserved["serveur"]
    thread = {"kind": "demande", "to": {"actor": "infra coffre"}, "subject": "x"}
    refused = portable.call("POST", "/threads", role="Infra%20COFFRE", session=OTHER, json=thread)
    assert refused.status_code == 403 and "réservé" in refused.json()["detail"]
    assert vps.call("POST", "/threads", role="infra%20coffre", session=ROOT, json=thread).status_code == 201


def test_release_lifts_the_reservation(reserved, capsys):
    portable = reserved["portable"]
    cli.main(["group", "list"])
    assert "infra-coffre\tserveur" in capsys.readouterr().out
    cli.main(["group", "release", "infra-coffre"])
    assert portable.call("GET", "/reservations").json() == {"reservations": []}
    assert text(portable, "/projects/infra-coffre/current", "libre", by="infra coffre").status_code == 200


def test_reserve_checks_its_arguments(database, machines, monkeypatch):
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    for args in (["group", "reserve", "_", "serveur"], ["group", "reserve", "infra-coffre", "inconnue"],
                 ["group", "release", "jamais-reserve"]):
        with pytest.raises(SystemExit):
            cli.main(args)


def test_a_role_is_reserved_before_it_has_a_card(reserved):
    portable, vps = reserved["portable"], reserved["serveur"]
    thread = {"kind": "demande", "to": {"actor": "gardien"}, "subject": "x"}
    refused = portable.call("POST", "/threads", role="gardien", session=OTHER, json=thread)
    assert refused.status_code == 403 and "infra-coffre" in refused.json()["detail"]
    assert text(portable, "/actors/gardien/card", "# gardien\n").status_code == 403
    assert text(vps, "/actors/gardien/card", "# gardien\n").status_code == 200
    assert actor(vps, "gardien", status="archived").status_code == 200
    assert portable.call("POST", "/threads", role="gardien", session=OTHER, json=thread).status_code == 403
