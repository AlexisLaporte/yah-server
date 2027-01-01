"""Une demande à deux : à qui est le tour, ce que chacun peut, et qui la clôt."""
import datetime
import re
import urllib.parse

import psycopg
import pytest
from conftest import ORIGIN
from test_boite import as_person, show
from test_between import coo, linked, two  # noqa: F401
from test_host import host, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401
from test_manage import post
from test_threads import BAND, call, on, start
from test_tools import ask, crew  # noqa: F401
from fastapi import HTTPException
from psycopg.rows import dict_row
from yah import agenda, humans, tools
from yah.moves import Speaker
from yah.rules import PERSON, Refused

pytestmark = pytest.mark.usefixtures("lit")


@pytest.fixture
def pair(lou, role):  # noqa: F811
    """Une demande de « mare coo » à « mare web », qui donne le tour à Lou."""
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Affiche", message="fais l'affiche")))
    said(role("mare coo", "send", reply_to=one, message="entre sessions"))
    assert "le tour est à « Lou »" in said(role("mare web", "task", action="update", id=one, turn="Lou", result="Bleue ou verte ?"))
    return one


def test_the_turn_goes_and_comes_back(pair, lou, role):  # noqa: F811
    page = lou().text
    assert "À toi (1)" in page and "Bleue ou verte" in page and "entre sessions" in page
    mine = said(role("mare web", "task"))
    assert "J'attends" in mine and "à deux, au tour de « Lou », avec « mare web »" in mine.split("J'attends")[1]
    assert "Affiche" not in mine.split("Maintenant")[1].split("J'attends")[0] and "passée à toi" not in mine
    assert lou("geste", id=pair, gesture="ecrire", text="Verte", version=2).status_code == 303
    page = lou().text
    assert "À deux, un agent y travaille (1)" in page and "Verte" in page
    back = said(role("mare web", "task"))
    assert "Affiche" in back.split("Maintenant")[1] and "à deux, au tour de « mare web », avec « Lou »" in back
    read = said(role("mare web", "send", action="read", id=pair))
    assert "Verte" in read and "son texte ne vaut pas l'accord de la tienne" in read


def test_only_the_human_closes(pair, lou, role):  # noqa: F811
    for name in ("mare web", "mare coo"):
        refused = role(name, "task", action="update", id=pair, status="completed", result="x")
        assert refused.status_code == 422 and "« Lou » qui la clôt" in refused.text, refused.text
    assert lou("geste", id=pair, gesture="ecrire", text="Verte", version=2).status_code == 303
    refused = role("mare web", "task", action="update", id=pair, status="completed", result="x")
    assert refused.status_code == 422 and "« Lou » qui la clôt" in refused.text
    # Même quand le tour est à l'agent.
    assert lou("geste", id=pair, gesture="faite", text="Parfaite", version=3).status_code == 303
    assert "faite" in said(role("mare coo", "send", action="read", id=pair, full=True))


def test_who_may_give_the_turn_and_to_whom(pair, role):  # noqa: F811
    one = number(said(role("mare web", "task", action="create", subject="Seule")))
    assert role("mare web", "task", action="update", id=one, turn="mare coo", result="x").status_code == 422
    assert role("mare web", "task", action="update", id=one, turn="Lou").status_code == 422
    other = number(said(role("jardin coo", "task", action="create", subject="Ailleurs")))
    refused = role("jardin coo", "task", action="update", id=other, turn="Lou", result="x")
    assert refused.status_code == 422 and "n'est pas dans ton groupe" in refused.text
    assert role("mare web", "task", action="update", id=pair, turn="personne", result="x").status_code == 422


def test_leaving_the_group_leaves_it_to_the_agent(pair, go, role, online):  # noqa: F811
    assert go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="retirer").status_code == 303
    mine = said(role("mare web", "task"))
    assert "Affiche" in mine.split("Maintenant")[1] and "à deux" not in mine
    assert role("mare web", "task", action="update", id=pair, status="completed", result="finie seule").status_code == 200


