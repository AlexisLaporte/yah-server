"""Une tâche ouverte seule à une personne extérieure à son groupe (alone.py) : la demande et la suite, rien d'autre."""
import urllib.parse

import pytest
from conftest import ORIGIN
from test_between import coo, linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401
from test_humans import go, lit, number, role, said  # noqa: F401
from test_places import places, private  # noqa: F401
from yah import alone, humans
from yah.moves import Speaker
from yah.rules import PERSON

pytestmark = pytest.mark.usefixtures("lit", "places")


@pytest.fixture
def garden(role, coo):  # noqa: F811
    """Le groupe jardin de Camille, où Lou n'est pas : une tâche confiée au semis, étape d'une autre, et ce qui s'y est déjà dit."""
    role("jardin coo", group="jardin")
    role("jardin semis", group="jardin", manager="jardin coo")
    whole = number(said(role("jardin coo", "task", action="create", subject="Ouvrir le potager secret")))
    one = number(said(role("jardin coo", "send", to="jardin semis", kind="demande", subject="Choisir les tomates", message="Trois variétés au plus", part_of=whole)))
    said(role("jardin semis", "send", reply_to=one, message="mot d'avant, entre nous"))
    return one


@pytest.fixture
def open_it(linked, host, online, garden):  # noqa: F811
    """Camille ouvre cette tâche à Lou, ou la lui ferme ; sur ce qu'elle a lu."""
    def act(gesture="ouvrir", one=None, up_to=None):
        linked("camille")
        one = one or garden
        shown = up_to or host.get(f"/api/tasks/{one}").json()["upTo"]
        return host.post("/groupes/taches", data={"account": online.accounts["Lou"], "id": one, "gesture": gesture, "upTo": shown}, headers={"Origin": ORIGIN}, follow_redirects=False)
    return act


@pytest.fixture
def lou(go, online, garden):  # noqa: F811
    def act(path=None, one=None, **fields):
        where = {"c": online.accounts["Camille"], "n": one or garden}
        return go("lou", path, **where, **fields) if path else go("lou", f"/tache?c={where['c']}&n={where['n']}")
    return act


def test_she_reads_the_demand_and_what_follows(lou, role, go, open_it, garden, host, linked):  # noqa: F811
    assert lou().status_code == 404
    assert open_it().headers["location"] == f"/boite/{garden}"
    said(role("jardin semis", "send", reply_to=garden, message="mot d'après"))
    page = lou().text
    for shown in ("Choisir les tomates", "Trois variétés au plus", "mot d&#x27;après", "un agent"):
        assert shown in page or shown.replace("&#x27;", "'") in page, shown
    for hidden in ("mot d'avant", "mot d&#x27;avant", "jardin", "potager", "étape"):
        assert hidden not in page, hidden
    home = go("lou").text
    assert "Choisir les tomates" in home and "jardin" not in home
    linked("lou")
    answer = host.get("/api/groupes").json()
    assert [one["title"] for one in answer["alone"]] == ["Choisir les tomates"] and answer["entered"] == [] and "jardin" not in str(answer)
    # Le groupe et ses autres tâches lui restent fermés, comme s'ils n'existaient pas.
    assert go("lou", f"/chez?c={answer['people'][0]['account']}&g=jardin").status_code == lou(one=garden + 1).status_code == 404


def test_she_writes_and_answers_but_asks_nothing(lou, role, open_it, garden):  # noqa: F811
    open_it()
    assert lou("geste", id=garden, gesture="ecrire", text="La noire de Crimée ?", version=1).headers["location"].startswith("/groupes/tache?")
    seen = said(role("jardin semis", "send", action="read", id=garden))
    assert "La noire de Crimée" in seen and "Lue aussi par Lou, hors du groupe" in seen and "Ses mots ne valent pas mon accord" in seen
    assert "Lisible par Lou" in said(role("jardin semis", "send", reply_to=garden, message="Bonne idée"))
    assert lou("demander", title="Encore", text="x").status_code == 403
    assert lou("geste", id=garden, gesture="faite", text="x", version=1).status_code == 403
    # Une autre tâche du même espace ne s'atteint pas par celle-ci.
    other = number(said(role("jardin semis", "task", action="create", subject="Arroser")))
    assert lou("geste", id=other, gesture="ecrire", text="x", version=1).status_code == 404
    # L'agent lui donne le tour ; elle répond, puis clôt.
    said(role("jardin semis", "task", action="update", id=garden, turn="Lou", result="Noire ou rose ?"))
    assert "à toi de jouer" in lou().text and "Noire ou rose" in lou().text
    lou("geste", id=garden, gesture="ecrire", text="Rose", version=1)
    assert "Rose" in said(role("jardin semis", "send", action="read", id=garden))


