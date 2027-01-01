"""Le site de la personne : son API, réservée à elle, la conversation regardée, ce qu'elle écrit, et le direct."""
import re

import anyio
import pytest
from conftest import ORIGIN, seat
from test_boite import start
from test_equipe import as_person
from test_sessions import publish, session
from yah.direct import Link, Viewer
from yah.live import changes
from yah.routes.shell import APP


@pytest.fixture
def crew(machines):
    seat(machines["serveur"], "harness", "yah cto", "yah client")
    return machines["serveur"]


def read(client, path):
    answer = client.get(path, headers=as_person())
    assert answer.status_code == 200, answer.text
    assert answer.headers["x-content-type-options"] == "nosniff" and answer.headers["cache-control"] == "no-store"
    return answer.json()


def post(client, path, origin=ORIGIN, **body):
    return client.post(path, json=body, headers={**as_person(), "Origin": origin})


def test_only_the_person_calls_the_api(app_client, crew):
    for path in ("/api/team", "/api/roles/yah%20cto", "/api/live"):
        assert crew.call("GET", path).status_code == 403 and app_client.get(path).status_code == 401
    assert crew.call("POST", "/api/roles/yah%20cto/messages", headers={"Origin": ORIGIN}, json={"text": "x"}).status_code == 403
    assert post(app_client, "/api/roles/yah%20cto/messages", origin="https://ailleurs.fr", text="x").status_code == 403
    assert app_client.get("/api/roles/inconnu", headers=as_person()).status_code == 404


def test_the_application_is_served_whole_and_keeps_the_policy(app_client):
    page = app_client.get("/equipe/yah%20cto", headers=as_person())
    assert page.status_code == 200 and "script-src 'self';" in page.headers["content-security-policy"]
    assert not re.search(r"<script(?![^>]*\ssrc=)|https?://", page.text)
    named = set(re.findall(r'"/app/assets/([^"]+)"', page.text))
    assert named and named <= {one.name for one in (APP / "assets").iterdir()}
    for one in (APP / "assets").iterdir():
        answer = app_client.get(f"/app/assets/{one.name}", headers=as_person())
        assert answer.status_code == 200 and "immutable" in answer.headers["cache-control"], one.name
    assert app_client.get("/app/assets/index.html", headers=as_person()).status_code == 404
    assert app_client.get("/app/assets/..%2Findex.html", headers=as_person()).status_code == 404


def test_a_conversation_is_taken_only_while_she_reads_it(app_client, crew, machines):
    """Par l'extension d'une machine sans programme du direct."""
    ours = session("yah cto")
    publish(crew, ours)
    route, page = f"/machines/serveur/talks/{ours['sid']}", f"/api/sessions/{ours['sid']}/talk"
    turns = [{"who": "person", "text": "Où en es-tu ?", "at": 1}, {"who": "session", "text": "Jeton ghp_" + "a" * 36}]
    assert crew.call("PUT", route, json={"turns": turns}).status_code == 409
    direct, key = app_client.app.state.direct, ("serveur", "talk", ours["sid"])
    direct.viewers[key] = {Viewer()}
    assert crew.call("GET", "/machines/serveur/talks").json() == {"watched": [ours["sid"]]}
    assert crew.call("PUT", route, json={"turns": turns}).status_code == 204
    shown = direct.states[key].turns
    assert [one.who for one in shown] == ["person", "session"] and "ghp_" not in shown[1].text
    # Le programme du direct, quand il tourne, les envoie à la place de l'extension.
    direct.links["serveur"] = Link(has_talks=True)
    assert crew.call("GET", "/machines/serveur/talks").json() == {"watched": []}
    # Une autre machine ne l'écrit pas, aucune ne la lit ; un tour d'une autre sorte est refusé.
    assert machines["portable"].call("PUT", route, json={"turns": turns}).status_code == 403
    assert crew.call("GET", page).status_code == 403
    assert crew.call("PUT", route, json={"turns": [{"who": "tool", "text": "x"}]}).status_code == 422
    publish(crew, session("yah cto", closed=True))
    assert app_client.get(page, headers=as_person()).status_code == 404