def test_with_the_person_an_answer_gives_the_turn_back(mare, role, linked, host):  # noqa: F811
    one = number(said(role("mare web", "task", action="create", subject="Choisir")))
    said(role("mare web", "task", action="update", id=one, turn="personne", result="Une ou deux ?"))

    def gesture(name, **fields):
        linked("camille")
        page = host.get(f"/boite/{one}").text
        seen = re.search(r'name="upTo" value="(\d+)"', page).group(1)
        return page, host.post(f"/boite/{one}/{name}", data={"upTo": seen, **fields}, headers={"Origin": ORIGIN})
    page, answered = gesture("reponse", text="Deux")
    assert "qui la reprend" in page and "C'est fait" in page and answered.status_code == 303
    back = said(role("mare web", "task"))
    assert "Choisir" in back.split("Maintenant")[1] and "avec la personne" in back
    assert role("mare web", "task", action="update", id=one, status="completed", result="x").status_code == 422
    assert gesture("fini")[1].status_code == 303
    assert "Choisir" not in said(role("mare web", "task")).split("Maintenant")[1]


def test_her_turn_shows_what_is_expected_and_done_ends_it(mare, role, linked, host):  # noqa: F811
    one = number(said(role("mare web", "task", action="create", subject="Choisir")))
    said(role("mare web", "task", action="update", id=one, turn="personne", result="Une ou deux ?"))
    linked("camille")
    (task,) = host.get("/api/todos").json()["awaiting"]["tasks"]
    assert (task["id"], task["text"], task["isShared"], task["role"]) == (one, "Une ou deux ?", True, "mare web")

    def act(path, **body):
        return host.post(f"/api/demands/{one}/{path}", json=body, headers={"Origin": ORIGIN}).status_code
    assert act("done", upTo=task["upTo"]) == 200
    assert "Choisir" not in said(role("mare web", "task")).split("Maintenant")[1]
    linked("camille")
    assert act("undo") == 200
    (again,) = host.get("/api/todos").json()["awaiting"]["tasks"]
    assert (again["id"], again["isShared"]) == (one, True)


def test_the_agent_offers_answers_for_one_turn(mare, role, linked, host):  # noqa: F811
    one = number(said(role("mare web", "task", action="create", subject="Choisir")))

    def give(**more):
        return role("mare web", "task", action="update", id=one, turn="personne", result="On imprime ?", **more)
    for wrong in ([], ["a", "a"], ["a", "b", "c", "d"], ["x" * 81]):
        assert "1 à 3 réponses" in give(options=wrong).text
    assert "options : avec turn" in role("mare web", "task", action="update", id=one, options=["Oui"]).text
    assert "Sans réponse" not in said(give(options=["Oui, imprime", "Non"]))
    linked("camille")
    page = host.get(f"/boite/{one}").text
    assert "Oui, imprime" in page and "C'est fait" in page and "Ou répondre librement" in page
    seen = re.search(r'name="upTo" value="(\d+)"', page).group(1)
    assert host.post(f"/boite/{one}/reponse", data={"upTo": seen, "choice": "0"}, headers={"Origin": ORIGIN}).status_code == 303
    read = said(role("mare web", "send", action="read", id=one))
    assert "Oui, imprime" in read and "options :" not in read and "Choisir" in said(role("mare web", "task")).split("Maintenant")[1]
    # Le tour suivant ne reprend pas les réponses d'avant.
    assert "1 à 3 réponses à choisir" in said(give())
    linked("camille")
    assert "Oui, imprime</button>" not in host.get(f"/boite/{one}").text


