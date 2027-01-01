"""Le lien coupé entre deux personnes (leaving.py) : chacune sort de chez l'autre, et ce qu'elle y portait est rendu."""
import contextvars
import re
import urllib.parse

import pytest
from conftest import ORIGIN
from test_between import coo, linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401
from test_places import places, private  # noqa: F401
from yah import leaving
from yah.commons import links
from yah.forms import Inside

pytestmark = pytest.mark.usefixtures("lit", "places")
OPEN = """SELECT (SELECT count(*) FROM humans WHERE left_at IS NULL) AS worker, (SELECT count(*) FROM observers WHERE left_at IS NULL) AS observer,
                 (SELECT count(*) FROM task_guests WHERE left_at IS NULL) AS alone, (SELECT count(*) FROM thread_messages) AS said"""


@pytest.fixture
def space(online):  # noqa: F811
    with online.owner(urllib.parse.urlsplit(online.spaces[0]["database"]).path[1:]) as conn:
        yield conn


@pytest.fixture
def held(lou, role, go, host, linked, online):  # noqa: F811
    """Lou intervient dans mare, observe jardin, et a une tâche du verger ouverte seule. Deux tâches sont chez elle, l'une à elle seule, l'autre à deux avec un agent."""
    account = online.accounts["Lou"]
    role("jardin semis", group="jardin")
    role("verger coo", group="verger")
    assert go("camille", "membres", account=account, group="jardin", gesture="ajouter", place="observateur").status_code == 303
    mine = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Choisir le traiteur", message="Deux devis")))
    alone = number(said(role("verger coo", "task", action="create", subject="Tailler les pruniers")))
    linked("camille")
    shown = host.get(f"/api/tasks/{alone}").json()["upTo"]
    assert host.post("/groupes/taches", data={"account": account, "id": alone, "gesture": "ouvrir", "upTo": shown}, headers={"Origin": ORIGIN}).status_code == 303
    said(role("verger coo", "task", action="update", id=alone, turn="Lou", result="Avant ou après le gel ?"))
    return mine, alone


def sweep(host):  # noqa: F811
    """L'horloge a son propre fil : l'espace où elle entre ne reste pas posé ici."""
    contextvars.copy_context().run(leaving.sweep, host.app.app.gate.state.pool, Inside(host.app.app.spaces))


def cut(linked, who):  # noqa: F811
    return linked(who, "couper", link=re.search(r'name="link" value="(\d+)"', linked(who).text).group(1))


def opened(space) -> tuple:
    return tuple(space.execute(OPEN).fetchone().values())[:3]


def one(space, number):
    return space.execute("SELECT status, assignee_key, partner_key FROM threads WHERE id = %s", (number,)).fetchone()


@pytest.mark.parametrize("who, signed", [("lou", "Lou"), ("camille", "la personne")])
def test_a_cut_link_gives_back_all_she_held(held, space, linked, lou, role, who, signed):  # noqa: F811
    mine, alone = held
    assert opened(space) == (1, 1, 1)
    assert cut(linked, who).headers["location"].endswith("ok=coupe")
    assert opened(space) == (0, 0, 0) and lou().status_code == 404
    assert one(space, mine)["status"] == "abandonnee"
    assert one(space, alone) == {"status": "ouverte", "assignee_key": "verger coo", "partner_key": None}
    told = said(role("mare coo", "send", action="read", id=mine, full=True))
    assert "Lou n'est plus dans le groupe « mare »." in told and signed in told
    assert "« Lou » ne lit plus cette tâche." in said(role("verger coo", "send", action="read", id=alone))


def test_a_departure_cut_short_is_finished_by_the_clock(held, space, linked, host, online, monkeypatch):  # noqa: F811
    before = tuple(space.execute(OPEN).fetchone().values())
    sweep(host)
    assert tuple(space.execute(OPEN).fetchone().values()) == before
    monkeypatch.setattr(leaving, "clear", lambda *_: None)
    assert cut(linked, "lou").status_code == 303
    assert opened(space) == (1, 1, 1)
    sweep(host)
    assert opened(space) == (0, 0, 0)
    after = tuple(space.execute(OPEN).fetchone().values())
    sweep(host)
    assert tuple(space.execute(OPEN).fetchone().values()) == after


def test_a_closed_account_leaves_too_and_a_lost_link_proves_nothing(held, space, host, online):  # noqa: F811
    space.execute("UPDATE observers SET link = 999")
    sweep(host)
    assert opened(space) == (1, 1, 1)
    with online.owner(online.commons) as conn:
        assert links.ended(conn, online.accounts["Lou"], [999]) == {}
        conn.execute("UPDATE accounts SET closed_at = now() WHERE name = 'Lou'")
    sweep(host)
    assert opened(space) == (0, 0, 0)


def test_twice_in_the_same_group_she_leaves_once(held, space, linked, lou):  # noqa: F811
    space.execute("INSERT INTO observers (actor_key, group_name, account, link, since) SELECT actor_key, group_name, account, link, since FROM humans")
    assert opened(space) == (1, 2, 1)
    cut(linked, "lou")
    assert opened(space) == (0, 0, 0)


def test_a_space_that_fails_does_not_keep_the_link(held, space, linked, monkeypatch):  # noqa: F811
    def broken(*_):
        raise RuntimeError("occupé")
    monkeypatch.setattr(leaving, "depart", broken)
    assert cut(linked, "lou").headers["location"].endswith("ok=coupe")
    assert opened(space) == (1, 1, 1)