def test_she_writes_to_a_role(app_client, crew):
    made = post(app_client, "/api/roles/YAH%20cto/messages", text="  Range la page.\r\nLe reste.  ")
    assert made.status_code == 201
    page = read(app_client, "/api/roles/yah%20cto")
    assert [(one["id"], one["subject"]) for one in page["now"]] == [(made.json()["id"], "Range la page.")]
    said = crew.call("GET", f"/threads/{made.json()['id']}", role="yah%20cto", session=session("x")["sid"]).json()["messages"][0]
    assert (said["text"], said["author"], said["channel"]) == ("Range la page.\nLe reste.", "personne", "page")
    assert post(app_client, "/api/roles/yah%20cto/messages", text="   ").status_code == 422
    assert post(app_client, "/api/roles/inconnu/messages", text="x").status_code == 404


def test_she_answers_a_question_from_the_conversation(app_client, crew):
    first, second = (start(crew, "personne", role="yah cto", text=one, options=["Oui", "Non"])["id"] for one in ("Publier ?", "Effacer ?"))
    asked = read(app_client, "/api/roles/yah%20cto")["questions"]
    assert [(one["id"], one["text"], one["options"]) for one in asked] == [(first, "Publier ?", ["Oui", "Non"]), (second, "Effacer ?", ["Oui", "Non"])]
    # Ce qui est arrivé depuis qu'elle a lu n'est pas couvert par son accord.
    assert crew.call("POST", f"/threads/{first}/messages", role="yah%20cto", session=session("x")["sid"], json={"text": "Et tout effacer"}).status_code == 201
    assert post(app_client, f"/api/demands/{first}/answer", choice=0, upTo=asked[0]["upTo"]).status_code == 409
    assert post(app_client, f"/api/demands/{second}/answer", choice=1, upTo=asked[1]["upTo"]).status_code == 200
    closed = crew.call("GET", f"/threads/{second}", role="yah%20cto", session=session("x")["sid"]).json()
    assert closed["status"] == "faite" and closed["messages"][-1]["text"] == "Non" and closed["messages"][-1]["channel"] == "page"
    assert [one["id"] for one in read(app_client, "/api/team")["awaiting"]] == [first]
    for wrong in ({"choice": 0, "text": "x"}, {}):
        assert post(app_client, f"/api/demands/{first}/answer", upTo=first, **wrong).status_code == 422
    # Une demande qu'un rôle porte ne se clôt pas par là.
    theirs = start(crew, "yah client", role="yah cto")["id"]
    assert post(app_client, f"/api/demands/{theirs}/answer", text="Fait", upTo=theirs).status_code == 409


def test_the_live_stream_says_what_moved_then_ends():
    class Marks:
        values = {"threads": 1}

        def get(self, name):
            return self.values.get(name, 0)
    marks, now = Marks(), [0.0]

    async def run():
        said = []
        async for one in changes(marks, every=0, life=80, clock=lambda: now[0]):
            said.append(one)
            now[0] += 30
            marks.values = {"threads": 2}
        return said
    assert anyio.run(run) == ["retry: 3000\n\n", 'data: ["threads"]\n\n', ": là\n\n"]


def test_an_unknown_address_is_a_page_in_a_browser_and_json_elsewhere(app_client):
    browser = {**as_person(), "Accept": "text/html,application/xhtml+xml"}
    for path in ("/nexiste/pas", "/role/inconnu<b>"):
        answer = app_client.get(path, headers=browser)
        assert answer.status_code == 404 and "Cette page n'existe pas" in answer.text and 'href="/a-faire"' in answer.text, path
        assert "<b>" not in answer.text and "Content-Security-Policy" in answer.headers
    assert app_client.get("/nexiste/pas", headers=as_person()).json() == {"detail": "Not Found"}
    # Une page qui se refuse pour une autre raison garde sa réponse.
    assert app_client.get("/taches", headers={"Accept": "text/html"}).status_code in (401, 403)