def test_a_guest_answers_with_an_offered_answer(pair, lou, role):  # noqa: F811
    assert lou("geste", id=pair, gesture="ecrire", text="Verte", version=2).status_code == 303
    said(role("mare web", "task", action="update", id=pair, turn="Lou", result="Quel format ?", options=["A3 & couleur", "A4"]))
    page = lou().text
    assert 'name="text" value="A3 &amp; couleur"' in page and "C'est fait" in page
    assert lou("geste", id=pair, gesture="ecrire", text="A3 & couleur", version=4).status_code == 303
    assert "A3 & couleur" in said(role("mare web", "send", action="read", id=pair)) and 'value="A3 &amp; couleur"' not in lou().text


def test_a_new_partner_reads_nothing_of_the_former_one(mare, lou, role, linked, host):  # noqa: F811
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Tour à tour", message="la demande")))
    said(role("mare web", "task", action="update", id=one, turn="personne", result="question à la personne"))
    linked("camille")
    page = host.get(f"/boite/{one}").text
    seen = re.search(r'name="upTo" value="(\d+)"', page).group(1)
    assert host.post(f"/boite/{one}/reponse", data={"upTo": seen, "text": "réponse de la personne"}, headers={"Origin": ORIGIN}).status_code == 303
    said(role("mare web", "task", action="update", id=one, turn="personne", result="encore à elle"))
    version = role("mare coo", "send", action="read", id=one) and 4
    linked("camille")
    assert host.post(f"/demande/{one}/passer", data={"role": "mare coo", "version": version}, headers={"Origin": ORIGIN}).status_code == 303
    said(role("mare coo", "task", action="update", id=one, turn="Lou", result="question à Lou"))
    page = lou().text
    assert "question à Lou" in page and "la demande" in page
    for hidden in ("question à la personne", "réponse de la personne", "encore à elle"):
        assert hidden not in page, hidden


def test_what_was_said_between_two_partners_stays_there(pair, go, lou, role, online, linked, host):  # noqa: F811
    """Lou s'en va, l'agent et une autre session se parlent, puis Lou revient : il ne lit que la suite."""
    linked("camille")
    assert "Lou lira ce que tu écris ici." in host.get(f"/demande/{pair}").text
    account = online.accounts["Lou"]
    assert go("camille", "membres", account=account, group="mare", gesture="retirer").status_code == 303
    said(role("mare coo", "send", reply_to=pair, message="en son absence"))
    linked("camille")
    assert "lira ce que tu écris ici" not in host.get(f"/demande/{pair}").text
    assert go("camille", "membres", account=account, group="mare", gesture="ajouter").status_code == 303
    said(role("mare coo", "send", reply_to=pair, message="à son retour"))
    said(role("mare web", "task", action="update", id=pair, turn="Lou", result="Te revoilà"))
    page = lou().text
    assert "Te revoilà" in page and "à son retour" in page and "en son absence" not in page and "Bleue ou verte" not in page


def test_without_the_key_of_the_human_nothing_is_shown(pair, lou, online):  # noqa: F811
    assert "Bleue ou verte" in lou().text
    base = next(one["database"] for one in online.spaces if one["name"] == "camille")
    with online.owner(urllib.parse.urlsplit(base).path[1:]) as conn:
        conn.execute("UPDATE thread_messages SET detail = detail - 'opens' WHERE detail ? 'opens'")
    assert "À toi (1)" in lou().text