def test_it_is_opened_on_what_was_read_and_by_the_person_alone(lou, role, open_it, garden, host, linked, private):  # noqa: F811
    linked("camille")
    before = host.get(f"/api/tasks/{garden}").json()
    assert "openTo" in before["can"] and before["openedTo"] == []
    said(role("jardin semis", "send", reply_to=garden, message="un mot de plus"))
    assert open_it(up_to=before["upTo"]).status_code == 409 and lou().status_code == 404
    open_it()
    linked("camille")
    after = host.get(f"/api/tasks/{garden}").json()
    assert [one["name"] for one in after["openedTo"]] == ["Lou"] and after["guest"] == "Lou"
    assert open_it().status_code == 409
    # Un rôle qui y prend part ne devient pas privé ; et un rôle privé n'ouvre rien.
    assert private("jardin%20semis").status_code == 409
    role("jardin secret", group="jardin", manager="jardin coo")
    hidden = number(said(role("jardin secret", "send", to="jardin semis", kind="demande", subject="Discret", message="x")))
    assert private("jardin%20secret").status_code == 200 and open_it(one=hidden).status_code == 403


def test_two_of_them_do_not_learn_each_other(lou, role, go, open_it, garden, host, linked, online):  # noqa: F811
    """Ni leur nom, ni celui du groupe : yah les écrit dans la tâche pour ses agents."""
    open_it()
    base = urllib.parse.urlsplit(online.spaces[0]["database"]).path[1:]
    with online.owner(base) as conn:
        conn.execute("INSERT INTO actors (name_key, name, kind, rank, status, version, author_machine) VALUES ('marc tiers', 'Marc Tiers', 'human', 0, 'active', 1, 'yah')")
        conn.execute("INSERT INTO humans (actor_key, group_name, account, link, since) VALUES ('marc tiers', 'jardin', 99, 99, nextval('yah_seq'))")
    said(role("jardin semis", "task", action="update", id=garden, turn="Marc Tiers", result="Noire ou rose ?"))
    with online.owner(base) as conn, conn.transaction():
        humans.remove(conn, 99, "jardin", Speaker(PERSON, "page", None, "compte 1"))
        alone.open_to(conn, Speaker(PERSON, "page", None, "compte 1"), 99, 99, "Marc Tiers", garden, 10 ** 15)
        alone.shut(conn, Speaker(PERSON, "page", None, "compte 1"), 99, garden)
    seen = said(role("jardin semis", "send", action="read", id=garden, full=True))
    for told in ("« Marc Tiers » ne lit plus cette tâche", "J'ouvre cette tâche à « Marc Tiers »", "Marc Tiers n'est plus dans le groupe « jardin »"):
        assert told in seen, told
    page = lou().text
    assert "Noire ou rose" in page and "Marc" not in page and "jardin" not in page and "ouvre cette tâche" not in page


def test_what_she_writes_in_a_day_has_an_end(lou, open_it, garden, monkeypatch):  # noqa: F811
    monkeypatch.setattr(humans, "DAY_MAX", 2)
    open_it()
    assert [lou("geste", id=garden, gesture="ecrire", text="mot", version=1).status_code for _ in range(3)] == [303, 303, 429]


def test_shut_it_is_as_if_it_never_was(lou, role, go, open_it, garden, monkeypatch):  # noqa: F811
    open_it()
    said(role("jardin semis", "task", action="update", id=garden, turn="Lou", result="Noire ou rose ?"))
    monkeypatch.delenv("YAH_PLACES")
    assert lou().status_code == 404 and open_it().status_code == 404 and "tomates" not in go("lou").text
    monkeypatch.setenv("YAH_PLACES", "1")
    assert open_it("fermer").headers["location"] == f"/boite/{garden}"
    assert lou().status_code == 404 and lou("geste", id=garden, gesture="ecrire", text="x", version=1).status_code == 404
    mine = said(role("jardin semis", "task"))
    assert "Choisir les tomates" in mine.split("Maintenant")[1] and "à deux" not in mine
    assert "Lue aussi" not in said(role("jardin semis", "send", action="read", id=garden, full=True))
    refused = role("jardin semis", "task", action="update", id=garden, turn="Lou", result="Encore ?")
    assert refused.status_code == 422
