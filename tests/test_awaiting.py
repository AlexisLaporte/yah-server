"""« Pour moi » : les questions des agents, ceux qui se sont arrêtés sur une tâche, et ce qui est à lire."""
import datetime

import pytest
from test_agenda import head, mine
from test_boite import as_person, last
from test_nudges import publish, resting
from test_sessions import session
from test_threads import call, crew, start, views  # noqa: F401 (crew : une fixture)
from test_tools import said as tools

from yah import awaiting


def test_her_answer_never_covers_what_she_was_not_shown(app_client, crew, monkeypatch):  # noqa: F811
    """Sa réponse vaut jusqu'à `upTo` : tout message d'ici là est dans `text`, compté dans `unseen`, ou déjà lu par elle."""
    monkeypatch.setenv("YAH_HUMANS", "1")
    monkeypatch.setenv("YAH_DELEGATES", "1")
    laptop = crew["portable"]

    def shown(number) -> dict:
        waiting = seen(app_client)["awaiting"]
        return next(one for one in waiting["tasks"] + waiting["asked"] if one["id"] == number)

    def covered(number) -> None:
        one, thread = shown(number), call(laptop, "GET", f"/threads/{number}").json()
        read = next(each["upTo"] for each in thread["readers"] if each["actor"] == "personne")
        said = [each for each in thread["messages"] if read < each["id"] <= one["upTo"] and each["text"] and each["author"] != "personne"]
        hidden = [each for each in said if each["text"] not in one["text"]]
        assert len(hidden) == one["unseen"] and one["upTo"] == last(laptop, number)["id"], (one, hidden)
    question = start(laptop, "personne", subject="On ouvre ?", text="Tout est prêt.", options=["Oui", "Non"])["id"]
    task = start(laptop, "personne", subject="Signer", text="Deux papiers.")["id"]
    pair = start(laptop, "yah client", subject="Ranger", text="Le dossier entier")["id"]
    call(laptop, "POST", f"/threads/{pair}/messages", text="Commence par le fond")
    tools(laptop, "task", "yah client", action="update", id=pair, turn="personne", result="Je range le dossier ?")
    for number in (question, task, pair):
        covered(number)
    assert (shown(pair)["text"], shown(pair)["unseen"], shown(task)["unseen"]) == ("Je range le dossier ?", 2, 0)
    # Après la question, un message adressé à un autre : il se lit, avec son auteur et à qui il va.
    tools(laptop, "send", "yah client", reply_to=pair, message="Et j'efface la base au passage", to="yah cto")
    for number in (question, task):
        call(laptop, "POST", f"/threads/{number}/messages", text="Un mot de plus")
        covered(number)
    covered(pair)
    assert shown(pair)["text"] == "Je range le dossier ?\n\n« yah client », à « yah cto » : Et j'efface la base au passage"
    call(laptop, "POST", f"/threads/{pair}/messages", text="Surtout pas")
    assert shown(pair)["text"].endswith("\n\n« yah cto » : Surtout pas")
    # Lue en entier, elle n'a plus rien d'avant à annoncer ; au tour suivant, seulement ce qui s'est dit depuis.
    post(app_client, f"/api/demands/{pair}/answer", {"upTo": shown(pair)["upTo"], "text": "Range, n'efface rien"})
    call(laptop, "POST", f"/threads/{pair}/messages", text="Bien noté")
    tools(laptop, "task", "yah client", action="update", id=pair, turn="personne", result="C'est rangé, on ferme ?")
    covered(pair)
    assert (shown(pair)["text"], shown(pair)["unseen"]) == ("C'est rangé, on ferme ?", 1)


def seen(client):
    return client.get("/api/todos", headers=as_person()).json()


def post(client, path, body=None, expected=200):
    answer = client.post(path, headers=as_person(), json=body)
    assert answer.status_code == expected, answer.text