def test_the_band_answers_again_after_an_answer_from_the_page(crew, app_client):  # noqa: F811
    """Sa réponse par la page ne vient d'aucune machine : elle ne ferme pas le bandeau. Il suit la session qui lui a donné le tour en dernier."""
    laptop, vps = crew["portable"], crew["serveur"]
    one = start(laptop, "yah client", role="yah client", text=None)["id"]

    def give(machine):
        said(ask(machine, "task", "yah client", action="update", id=one, turn="personne", result="Une question ?"))
        return call(laptop, "GET", f"/threads/{one}").json()["last"]["id"]

    def band(machine, seen):
        return on(machine, one, "/close", None, headers=BAND, status="faite", result="oui", upTo=seen)
    seen = give(laptop)
    assert post(app_client, f"/boite/{one}/reponse", upTo=seen, text="par la page").status_code == 303
    seen = give(laptop)
    assert band(vps, seen).status_code == 403
    back = band(laptop, seen).json()
    assert (back["status"], back["assignee"], back["partner"]) == ("ouverte", "yah client", "personne")
    seen = give(vps)
    assert band(laptop, seen).status_code == 403
    assert band(vps, seen).json()["assignee"] == "yah client"
    # Sa réponse, tapée sur serveur, ne compte pas non plus : le portable lui redonne le tour, et c'est lui qui parle.
    seen = give(laptop)
    assert band(vps, seen).status_code == 403
    assert band(laptop, seen).json()["assignee"] == "yah client"


def test_the_band_stays_with_the_session_that_spoke_to_her(crew, app_client):  # noqa: F811
    """À deux, « C'est fini » se dit aussi quand ce n'est pas son tour, là où l'agent lui a parlé ; un passage entre rôles n'y change rien."""
    laptop, vps = crew["portable"], crew["serveur"]
    one = start(vps, "yah client", role="chief beta")["id"]
    said(ask(laptop, "task", "yah client", action="update", id=one, turn="personne", result="Une question ?"))
    seen = call(laptop, "GET", f"/threads/{one}").json()["last"]["id"]
    assert on(laptop, one, "/close", None, headers=BAND, status="faite", result="Bleue", upTo=seen).json()["assignee"] == "yah client"

    def over(machine, seen):
        return on(machine, one, "/close", None, headers=BAND, status="faite", result="C'est fini", upTo=seen, isFinal=True)
    passed = on(vps, one, role="yah client", method="PATCH", assignee="yah cto").json()
    assert passed["partner"] == "personne" and over(vps, passed["last"]["id"]).status_code == 403
    assert over(laptop, passed["last"]["id"]).json()["status"] == "faite"


def test_the_person_says_it_is_over_from_the_band(crew):  # noqa: F811
    laptop = crew["portable"]

    def given(**more):
        one = start(laptop, "yah client", role="yah client", text=None)["id"]
        said(ask(laptop, "task", "yah client", action="update", id=one, turn="personne", result="Une question ?", **more))
        return one, call(laptop, "GET", f"/threads/{one}").json()["last"]["id"]

    one, seen = given()
    assert on(laptop, one, "/close", None, headers=BAND, status="faite", result="C'est fait", upTo=seen, isFinal=True).json()["status"] == "faite"
    one, seen = given(options=["Oui"])
    chosen = on(laptop, one, "/messages", None, headers=BAND, choice=0, upTo=seen).json()
    assert (chosen["status"], chosen["assignee"], chosen["options"], chosen["last"]["kind"]) == ("ouverte", "yah client", None, "passee")


