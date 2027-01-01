"""L'API des tâches de l'application : ce que montrent les listes, une tâche entière, et chaque geste, permis ou non."""
import datetime

import pytest
from test_equipe import as_person
from test_sessions import session
from test_site import crew, post, read  # noqa: F401 (fixture)
from test_threads import start
from test_tools import said

CTO, CLIENT = "yah cto", "yah client"
TODAY = datetime.date.today()


def later(days: int) -> str:
    return (TODAY + datetime.timedelta(days=days)).isoformat()


def ids(client, query="") -> list[int]:
    return [one["id"] for one in read(client, f"/api/tasks{query}")["tasks"]]


def gesture(client, number, name, status=200, **body):
    answer = post(client, f"/api/tasks/{number}/{name}", **body)
    assert answer.status_code == status, answer.text
    return answer.json()


@pytest.fixture
def made(app_client, crew):  # noqa: F811
    return {"theirs": start(crew, CLIENT, CTO, subject="Relire la page")["id"], "urgent": start(crew, CTO, CLIENT, subject="Réparer la porte", blocking=True)["id"],
            "question": start(crew, "personne", CTO, subject="Publier ?", options=["Oui", "Non"])["id"], "todo": start(crew, "personne", CTO, subject="Signer")["id"]}


def test_only_the_person_reads_and_writes(app_client, crew, made):  # noqa: F811
    for path in ("/api/tasks", f"/api/tasks/{made['theirs']}"):
        assert crew.call("GET", path).status_code == 403 and app_client.get(path).status_code == 401
    for name in ("answer", "messages", "done", "hand-over", "put-off", "undo", "close", "reopen", "read", "resume", "star", "when", "steps", "assign"):
        path = f"/api/tasks/{made['theirs']}/{name}"
        assert post(app_client, path, origin="https://ailleurs.fr").status_code == 403, name
        assert app_client.post(path, json={}, headers={"Origin": "https://yah.example.com"}).status_code in (401, 403), name


def test_the_lists(app_client, made):
    assert ids(app_client) == [made["urgent"], made["theirs"]]
    assert ids(app_client, "?which=mine") == [made["question"], made["todo"]]
    assert ids(app_client, "?q=porte") == [made["urgent"]] and ids(app_client, "?role=yah%20client") == [made["theirs"]]
    assert ids(app_client, "?group=harness") == [made["urgent"], made["theirs"]] and ids(app_client, "?group=autre") == []
    assert app_client.get("/api/tasks?role=inconnu", headers=as_person()).status_code == 404
    assert app_client.get("/api/tasks?which=closed&after=x", headers=as_person()).status_code == 422


def test_what_is_closed_comes_by_pages(app_client, made):
    for name in ("todo", "question"):
        gesture(app_client, made[name], "done" if name == "todo" else "answer", upTo=made[name], **({} if name == "todo" else {"choice": 0}))
    first = read(app_client, "/api/tasks?which=closed&limit=1")
    assert [(one["id"], one["result"], one["status"]) for one in first["tasks"]] == [(made["question"], "Oui", "faite")] and first["next"]
    second = read(app_client, f"/api/tasks?which=closed&limit=1&after={first['next']}")
    assert [one["id"] for one in second["tasks"]] == [made["todo"]] and second["next"] is None
    assert ids(app_client, "?which=mine") == []


def test_what_is_closed_is_filtered_and_found_in_its_messages(app_client, crew, made):  # noqa: F811
    info = start(crew, "personne", CTO, kind="info", subject="Nouvelle", text="Le catalogue des violettes est prêt.")["id"]
    assert read(app_client, f"/api/tasks/{info}")["kind"] == "info"
    gesture(app_client, made["question"], "answer", upTo=made["question"], choice=0)
    kept = start(crew, "personne", CTO, subject="Choisir", text="Entre les violettes et les roses.")["id"]
    gesture(app_client, kept, "close", upTo=kept)
    assert ids(app_client, "?which=closed&status=abandonnee") == [kept] and ids(app_client, "?which=closed&status=faite") == [made["question"]]
    assert set(ids(app_client, "?which=closed&family=person")) == {kept, made["question"]} and ids(app_client, "?which=closed&family=self") == []
    # Les infos seulement si on les demande ; le passage, seulement s'il n'est pas déjà sous les yeux.
    assert ids(app_client, "?which=closed&q=violettes") == [kept] and set(ids(app_client, "?which=closed&q=violettes&infos=true")) == {kept, info}
    (one,) = read(app_client, "/api/tasks?which=closed&q=violettes")["tasks"]
    assert one["excerpt"] == "Entre les violettes et les roses." and read(app_client, "/api/tasks?which=closed&q=publier")["tasks"][0]["excerpt"] is None
    assert app_client.get("/api/tasks?which=closed&status=ouverte", headers=as_person()).status_code == 422


def test_what_is_allowed_is_said(app_client, made):
    allowed = {name: set(read(app_client, f"/api/tasks/{number}")["can"]) for name, number in made.items()}
    assert allowed["question"] == {"answer", "message", "close", "putOff"}
    assert allowed["todo"] == {"answer", "message", "close", "putOff", "done", "handOver"}
    assert allowed["theirs"] == {"message", "star", "assign", "when", "step", "resume"}
    # Permis dans la liste comme sur la page.
    assert {one["id"]: set(one["can"]) for one in read(app_client, "/api/tasks")["tasks"]}[made["theirs"]] == allowed["theirs"]


