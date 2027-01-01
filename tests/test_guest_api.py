"""Ce que lit une personne invitée dans l'application (guest_api.py) : ce que montre la page /groupes/chez, et pas un mot de plus."""
import html

import pytest
from conftest import ORIGIN
from test_between import coo, linked, two  # noqa: F401
from test_host import as_machine, host, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401
from test_places import places, private  # noqa: F401
from test_sessions import sid
from yah.routes.shell import APP

pytestmark = pytest.mark.usefixtures("lit", "places")
HERE = {"Origin": ORIGIN}
# Des codes pour l'application, pas des mots montrés.
CODES = {"hidden", "status", "can", "due", "place", "color"}


def words(found, of=None):
    """Tout ce que ce JSON dit en toutes lettres."""
    if isinstance(found, dict):
        return [one for name, value in found.items() if name not in CODES for one in words(value, name)]
    return [one for value in found for one in words(value)] if isinstance(found, list) else [found] if isinstance(found, str) else []


@pytest.fixture
def there(linked, host, online, mare):  # noqa: F811
    """Le groupe mare de Camille, lu par Lou ; ou un geste d'elle."""
    camille = online.accounts["Camille"]

    def act(path="", who="lou", **given):
        linked(who)
        if path:
            return host.post(f"/api/chez/{path}", json={"account": camille, **given}, headers=HERE)
        return host.get("/api/chez/groupe", params={"account": camille, "group": "mare"} | given)
    return act


def test_it_says_nothing_the_page_does_not(there, lou, role, private, linked, host, online):  # noqa: F811
    role("mare secret", group="mare", manager="mare coo")
    private("mare%20secret")
    said(role("jardin coo", "send", to="mare web", kind="demande", subject="Venue d'ailleurs", message="le détail"))
    said(role("mare secret", "send", to="mare web", kind="demande", subject="Affaire cachée", message="notes"))
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Du groupe", message="clé sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789"))
    given = number(said(role("mare web", "task", action="create", subject="À deux avec elle")))
    said(role("mare web", "task", action="update", id=given, turn="Lou", result="à toi", options=["Oui, vas-y"]))
    typed = as_machine(online, "camille", **{"Yah-Role": "mare coo", "Yah-Session": sid(), "Yah-Channel": "invite"})
    host.cookies.clear()
    assert host.post("/m/camille/threads", json={"kind": "demande", "to": {"actor": "mare coo"}, "subject": "Tapée à l'invite", "text": "confidence"}, headers=typed).status_code == 201
    linked("camille")
    assert host.post("/api/tasks", json={"subject": "Demandée de sa page", "text": "ses mots", "role": "mare web"}, headers=HERE).status_code == 201
    answer, page = there(), html.unescape(lou().text)
    assert answer.status_code == 200 and "no-store" in answer.headers["cache-control"]
    found = answer.json()
    missing = [one for one in words(found) if one not in page and one != "toi"]
    assert missing == []
    for hidden in ("Venue d", "le détail", "Affaire", "notes", "mare secret", "jardin", "Tapée", "confidence", "Demandée", "ses mots", "abcdefghijkl"):
        assert hidden not in answer.text, hidden
    by = {one["title"]: one for one in found["tasks"]}
    assert {one["hidden"] for one in found["tasks"]} == {None, "personne", "prive", "ailleurs", "avant"}
    assert by["Une demande de Camille"]["can"] == [] and by["Du groupe"]["can"] == [] and by["Ancienne tâche"]["text"] is None
    pair = by["À deux avec elle"]
    assert (pair["isMine"], pair["partner"], pair["options"], pair["can"]) == (True, "mare web", ["Oui, vas-y"], ["ecrire", "faite", "abandonnee"])
    assert (found["owner"], found["place"], found["canWrite"]) == ("Camille", "intervenant", True)


def test_she_answers_closes_and_asks(there, role):  # noqa: F811
    given = number(said(role("mare web", "task", action="create", subject="À deux avec elle")))
    said(role("mare web", "task", action="update", id=given, turn="Lou", result="à toi"))

    def one(answer, number_=given):
        assert answer.status_code == 200, answer.text
        return next(each for each in answer.json()["tasks"] if each["id"] == number_)
    assert there("geste", group="mare", id=given, gesture="ecrire", text="  ").status_code == 422
    back = one(there("geste", group="mare", id=given, gesture="ecrire", text="fait\u200b de mon côté"))
    assert not back["isMine"] and back["messages"][-1]["text"] == "fait de mon côté"
    assert there("geste", group="mare", id=given, gesture="faite").status_code == 422
    assert there("geste", group="mare", id=given, gesture="faite", version=back["version"] - 1).status_code == 409
    assert one(there("geste", group="mare", id=given, gesture="faite", version=back["version"]))["status"] == "faite"
    asked = there("demander", group="mare", title="Refaire l'accueil", to="mare web").json()["tasks"]
    mine = next(each for each in asked if each["title"] == "Refaire l'accueil")
    assert (mine["carrier"], mine["isAsked"], mine["can"]) == ("Camille", True, ["ecrire", "abandonnee"])
    assert there("demander", group="mare", title="Autre", to="jardin coo").status_code == 404
    assert there("demander", group="mare", title="", to=None).status_code == 422