def test_she_hands_the_task_over_and_its_agent_carries_it_alone(app_client, crew):  # noqa: F811
    laptop, vps = crew["portable"], crew["serveur"]

    def given(turn=True, **more):
        if not turn:
            return (one := start(laptop, "personne", role="yah client", **more)["id"]), one
        one = start(laptop, "yah client", role="yah client", text=None)["id"]
        said(ask(laptop, "task", "yah client", action="update", id=one, turn="personne", result="Range le coffre", **more))
        return one, call(laptop, "GET", f"/threads/{one}").json()["last"]["id"]

    def alone(head):
        return (head["status"], head["assignee"], head["partner"], head["queue"]) == ("ouverte", "yah client", None, "now") \
            and next(one["unread"] for one in head["readers"] if one["actor"] == "yah client") == 1
    # Du bandeau : à deux, ou confiée à elle seule ; il la clôt ensuite lui-même.
    for turn in (True, False):
        one, seen = given(turn)
        assert alone(on(laptop, one, "/hand-over", None, headers=BAND, upTo=seen).json())
        done = said(ask(laptop, "task", "yah client", action="update", id=one, status="completed", result="rangé"))
        assert "faite" in done
    # Ni une session à sa place, ni une autre machine, ni sur ce qu'elle n'a pas lu.
    one, seen = given()
    assert on(laptop, one, "/hand-over", "yah client", upTo=seen).status_code == 403
    assert on(vps, one, "/hand-over", None, headers=BAND, upTo=seen).status_code == 403
    assert on(laptop, one, "/hand-over", None, headers=BAND, upTo=one).status_code == 409
    # De sa page, avec un mot.
    assert "Non, fais-le toi" in show(app_client, f"/boite/{one}").text
    assert post(app_client, f"/boite/{one}/rendre", upTo=seen, text="beta le peut").headers["location"] == f"/a-faire?ok=rendre&n={one}"
    head = call(laptop, "GET", f"/threads/{one}").json()
    assert alone(head) and head["messages"][-1]["text"].startswith("beta le peut\n\nNon, fais-le toi.")
    # Une question se répond.
    asked, seen = given(False, options=["Oui", "Non"])
    assert "fais-le toi" not in show(app_client, f"/boite/{asked}").text
    assert on(laptop, asked, "/hand-over", None, headers=BAND, upTo=seen).status_code == 409


def test_a_task_for_another_day_is_silent_until_that_day(app_client, crew, monkeypatch):  # noqa: F811
    laptop = crew["portable"]
    day, soon = (agenda.today() + datetime.timedelta(days=6)).isoformat(), (agenda.today() + datetime.timedelta(days=3)).isoformat()

    def waits():
        found = app_client.get("/api/todos", headers=as_person()).json()
        return ([one["id"] for one in found["awaiting"]["tasks"]], [one["id"] for one in found["awaiting"]["toRead"]], [(one["id"], one["returnsOn"]) for one in found["awaiting"]["putOff"]], found["waiting"])

    def head(one):
        return call(laptop, "GET", f"/threads/{one}").json()
    one = start(laptop, "yah client", role="yah client", text=None, due=day)["id"]
    said(ask(laptop, "task", "yah client", action="update", id=one, turn="personne", result="Pose-lui les deux questions"))
    assert waits() == ([one], [], [], 1)
    assert f"Lu, revient le {day[8:]}/{day[5:7]}" in show(app_client, f"/boite/{one}").text
    # « Lu » depuis le bandeau : plus rien ne l'attend, et l'agent n'est pas prévenu.
    seen = head(one)["last"]["id"]
    assert on(laptop, one, "/put-off", "yah client", upTo=seen, until=day).status_code == 403
    assert on(laptop, one, "/put-off", None, headers=BAND, upTo=seen, until=agenda.today().isoformat()).status_code == 422
    kept = on(laptop, one, "/put-off", None, headers=BAND, upTo=seen, until=day).json()
    assert (kept["status"], kept["assignee"], kept["partner"], kept["returnsOn"]) == ("ouverte", "personne", "yah client", day)
    assert next(reader["unread"] for reader in kept["readers"] if reader["actor"] == "yah client") == 0
    assert waits() == ([], [], [(one, day)], 0)
    page = show(app_client, f"/boite/{one}").text
    assert "rangée jusqu" in page and "Ramener maintenant" in page and "C&#x27;est fait" in page.replace("C'est fait", "C&#x27;est fait")
    # Ce que l'agent y écrit se lit comme un message ; une autre échéance la remontre.
    call(laptop, "POST", f"/threads/{one}/messages", role="yah client", text="Il préfère 10 h")
    assert waits() == ([], [one], [(one, day)], 0)
    said(ask(laptop, "task", "yah client", action="update", id=one, due=soon))
    assert waits()[0] == [one] and waits()[2] == []
    # Le jour venu, elle est de nouveau là, sans entrer dans une file.
    on(laptop, one, "/put-off", None, headers=BAND, upTo=head(one)["last"]["id"], until=soon)
    assert waits()[0] == []
    monkeypatch.setattr(agenda, "clock", lambda: datetime.datetime.fromisoformat(f"{soon}T09:00:00").astimezone())
    app_client.app.state.clock.tick()
    back = head(one)
    assert (waits()[0], back["queue"], back["reminders"], back["messages"][-1]["text"]) == ([one], None, [], f"Rappel du {soon[8:]}/{soon[5:7]} : c'est le jour.")
    # Ramenée avant l'heure, depuis sa page.
    later = (agenda.today() + datetime.timedelta(days=2)).isoformat()
    for until, expected in ((later, []), ("", [one])):
        assert post(app_client, f"/boite/{one}/ranger", upTo=head(one)["last"]["id"], until=until).status_code == 303
        assert waits()[0] == expected


