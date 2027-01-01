"""Les membres de l'organisation d'une personne (members_page.py) : elle seule les lit."""
import pytest
from conftest import ORIGIN
from test_between import coo, linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401
from test_places import places, private  # noqa: F401

pytestmark = pytest.mark.usefixtures("lit", "places")


@pytest.fixture
def read(linked, host):  # noqa: F811
    def act(who="camille"):
        linked(who)
        return host.get("/api/membres")
    return act


def test_who_is_there_and_at_which_place(read, lou, go, role, private, host, online):  # noqa: F811
    account = online.accounts["Lou"]
    role("jardin semis", group="jardin")
    role("mare secret", group="mare", manager="mare coo")
    private("mare%20secret")
    assert go("camille", "membres", account=account, group="jardin", gesture="ajouter", place="observateur").status_code == 303
    alone = number(said(role("jardin semis", "task", action="create", subject="Tailler les pruniers")))
    host.cookies.clear()
    found = read()
    shown = host.get(f"/api/tasks/{alone}").json()["upTo"]
    assert found.status_code == 200 and "no-store" in found.headers["cache-control"]
    body = found.json()
    (member,) = body["members"]
    assert (member["account"], member["name"], member["tasks"]) == (account, "Lou", [])
    assert [(one["group"], one["place"]) for one in member["groups"]] == [("jardin", "observateur"), ("mare", "intervenant")] and len(member["groups"][0]["since"]) == 10
    # Combien de rôles privés, jamais lesquels.
    assert body["roles"]["private"] == 1 and body["roles"]["active"] > 1 and "secret" not in found.text
    assert set(body["groups"]) >= {"jardin", "mare"} and body["places"] == ["intervenant", "observateur"] and body["invited"] == []
    go("camille", "membres", account=account, group="jardin", gesture="retirer")
    read()
    assert host.post("/groupes/taches", data={"account": account, "id": alone, "gesture": "ouvrir", "upTo": shown}, headers={"Origin": ORIGIN}).status_code == 303
    (member,) = read().json()["members"]
    assert [one["group"] for one in member["groups"]] == ["mare"] and [(one["id"], one["title"]) for one in member["tasks"]] == [(alone, "Tailler les pruniers")]


def test_a_member_reads_only_her_own(read, lou):  # noqa: F811
    """Lou, qui a son espace, y lit ses membres à elle : rien de celui de Camille."""
    seen = read("lou").json()
    assert [one["name"] for one in seen["members"]] == ["Camille"] and seen["members"][0]["groups"] == [] and "mare" not in str(seen)


def test_nothing_without_the_setting_nor_a_sitting(read, lou, host, monkeypatch):  # noqa: F811
    host.cookies.clear()
    assert host.get("/api/membres").status_code == 401
    monkeypatch.delenv("YAH_PLACES")
    assert read().status_code == 404


def test_several_at_once_all_or_none(read, go, role, online):  # noqa: F811
    """Le même geste pour toutes les personnes présentes ; une inconnue, et rien ne change."""
    role("jardin semis", group="jardin")
    lou, nobody = online.accounts["Lou"], 999

    def bring(accounts):
        return go("camille", "membres", account=accounts, group="jardin", gesture="ajouter", place="observateur").status_code
    assert bring([lou, nobody]) == 404 and read().json()["members"][0]["groups"] == [] and bring([lou, lou]) == 303
    assert [one["place"] for one in read().json()["members"][0]["groups"]] == ["observateur"]


def test_a_departure_empties_it(read, lou, linked):  # noqa: F811
    link = read().json()["members"][0]["link"]
    assert linked("camille", "couper", link=link).status_code == 303
    assert read().json()["members"] == []


@pytest.fixture
def change(linked, host):  # noqa: F811
    """Un geste de l'application, de Camille sauf mention."""
    def act(path, status=200, who="camille", **body):
        linked(who)
        answer = host.post(f"/api/membres/{path}", json=body, headers={"Origin": ORIGIN})
        assert answer.status_code == status, answer.text
        return answer
    return act