def test_she_answers_undoes_and_changes_her_mind(app_client, crew, made):  # noqa: F811
    done = gesture(app_client, made["todo"], "done", upTo=made["todo"])
    assert done["status"] == "faite" and set(done["can"]) == {"reopen", "undo"}
    back = gesture(app_client, made["todo"], "undo")
    assert back["status"] == "ouverte" and "done" in back["can"]
    answered = gesture(app_client, made["question"], "answer", text="Demain\r\nmatin", upTo=made["question"])
    assert (answered["result"], answered["messages"][-1]["gesture"]) == ("Demain\nmatin", "close : faite")
    changed = gesture(app_client, made["question"], "reopen", text="Non, jamais", upTo=answered["upTo"])
    assert (changed["status"], changed["result"]) == ("faite", "Non, jamais")
    # Ce qui est arrivé depuis qu'elle a lu n'est pas couvert par sa réponse.
    other = start(crew, "personne", CTO, subject="Effacer ?", options=["Oui", "Non"])["id"]
    assert crew.call("POST", f"/threads/{other}/messages", role="yah%20cto", session=session("x")["sid"], json={"text": "Et tout le reste"}).status_code == 201
    gesture(app_client, other, "answer", 409, choice=0, upTo=other)
    gesture(app_client, other, "answer", 422, upTo=other)
    assert gesture(app_client, other, "close", upTo=read(app_client, f"/api/tasks/{other}")["upTo"])["status"] == "abandonnee"


def test_she_arranges_the_task_of_an_agent(app_client, made):
    number = made["theirs"]
    assert gesture(app_client, number, "star", on=True)["starred"] is True
    assert gesture(app_client, number, "star", on=False)["starred"] is False
    version = read(app_client, f"/api/tasks/{number}")["version"]
    dated = gesture(app_client, number, "when", when="dated", due=later(20), reminders=[later(9), later(5)], priority="P1", version=version)
    assert (dated["column"], dated["due"], dated["reminders"], dated["priority"]) == ("dated", later(20), [later(5), later(9)], "P1")
    # Sur une version qui n'est plus la sienne, rien ne change.
    gesture(app_client, number, "when", 412, when="now", version=version)
    gesture(app_client, number, "when", 422, when="dated", version=dated["version"])
    same = gesture(app_client, number, "when", when="dated", due=later(20), reminders=[later(5), later(9)], priority="P1", version=dated["version"])
    assert same["version"] == dated["version"]
    put_off = gesture(app_client, number, "when", when="later", version=same["version"])
    assert (put_off["column"], put_off["due"], put_off["reminders"], put_off["priority"]) == ("later", None, [], None)
    # Ce qu'elle porte ne se range pas.
    gesture(app_client, made["todo"], "when", 422, when="later", version=read(app_client, f"/api/tasks/{made['todo']}")["version"])


def test_she_splits_hands_over_and_resumes(app_client, made):
    number = made["theirs"]
    split = gesture(app_client, number, "steps", 201, subject="Vérifier les liens", role=CTO)
    assert [(one["subject"], one["role"], one["tone"]) for one in split["steps"]] == [("Vérifier les liens", CTO, "idle")] and split["stepsTotal"] == 1
    step = read(app_client, f"/api/tasks/{split['steps'][0]['id']}")
    assert step["whole"]["id"] == number and "step" not in step["can"]
    gesture(app_client, number, "steps", 422, subject="x", role="personne")
    assert gesture(app_client, number, "resume")["messages"][-1]["author"] == "personne"
    passed = gesture(app_client, number, "assign", role=CTO, text="Tu la connais mieux", version=read(app_client, f"/api/tasks/{number}")["version"])
    assert passed["assignee"] == CTO and passed["messages"][-1]["text"] == "Tu la connais mieux" and "passée de" in passed["messages"][-2]["gesture"]
    gesture(app_client, number, "messages", 422, text="  ", upTo=number)
    gesture(app_client, 10**9, "resume", 404)


def test_she_hands_a_task_back(app_client, made):
    back = gesture(app_client, made["todo"], "hand-over", upTo=made["todo"])
    assert (back["assignee"], back["partner"], back["column"], back["status"]) == (CTO, None, "now", "ouverte")
    gesture(app_client, made["todo"], "hand-over", 403, upTo=back["upTo"])
    gesture(app_client, made["question"], "hand-over", 409, upTo=made["question"])
    assert ids(app_client, "?which=mine") == [made["question"]]


def test_the_turn_it_was_given_with_is_told(app_client, crew, made):  # noqa: F811
    assert read(app_client, f"/api/tasks/{made['question']}")["turnId"] == read(app_client, f"/api/tasks/{made['question']}")["messages"][0]["id"]
    assert read(app_client, f"/api/tasks/{made['theirs']}")["turnId"] is None


def test_her_page_starts_from_the_message_that_gave_her_the_turn(app_client, crew, monkeypatch):  # noqa: F811
    monkeypatch.setenv("YAH_HUMANS", "1")
    number = start(crew, CTO, CLIENT, subject="Choisir le jour")["id"]
    for who, text in ((CTO, "Quel jour ?"), (CLIENT, "Lundi ?"), (CTO, "Trop tôt."), (CLIENT, "Jeudi ?"), (CTO, "Je demande.")):
        said(crew, "send", who, reply_to=number, message=text)
    said(crew, "task", CTO, action="update", id=number, turn="personne", result="Quel jour retenir ?", options=["Jeudi", "Vendredi", "Aucun"])
    seen = read(app_client, f"/api/tasks/{number}")
    assert [one["text"] for one in seen["messages"] if one["id"] >= seen["turnId"]] == ["Quel jour retenir ?"]
    assert seen["options"] == ["Jeudi", "Vendredi", "Aucun"] and len([one for one in seen["messages"] if one["id"] < seen["turnId"]]) == 6