def test_an_agent_gives_the_turn_for_a_day(app_client, crew):  # noqa: F811
    laptop, day = crew["portable"], (agenda.today() + datetime.timedelta(days=6)).isoformat()
    one = start(laptop, "yah client", role="yah client", text=None)["id"]
    assert "à venir" in ask(laptop, "task", "yah client", action="update", id=one, turn="personne", result="x", when=agenda.today().isoformat()).text
    assert f"le {day[8:]}/{day[5:7]}" in said(ask(laptop, "task", "yah client", action="update", id=one, turn="personne", result="Vois Basile", when=day))
    found = app_client.get("/api/todos", headers=as_person()).json()["awaiting"]
    # Annoncée une fois, comme un message, avec son jour ; lue, elle se tait.
    (told,) = found["toRead"]
    assert (told["id"], told["returnsOn"], told["text"], told["role"], found["tasks"]) == (one, day, "Vois Basile", "yah client", [])
    assert app_client.post("/api/news/read", headers=as_person(), json={"upTo": found["readTo"]}).status_code == 200
    found = app_client.get("/api/todos", headers=as_person()).json()["awaiting"]
    assert (found["toRead"], [each["id"] for each in found["putOff"]]) == ([], [one])
    # Sa réponse rend le tour, et le jour est oublié.
    assert post(app_client, f"/boite/{one}/reponse", upTo=found["readTo"] or call(laptop, "GET", f"/threads/{one}").json()["last"]["id"], text="Fait par mail").status_code == 303
    assert call(laptop, "GET", f"/threads/{one}").json()["reminders"] == []


def test_the_turn_is_shut_until_it_is_lit(role, coo, monkeypatch):  # noqa: F811
    role("mare web", group="mare", manager="mare coo")
    mine = number(said(role("mare web", "task", action="create", subject="Affiche")))
    monkeypatch.delenv("YAH_HUMANS")
    assert all("turn" not in one["inputSchema"]["properties"] and (one["name"] != "task" or "options" not in one["inputSchema"]["properties"]) for one in tools.definitions())
    assert "Paramètre inconnu" in role("mare web", "task", action="update", id=mine, turn="personne", result="x").text
    monkeypatch.setenv("YAH_HUMANS", "1")
    assert "le tour est à" in said(role("mare web", "task", action="update", id=mine, turn="personne", result="x"))


PAGE = Speaker(PERSON, "page", None, "camille-1")


@pytest.fixture
def space(online):  # noqa: F811
    """La base de l'espace de Camille."""
    with psycopg.connect(next(one["database"] for one in online.spaces if one["name"] == "camille"), row_factory=dict_row, autocommit=True) as conn:
        yield conn


def give(conn, human, agent=None, group="mare", who=PAGE):  # noqa: F811
    with conn.transaction():
        return humans.hand(conn, who, group, human, "Le programme", "Écrire le programme à deux", agent)["id"]