def test_places_change_from_the_application(change, lou, role, online):  # noqa: F811
    """Mêmes règles que les formulaires ; chaque geste rend la liste, et un refus dit quoi en faire."""
    role("jardin semis", group="jardin")
    account = online.accounts["Lou"]

    def groups(answer):
        return [(one["group"], one["place"]) for one in answer.json()["members"][0]["groups"]]
    wish = {"accounts": [account], "group": "jardin", "place": "observateur"}
    assert groups(change("place", **wish)) == [("jardin", "observateur"), ("mare", "intervenant")]
    again = change("place", 409, **wish)
    assert again.headers["yah-reason"] == "deja" and "Lou" in again.json()["detail"]
    assert groups(change("place", **wish | {"place": "intervenant"})) == [("jardin", "intervenant"), ("mare", "intervenant")]
    change("place", 422, **wish | {"place": "chef"})
    # Toutes, ou aucune.
    change("place", 404, **wish | {"accounts": [account, 999], "place": "observateur"})
    assert groups(change("retirer", account=account, group="mare")) == [("jardin", "intervenant")]
    change("retirer", 404, account=account, group="mare")
    assert lou().status_code == 404


def test_a_task_opens_alone_from_the_application(change, lou, role, host, online):  # noqa: F811
    role("jardin semis", group="jardin")
    alone, account = number(said(role("jardin semis", "task", action="create", subject="Tailler les pruniers"))), online.accounts["Lou"]
    host.cookies.clear()
    change("fermer", 404, account=account, id=alone)
    shown = host.get(f"/api/tasks/{alone}").json()["upTo"]
    change("ouvrir", 409, account=account, id=alone, upTo=shown - 1)
    (task,) = change("ouvrir", account=account, id=alone, upTo=shown).json()["members"][0]["tasks"]
    assert (task["id"], task["title"]) == (alone, "Tailler les pruniers")
    assert change("fermer", account=account, id=alone).json()["members"][0]["tasks"] == []


def test_opening_asks_who_she_is_and_closing_does_not(change, lou, role, private, host, online):  # noqa: F811
    role("mare secret", group="mare", manager="mare coo")
    account = online.accounts["Lou"]
    private("mare%20secret")
    with online.owner(online.commons) as conn:
        conn.execute("UPDATE sittings SET authenticated_at = now() - interval '1 hour'")
    for path, body in (("place", {"accounts": [account], "group": "mare", "place": "observateur"}), ("ouvrir", {"account": account, "id": 1, "upTo": 1})):
        answer = host.post(f"/api/membres/{path}", json=body, headers={"Origin": ORIGIN})
        assert (answer.status_code, answer.headers.get("yah-reason")) == (403, "connexion-recente"), path
    # Montrer de nouveau un rôle privé aussi ; le cacher, non.
    show = host.post("/api/agents/mare secret/private", json={"isPrivate": False}, headers={"Origin": ORIGIN})
    assert (show.status_code, show.headers.get("yah-reason")) == (403, "connexion-recente")
    assert host.post("/api/agents/mare secret/private", json={"isPrivate": True}, headers={"Origin": ORIGIN}).status_code == 200
    assert host.post("/api/membres/retirer", json={"account": account, "group": "mare"}, headers={"Origin": ORIGIN}).status_code == 200


def test_the_guest_and_another_page_change_nothing(change, lou, host, online):  # noqa: F811
    """Lou n'agit que chez elle : un groupe de Camille n'y existe pas ; et rien ne part d'un autre site."""
    change("place", 404, who="lou", accounts=[online.accounts["Camille"]], group="mare", place="intervenant")
    change("retirer", 404, who="lou", account=online.accounts["Camille"], group="mare")
    assert host.post("/api/membres/retirer", json={"account": online.accounts["Lou"], "group": "mare"}, headers={"Origin": "https://ailleurs.fr"}).status_code == 403
    assert "mare" in lou().text


def test_a_new_task_for_both(change, lou, linked, host):  # noqa: F811
    linked("camille")
    made = host.post("/api/tasks", json={"subject": "Choisir le traiteur", "human": "Lou", "role": "mare web", "group": "mare"}, headers={"Origin": ORIGIN})
    assert made.status_code == 201 and (made.json()["assignee"], made.json()["partner"]) == ("mare web", "Lou")
    assert [one["name"] for one in host.get("/api/groups/mare").json()["people"]] == ["Lou"]
    assert "Choisir le traiteur" in lou().text