def test_nothing_elsewhere_and_nothing_once_out(there, go, role, linked, host, online, monkeypatch):  # noqa: F811
    camille, lou_ = online.accounts["Camille"], online.accounts["Lou"]
    for given in ({"group": "jardin"}, {"group": "inconnu"}, {"account": 999}, {"account": lou_}):
        assert there(**given).status_code == 404, given
    other = number(said(role("jardin coo", "task", action="create", subject="Tailler la haie")))
    assert there("geste", group="mare", id=other, gesture="ecrire", text="coucou").status_code == 404
    assert there("geste", id=other, gesture="ecrire", text="coucou").status_code == 404
    linked("lou")
    assert host.get("/api/chez/tache", params={"account": camille, "id": other}).status_code == 404
    assert host.post("/api/chez/geste", json={"account": camille, "group": "mare", "id": other, "gesture": "ecrire", "text": "x"}, headers={"Origin": "https://ailleurs.test"}).status_code == 403
    # Camille elle-même n'est pas invitée chez elle.
    assert there(who="camille").status_code == 404
    go("camille", "membres", account=lou_, group="mare", gesture="ajouter", place="observateur")
    seen = there().json()
    assert seen["canWrite"] is False and all(one["can"] == [] for one in seen["tasks"])
    assert there("demander", group="mare", title="Non").status_code == 403
    go("camille", "membres", account=lou_, group="mare", gesture="retirer")
    assert there().status_code == 404
    monkeypatch.delenv("YAH_HUMANS")
    assert there().status_code == 404


def test_a_task_opened_alone_names_no_agent(there, role, linked, host, online):  # noqa: F811
    camille, lou_ = online.accounts["Camille"], online.accounts["Lou"]
    alone = number(said(role("jardin coo", "task", action="create", subject="Tailler les pruniers", description="avant l'hiver")))
    linked("camille")
    shown = host.get(f"/api/tasks/{alone}").json()["upTo"]
    assert host.post("/api/membres/ouvrir", json={"account": lou_, "id": alone, "upTo": shown}, headers=HERE).status_code == 200
    linked("lou")
    answer = host.get("/api/chez/tache", params={"account": camille, "id": alone})
    found = answer.json()["task"]
    assert (found["title"], found["text"], found["carrier"], found["can"]) == ("Tailler les pruniers", "avant l'hiver", "un agent", ["ecrire"]) and "jardin" not in answer.text
    page = html.unescape(host.get("/groupes/tache", params={"c": camille, "n": alone}).text)
    assert [one for one in words(answer.json()) if one not in page and one != "toi"] == []
    after = there("geste", id=alone, gesture="ecrire", text="Je passe demain")
    assert after.status_code == 200 and after.json()["task"]["messages"][-1] == {"id": after.json()["task"]["messages"][-1]["id"], "author": "toi", "text": "Je passe demain"}
    assert there("geste", id=alone, gesture="faite", version=found["version"]).status_code in (403, 409)


def test_her_account(linked, host, online, monkeypatch):  # noqa: F811
    linked("lou")
    found = host.get("/api/compte").json()
    assert (found["name"], found["hasSpace"], found["mail"]) == ("Lou", True, None) and found["assistantAddress"] == f"{ORIGIN}/mcp"
    assert [(one["client"], one["name"], one["since"]) for one in found["assistants"]] == [("assist-1", "Claude", None), ("assist-2", "Autre", None)]

    def let(is_open, client="assist-1", **headers):
        return host.post("/api/compte/assistant", json={"client": client, "isOpen": is_open}, headers={**HERE, **headers})
    assert let(True).json()["assistants"][0]["since"] and host.get("/api/compte").json()["assistants"][1]["since"] is None
    assert let(True, Origin="https://ailleurs.test").status_code == 403 and let(True, "inconnu").status_code == 404
    # Ouvrir demande une connexion récente ; fermer, non.
    with online.owner(online.commons) as conn:
        conn.execute("UPDATE sittings SET authenticated_at = now() - interval '1 hour'")
    refused = let(True, "assist-2")
    assert refused.status_code == 403 and refused.headers["yah-reason"] == "connexion-recente"
    assert let(False).json()["assistants"][0]["since"] is None
    assert host.post("/api/compte/courriel", json={"isOn": False}, headers=HERE).status_code == 404
    assert host.post("/api/compte/sortir-partout", headers=HERE).json() == {"areDevicesSilent": True}
    assert host.get("/api/compte").status_code == 401


def test_lit_the_application_takes_these_pages(linked, host, online, mare, monkeypatch):  # noqa: F811
    """Éteint, les pages du serveur ; allumé, la page de l'application, aux mêmes adresses et à la même personne seule."""
    linked("lou")
    addresses = (f"/groupes/chez?c={online.accounts['Camille']}&g=mare", "/compte")
    assert all("data-screens" not in host.get(one).text for one in addresses)
    monkeypatch.setenv("YAH_SCREENS", "1")
    monkeypatch.setenv("YAH_SCREENS_SUITE", "1")
    assert all('data-screens="new suite"' in host.get(one).text for one in addresses)
    host.cookies.clear()
    assert all(host.get(one, follow_redirects=False).status_code == 303 for one in addresses)


def test_without_a_space_she_still_gets_the_application(there, host, online, monkeypatch):  # noqa: F811
    """Sans espace à elle, les fichiers de l'application viennent du service ; et à elle connectée seule."""
    name = next((APP / "assets").iterdir()).name
    there()
    host.app.app.spaces.pop("lou")
    assert host.get(f"/app/assets/{name}", follow_redirects=False).status_code == 303
    monkeypatch.setenv("YAH_SCREENS", "1")
    monkeypatch.setenv("YAH_SCREENS_SUITE", "1")
    assert host.get(f"/app/assets/{name}").headers["cache-control"].endswith("immutable")
    assert 'data-screens="new suite"' in host.get("/compte").text and host.get("/api/compte").json()["hasSpace"] is False
    assert host.get("/app/assets/../index.html", follow_redirects=False).status_code != 200
    host.cookies.clear()
    assert host.get(f"/app/assets/{name}", follow_redirects=False).status_code == 303