def test_the_person_opens_a_task_for_two(space, lou, role):  # noqa: F811
    one = give(space, "Lou", "mare web")
    page = lou().text
    assert "À deux, un agent y travaille (1)" in page and "Le programme" in page and "Écrire le programme à deux" in page
    mine = said(role("mare web", "task"))
    assert "Le programme" in mine.split("Maintenant")[1] and "à deux, au tour de « mare web », avec « Lou »" in mine
    # Ce qui s'y écrit avant le premier tour est pour les deux.
    assert "Lou" in said(role("mare web", "send", reply_to=one, message="je commence par le lieu"))
    assert "je commence par le lieu" in lou().text
    refused = role("mare web", "task", action="update", id=one, status="completed", result="x")
    assert refused.status_code == 422 and "« Lou » qui la clôt" in refused.text
    assert "le tour est à « Lou »" in said(role("mare web", "task", action="update", id=one, turn="Lou", result="à toi"))
    page = lou().text
    assert "À toi (1)" in page and "je commence par le lieu" in page
    version = re.search(rf'name="id" value="{one}"><input type="hidden" name="version" value="(\d+)"', page).group(1)
    assert lou("geste", id=one, gesture="ecrire", text="vu", version=version).status_code == 303
    assert "Le programme" in said(role("mare web", "task")).split("Maintenant")[1]
    assert lou("geste", id=one, gesture="faite", text="Parfait", version=int(version) + 1).status_code == 303


def test_a_task_for_two_stays_shut_to_another_guest(space, lou):  # noqa: F811
    with space.transaction():
        humans.add(space, 990, 990, "Zoé", "mare")
    give(space, "Zoé", "mare web")
    page = lou().text
    assert "Une demande de Camille" in page and "Le programme" not in page and "Écrire le programme" not in page


def test_the_person_gives_a_task_to_a_human_alone_or_shares_it_with_an_agent(space, lou, role):  # noqa: F811
    give(space, "Lou")
    page = lou().text
    assert "À toi (1)" in page and "Écrire le programme à deux" in page
    give(space, PERSON, "mare web")
    assert "avec la personne" in said(role("mare web", "task"))
    assert lou().text.count("Écrire le programme à deux") == 1


def test_who_may_open_it_and_for_whom(space, lou, role, monkeypatch):  # noqa: F811
    for human, agent, group in (("Lou", "jardin coo", "mare"), ("Lou", "mare web", "jardin"), ("Lou", None, "jardin"), ("mare web", "mare coo", "mare"),
                                ("Inconnue", "mare web", "mare"), (PERSON, None, "mare")):
        with pytest.raises(Refused):
            give(space, human, agent, group)
    for who in (Speaker("mare coo", "session", "serveur", "s"), Speaker(PERSON, "invite", "serveur", "s", "mare coo"), Speaker(PERSON, "bandeau", "serveur", "s"), Speaker("lou", "membre", None, "compte 2")):
        with pytest.raises(HTTPException) as refused:
            give(space, "Lou", "mare web", who=who)
        assert refused.value.status_code == 403
    monkeypatch.delenv("YAH_HUMANS")
    with pytest.raises(HTTPException) as refused:
        give(space, "Lou", "mare web")
    assert refused.value.status_code == 404


def test_who_left_is_given_nothing_and_leaves_it_to_the_agent(space, lou, go, role, online):  # noqa: F811
    one = give(space, "Lou", "mare web")
    away = dict(account=online.accounts["Lou"], group="mare")
    assert go("camille", "membres", **away, gesture="retirer").status_code == 303
    assert "à deux" not in said(role("mare web", "task"))
    with pytest.raises(Refused):
        give(space, "Lou", "mare web")
    said(role("mare web", "send", reply_to=one, message="écrit sans Lou"))
    assert go("camille", "membres", **away, gesture="ajouter").status_code == 303
    page = lou().text
    assert "Écrire le programme" not in page and "écrit sans Lou" not in page


def test_a_title_stays_one_line(space, lou):  # noqa: F811
    for title in ("a\nb", "caché\u202e", "x" * 121, ""):
        with pytest.raises(Refused), space.transaction():
            humans.hand(space, PAGE, "mare", "Lou", title, "texte")