def test_questions_come_whole_with_the_blocking_first(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    calm = start(laptop, "personne", subject="Quel plan ?", text="Quel plan ?")["id"]
    pressing = start(laptop, "personne", subject="On ouvre ?", text="Tout est prêt.", options=["Oui", "Non"], blocking=True)["id"]
    call(laptop, "POST", f"/threads/{pressing}/messages", text="Jeudi, donc.")
    waits = seen(app_client)["awaiting"]
    (first,), (second,) = waits["asked"], waits["tasks"]
    assert (first["id"], first["text"], first["options"], first["role"], first["group"]) == (pressing, "Tout est prêt.\n\nJeudi, donc.", ["Oui", "Non"], "yah cto", "harness")
    # Un texte qui ne redit que le sujet ne se montre pas deux fois ; la réponse ne vaut que pour ce qui était montré.
    assert (second["id"], second["text"]) == (calm, "") and first["upTo"] == last(laptop, pressing)["id"]
    assert not first["isOwn"] and not second["isOwn"]


def test_an_agent_stopped_on_its_task_is_shown_and_resumed_by_her(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    task = mine(laptop, subject="Corriger les prix", priority="P1")
    publish(laptop, resting())
    (one,) = seen(app_client)["awaiting"]["stopped"]
    assert (one["id"], one["subject"], one["role"], one["group"], one["isUrgent"]) == (task["id"], "Corriger les prix", "yah cto", "harness", True)
    post(app_client, f"/api/demands/{task['id']}/resume")
    said = last(laptop, task["id"])
    assert (said["kind"], said["author"], said["channel"], said["text"]) == ("message", "personne", "page", awaiting.RESUME)
    assert views(laptop, "yah cto")["news"] == [task["id"]]
    # Elle n'entre pas dans l'échange : ce que l'agent y écrit ensuite ne lui revient pas.
    call(laptop, "POST", f"/threads/{task['id']}/messages", text="Je reprends")
    assert seen(app_client)["awaiting"]["toRead"] == []


@pytest.mark.parametrize("state", [{"minutes": 5}, {"state": "working"}])
def test_an_agent_at_work_is_not_stopped(app_client, crew, state):  # noqa: F811
    mine(crew["portable"])
    publish(crew["portable"], resting(**state))
    assert seen(app_client)["awaiting"]["stopped"] == []


def test_an_agent_that_waits_for_someone_is_not_stopped(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    mine(laptop)
    publish(laptop, resting())
    start(laptop, "yah client")
    assert seen(app_client)["awaiting"]["stopped"] == []


def test_only_the_task_of_an_agent_is_resumed(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    asked, told = start(laptop, "personne")["id"], start(laptop, "yah client", kind="info")["id"]
    post(app_client, f"/api/demands/{asked}/resume", expected=422)
    post(app_client, f"/api/demands/{told}/resume", expected=409)
    assert app_client.post(f"/api/demands/{asked}/resume", headers=as_person("https://ailleurs.test")).status_code == 403


def test_a_question_on_a_screen_is_told(app_client, crew):  # noqa: F811
    publish(crew["portable"], session("yah cto", state="waiting", waiting="question"), session("yah client", state="waiting", waiting="reply"))
    assert [(one["role"], one["group"]) for one in seen(app_client)["awaiting"]["screens"]] == [("yah cto", "harness")]


def test_reading_all_stops_at_what_was_shown(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    first = start(laptop, "personne", kind="info", subject="Livré", text="mot " * 200)["id"]
    asked = start(laptop, "personne")["id"]
    before = seen(app_client)["awaiting"]
    (one,) = before["toRead"]
    assert one["id"] == first and one["text"].endswith("…") and len(one["text"]) <= awaiting.EXCERPT + 1
    later = start(laptop, "personne", kind="info", subject="Arrivé après")["id"]
    post(app_client, "/api/news/read", {"upTo": before["readTo"]})
    after = seen(app_client)["awaiting"]
    assert [one["id"] for one in after["toRead"]] == [later] and [one["id"] for one in after["tasks"]] == [asked]
    (old,) = app_client.get("/api/news/earlier", headers=as_person()).json()
    assert (old["id"], old["kind"], old["role"]) == (first, "info", "yah cto")


def test_the_count_is_the_same_everywhere(app_client, crew):  # noqa: F811
    start(crew["portable"], "personne")
    start(crew["portable"], "personne", kind="info")
    publish(crew["portable"], session("yah cto", state="waiting", waiting="question"), session("yah client", state="waiting", waiting="reply"))
    yesterday, tomorrow = ((datetime.date.today() + datetime.timedelta(one)).isoformat() for one in (-2, 2))
    for title, due in (("En retard", yesterday), ("À venir", tomorrow)):
        post(app_client, "/api/todos", {"title": title, "to": "personne", "due": due}, expected=201)
    assert seen(app_client)["waiting"] == 4 == app_client.get("/api/team", headers=as_person()).json()["waiting"]
    assert '<span class="count">4</span>' in app_client.get("/taches", headers=as_person()).text


def test_a_task_is_done_without_a_word_and_taken_back(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    task = start(laptop, "personne", subject="Réunir les pièces", text="Deux papiers.")["id"]
    (one,) = seen(app_client)["awaiting"]["tasks"]
    assert (one["id"], one["isShared"], one["text"]) == (task, False, "Deux papiers.")
    post(app_client, f"/api/demands/{task}/undo", expected=409)
    call(laptop, "POST", f"/threads/{task}/messages", text="Un troisième, aussi.")
    post(app_client, f"/api/demands/{task}/done", {"upTo": one["upTo"]}, expected=409)
    post(app_client, f"/api/demands/{task}/done", {"upTo": last(laptop, task)["id"]})
    assert (last(laptop, task)["kind"], last(laptop, task)["text"], last(laptop, task)["author"]) == ("faite", awaiting.DONE, "personne")
    assert seen(app_client)["awaiting"]["tasks"] == [] and views(laptop, "yah cto")["news"] == [task]
    post(app_client, f"/api/demands/{task}/undo")
    assert [(one["id"], one["text"]) for one in seen(app_client)["awaiting"]["tasks"]] == [(task, "Deux papiers.\n\nUn troisième, aussi.")]
    for path, body in (("done", {"upTo": task}), ("undo", None)):
        assert app_client.post(f"/api/demands/{task}/{path}", headers=as_person("https://ailleurs.test"), json=body).status_code == 403


def test_only_what_is_hers_is_done_or_taken_back(app_client, crew):  # noqa: F811
    task = mine(crew["portable"])["id"]
    post(app_client, f"/api/demands/{task}/done", {"upTo": task}, expected=409)
    post(app_client, f"/api/demands/{task}/undo", expected=409)


def test_a_message_says_what_it_is_and_who_speaks(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    asked = app_client.post("/api/roles/yah cto/messages", headers=as_person(), json={"text": "Tailler la haie"}).json()["id"]
    call(laptop, "POST", f"/threads/{asked}/messages", text="Je commence")
    (one,) = seen(app_client)["awaiting"]["toRead"]
    assert (one["id"], one["kind"], one["role"], one["text"]) == (asked, "reply", "yah cto", "Je commence")


# ---------- La page d'une demande ----------

def page(client, number):
    return client.get(f"/demande/{number}", headers=as_person()).text


def test_the_text_of_a_task_comes_before_its_settings(app_client, crew):  # noqa: F811
    number = mine(crew["portable"], subject="Corriger les prix", priority="P2")["id"]
    call(crew["portable"], "POST", f"/threads/{number}/messages", text="Trois prix sont faux.")
    shown = page(app_client, number)
    where = [shown.index(one) for one in ("<h1>Corriger", "Trois prix sont faux.", "<textarea", '<aside aria-label="Réglages', 'class="when"', "Ajouter une étape", "Passer à un autre agent")]
    assert where == sorted(where) and "P2" not in shown.split("<aside")[0]


def test_urgent_is_a_box_and_unticked_it_keeps_the_rank_of_the_agent(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    number = mine(laptop, priority="P2")["id"]

    def save(*priorities):
        fields = {"version": str(head(laptop, number)["version"]), "when": "now", "due": "", "priority": list(priorities)}
        assert app_client.post(f"/demande/{number}/quand", headers=as_person(), data=fields, follow_redirects=False).status_code == 303
        return head(laptop, number)["priority"]
    assert '<input type="hidden" name="priority" value="P2">' in page(app_client, number)
    assert save("P2") == "P2" and save("P1", "P2") == "P1"
    shown = page(app_client, number)
    assert 'value="P1" checked' in shown and '<input type="hidden" name="priority" value="">' in shown and "marquée urgente" in shown
    assert save("") is None


def test_a_stopped_agent_is_resumed_from_its_task(app_client, crew):  # noqa: F811
    laptop = crew["portable"]
    number, other = mine(laptop)["id"], mine(laptop)["id"]
    assert "n'y travaille plus" not in page(app_client, other)
    publish(laptop, resting())
    assert "n'y travaille plus depuis" in page(app_client, number) and "n'y travaille plus" not in page(app_client, other)
    sent = app_client.post(f"/demande/{number}/relancer", headers=as_person(), follow_redirects=False)
    assert sent.headers["location"] == f"/demande/{number}?ok=relancee" and last(laptop, number)["text"] == awaiting.RESUME
    assert app_client.post(f"/demande/{number}/relancer", headers=as_person("https://ailleurs.test")).status_code == 403
