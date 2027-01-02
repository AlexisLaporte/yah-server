"""Fermer la session d'un rôle : demandé par le chef de son équipe, prise une fois, par la bonne machine, et jamais une session qui a quelque chose à faire."""
import pytest

from conftest import actor
from test_sessions import now, session
from test_spread import CHIEF, garden  # noqa: F401 (fixture)
from test_threads import start
from test_tools import crew as base, refused, said  # noqa: F401 (base : une fixture)

ONE, MOD = "figuier", "0.119.0"


def tell(machine, *sessions, mod=MOD):
    answer = machine.call("PUT", f"/machines/{machine.name}/sessions", json={"sessions": list(sessions), "mod": mod})
    assert answer.status_code == 200, answer.text


def waiting(machine):
    return machine.call("GET", f"/machines/{machine.name}/closings").json()["closings"]


def take(machine, number):
    return machine.call("POST", f"/machines/{machine.name}/closings/{number}/take")


def refuse(machine, number, code="working"):
    return machine.call("POST", f"/machines/{machine.name}/closings/{number}/refuse", json={"code": code})


@pytest.fixture
def opened(garden, base):  # noqa: F811
    """« figuier » est ouvert, au repos, sur « serveur » ; son chef parle du portable."""
    vps, one = base["serveur"], session(ONE)
    tell(vps, one)
    return garden, vps, one


def test_its_chief_closes_it_once(opened):
    laptop, vps, one = opened
    assert "demandée à « serveur »" in said(laptop, "role", CHIEF, close=ONE)
    assert "déjà demandée" in refused(laptop, "role", CHIEF, close=ONE)
    assert "Fermeture demandée" in said(laptop, "role", CHIEF, etat=ONE)
    assert waiting(laptop) == []
    [asked] = waiting(vps)
    assert (asked["role"], asked["sid"]) == (ONE, one["sid"])
    assert take(laptop, asked["id"]).status_code == 410 and refuse(vps, asked["id"]).status_code == 410
    assert take(vps, asked["id"]).json() == {"id": asked["id"], "role": ONE, "sid": one["sid"]}
    assert take(vps, asked["id"]).status_code == 410 and waiting(vps) == []
    assert "Fermeture en cours" in said(laptop, "role", CHIEF, etat=ONE)
    tell(vps, {**one, "closedAt": now()})
    assert "Session fermée" in said(laptop, "role", CHIEF, etat=ONE) and "pas de session ouverte" in refused(laptop, "role", CHIEF, close=ONE)


def test_a_refusal_is_read_and_may_be_asked_again(opened):
    laptop, vps, _ = opened
    said(laptop, "role", CHIEF, close=ONE)
    number = waiting(vps)[0]["id"]
    take(vps, number)
    assert refuse(vps, number, "parce que").status_code == 422
    assert refuse(vps, number, "typing").status_code == 204 and refuse(vps, number).status_code == 410
    assert "la personne y écrit" in said(laptop, "role", CHIEF, etat=ONE)
    said(laptop, "role", CHIEF, close=ONE)
    assert waiting(vps)[0]["id"] > number


def test_nobody_else_closes_it(opened):
    laptop, _, _ = opened
    assert "son chef seul" in refused(laptop, "role", "olivier", close=ONE)
    assert "son chef seul" in refused(laptop, "role", ONE, close=ONE)
    # Un rôle sans lien non plus.
    assert actor(laptop, "verger", group="harness").status_code == 200
    assert "son chef seul" in refused(laptop, "role", "verger", close=ONE)


@pytest.mark.parametrize("state, why", [
    ({"state": "working"}, "travaille"), ({"state": "waiting", "waiting": "question"}, "attend une réponse"), ({"awaits": {"kind": "work", "since": 1}}, "travaille"),
    ({"startup": "screen"}, "attend une réponse"), ({"typedAt": "now"}, "a écrit dans")])
def test_a_session_in_use_stays_open(opened, state, why):
    laptop, vps, one = opened
    tell(vps, {**one, **state, **({"typedAt": now()} if "typedAt" in state else {})})
    assert why in refused(laptop, "role", CHIEF, close=ONE) and waiting(vps) == []


def test_a_role_with_work_stays_open_even_after_the_question(opened):
    laptop, vps, _ = opened
    said(laptop, "role", CHIEF, close=ONE)
    number = waiting(vps)[0]["id"]
    start(laptop, ONE, CHIEF)
    assert take(vps, number).status_code == 410
    assert "1 demande en « maintenant »" in refused(laptop, "role", CHIEF, close=ONE)


def test_an_old_extension_is_not_asked(opened):
    laptop, vps, one = opened
    tell(vps, one, mod="0.118.2")
    assert "trop ancienne" in refused(laptop, "role", CHIEF, close=ONE)