def test_offered_answers_leave_it_a_task(mare, role, linked, host):  # noqa: F811
    one = number(said(role("mare web", "task", action="create", subject="Choisir")))
    said(role("mare web", "task", action="update", id=one, turn="personne", result="Laquelle ?", options=["La bleue", "La verte"]))
    linked("camille")
    waits = host.get("/api/todos").json()["awaiting"]
    (task,) = waits["tasks"]
    assert (task["id"], task["options"], task["isShared"], waits["asked"]) == (one, ["La bleue", "La verte"], True, [])
    assert host.post(f"/api/demands/{one}/answer", json={"choice": 1, "upTo": task["upTo"]}, headers={"Origin": ORIGIN}).status_code == 200
    assert "Choisir" in said(role("mare web", "task")).split("Maintenant")[1]


def test_her_accord_is_never_given_to_the_words_of_another(space, lou, role, linked, host, monkeypatch):  # noqa: F811
    """Ce qu'une personne invitée demande ne se confie pas : ce serait l'accord de la personne donné aux mots d'un autre."""
    monkeypatch.setenv("YAH_DELEGATES", "1")
    lou("demander", title="Refaire l'affiche", text="En bleu", to="mare web")
    one = space.execute("SELECT id, assignee_key, partner_key FROM threads WHERE subject LIKE '%%affiche%%' ORDER BY id DESC LIMIT 1").fetchone()
    assert one["assignee_key"] == PERSON
    linked("camille")
    page = host.get(f"/api/tasks/{one['id']}").json()
    assert "assign" in page["can"] and not {"delegate", "step"} & set(page["can"])
    for name, body in (("delegate", {"role": "mare web", "upTo": page["upTo"]}), ("steps", {"role": "mare web", "subject": "Découper"})):
        answer = host.post(f"/api/tasks/{one['id']}/{name}", json=body, headers={"Origin": ORIGIN})
        assert (name, answer.status_code) in (("delegate", 403), ("steps", 422)) and ("autre personne" in answer.text or "ne se découpe pas" in answer.text), answer.text
    assert host.get(f"/api/tasks/{one['id']}").json()["version"] == page["version"]


def test_what_a_guest_closes_is_not_her_accord(space, lou, role, monkeypatch):  # noqa: F811
    monkeypatch.setenv("YAH_DELEGATES", "1")
    one = give(space, "Lou", "mare web")
    waiting = number(said(role("mare web", "task", action="create", subject="Imprimer", when=f"n° {one}")))
    said(role("mare web", "task", action="update", id=one, turn="Lou", result="à toi"))
    # Le tour est à elle : aucun rôle ne clôt.
    assert role("mare web", "task", action="update", id=one, status="completed", result="x").status_code == 422
    version = space.execute("SELECT version FROM threads WHERE id = %s", (one,)).fetchone()["version"]
    assert lou("geste", id=one, gesture="faite", text="Parfait", version=version).status_code == 303
    assert space.execute("SELECT status FROM threads WHERE id = %s", (one,)).fetchone()["status"] == "faite"
    told = said(role("mare web", "send", action="read", id=waiting))
    assert "par une autre personne, et ce n'est pas l'accord de la tienne" in told and "Lou" not in told.split("Elle attendait")[1]


def test_the_agent_who_passed_the_turn_is_the_one_waiting(mare, role, linked, host):  # noqa: F811
    one = number(said(role("mare coo", "send", to="mare web", kind="demande", subject="Affiche", message="fais l'affiche")))
    said(role("mare web", "task", action="update", id=one, turn="personne", result="Bleue ou verte ?"))
    linked("camille")
    asks = {each["name"]: each["asks"] for group in host.get("/api/team").json()["projects"] for each in group["roles"]}
    assert (asks["mare web"], asks["mare coo"]) == (1, 0)
