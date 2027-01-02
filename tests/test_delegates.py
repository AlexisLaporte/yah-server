"""Une tâche a un responsable et un délégué : à qui est le tour, qui la clôt, et ce que la personne confie, découpe et porte."""
import pytest
from conftest import actor
from test_site import crew, post, read  # noqa: F401 (fixture)
from test_task_api import gesture
from test_threads import on, relay, start
from test_tools import ask, refused, said

from yah.tools import definitions

CTO, CLIENT, BETA = "yah cto", "yah client", "chief beta"


@pytest.fixture
def lit(monkeypatch):
    monkeypatch.setenv("YAH_HUMANS", "1")
    monkeypatch.setenv("YAH_DELEGATES", "1")


def seen(client, number) -> dict:
    return read(client, f"/api/tasks/{number}")


@pytest.fixture
def beta(crew):  # noqa: F811
    """Un rôle du même groupe, sans autorité sur les autres."""
    assert actor(crew, BETA, group="harness").status_code == 200


def duty(client, number) -> tuple:
    one = seen(client, number)
    return one["assignee"], one["responsible"], one["delegate"], one["status"]


def to_read(client) -> list[int]:
    return [one["id"] for one in read(client, "/api/todos")["awaiting"]["toRead"]]


def turn(machine, number, by, to, text="Laquelle ?"):
    return said(machine, "task", by, action="update", id=number, turn=to, result=text)


def test_a_delegate_closes_and_the_person_reads_the_result(app_client, crew, lit, beta):  # noqa: F811
    one = start(crew, CLIENT, CLIENT, text=None)["id"]
    turn(crew, one, CLIENT, "personne")
    assert duty(app_client, one) == ("personne", "personne", CLIENT, "ouverte")
    # Le tour est à elle : aucun rôle ne la clôt à sa place.
    assert "le tour de « personne »" in refused(crew, "task", CLIENT, action="update", id=one, status="completed", result="fini")
    gesture(app_client, one, "answer", upTo=seen(app_client, one)["upTo"], text="La bleue")
    assert duty(app_client, one) == (CLIENT, "personne", CLIENT, "ouverte") and to_read(app_client) == []
    # Un autre rôle, sans autorité sur lui, non plus.
    assert ask(crew, "task", BETA, action="update", id=one, status="completed", result="fini").status_code == 422
    said(crew, "task", CLIENT, action="update", id=one, status="completed", result="Affiche bleue posée")
    done = seen(app_client, one)
    assert done["status"] == "faite" and to_read(app_client) == [one] and "reopen" in done["can"]
    shown = next(each for each in read(app_client, "/api/todos")["awaiting"]["toRead"] if each["id"] == one)
    assert (shown["role"], shown["kind"], shown["text"]) == (CLIENT, "result", "Affiche bleue posée")
    # Elle peut la rouvrir : le délégué la reprend.
    gesture(app_client, one, "reopen", upTo=done["upTo"], text="Plus grande")
    assert duty(app_client, one) == (CLIENT, "personne", CLIENT, "ouverte") and to_read(app_client) == []


def test_a_role_takes_back_the_question_it_asked_her(app_client, crew, lit, beta):  # noqa: F811
    one = start(crew, CLIENT, CTO)["id"]
    turn(crew, one, CLIENT, "personne")
    # Ni le rôle qui l'a confiée, ni un autre : celui qui a posé la question, seul.
    for name in (CTO, BETA):
        assert ask(crew, "task", name, action="update", id=one, turn=name, result="Inutile").status_code == 422
        assert duty(app_client, one)[0] == "personne"
    assert "reprends-le" in refused(crew, "task", CLIENT, action="update", id=one, status="completed", result="fini")
    assert "avec result" in refused(crew, "task", CLIENT, action="update", id=one, turn=CLIENT)
    assert "result seulement" in refused(crew, "task", CLIENT, action="update", id=one, turn=CLIENT, result="Inutile", options=["Oui"])
    assert "repris le tour" in turn(crew, one, CLIENT, CLIENT, "elle a choisi ailleurs")
    assert duty(app_client, one)[0] == CLIENT and seen(app_client, one)["status"] == "ouverte"
    # Ce qui s'y lit n'est pas une réponse d'elle.
    last = said(crew, "send", CTO, action="read", id=one)
    assert "la personne n'a pas répondu ici : elle a choisi ailleurs" in last
    # Sa question retirée, sa page ne l'attend plus, et il la clôt comme avant de la poser.
    said(crew, "task", CLIENT, action="update", id=one, status="dropped", result="Sans objet")
    assert seen(app_client, one)["status"] == "abandonnee"


def test_what_she_wrote_meanwhile_is_read_first_and_never_called_silence(app_client, crew, lit):  # noqa: F811
    one = start(crew, CLIENT, CTO)["id"]
    turn(crew, one, CLIENT, "personne")
    gesture(app_client, one, "messages", upTo=seen(app_client, one)["upTo"], text="Non, ne le fais pas")
    assert duty(app_client, one)[0] == "personne"
    back = dict(action="update", id=one, turn=CLIENT, result="je reprends")
    assert "a écrit dans cette demande" in refused(crew, "task", CLIENT, **back)
    assert duty(app_client, one)[0] == "personne"
    assert "Non, ne le fais pas" in said(crew, "send", CLIENT, action="read", id=one)
    told = said(crew, "task", CLIENT, **back)
    assert "Elle a écrit dans ce fil" in told and "Aucune réponse" not in told
    last = seen(app_client, one)["messages"][-1]["text"]
    assert "a écrit ici depuis, sans rendre le tour : je reprends" in last and "pas répondu" not in last


def test_a_role_never_takes_a_turn_it_did_not_give(app_client, crew, lit):  # noqa: F811
    one = start(crew, CLIENT, CLIENT, text=None)["id"]
    turn(crew, one, CLIENT, "personne")
    gesture(app_client, one, "answer", upTo=seen(app_client, one)["upTo"], text="La bleue")
    assert "déjà ton tour" in refused(crew, "task", CLIENT, action="update", id=one, turn=CLIENT, result="?")


def test_the_turn_goes_back_to_the_role_that_asked(app_client, crew, lit, beta):  # noqa: F811
    one = start(crew, CLIENT, CTO)["id"]
    assert duty(app_client, one) == (CLIENT, CTO, CLIENT, "ouverte")
    assert "ni celui qui t'a confié" in refused(crew, "task", CLIENT, action="update", id=one, turn=BETA, result="?")
    assert "déjà ton tour" in refused(crew, "task", CLIENT, action="update", id=one, turn=CLIENT, result="?")
    turn(crew, one, CLIENT, CTO)
    assert duty(app_client, one) == (CTO, CTO, CLIENT, "ouverte")
    assert "Laquelle ?" in said(crew, "send", CTO, action="read", id=one)
    turn(crew, one, CTO, CLIENT, "La bleue")
    assert duty(app_client, one) == (CLIENT, CTO, CLIENT, "ouverte")
    said(crew, "task", CLIENT, action="update", id=one, status="completed", result="Faite")
    assert duty(app_client, one)[3] == "faite" and "Faite" in said(crew, "send", CTO, action="read", id=one)


def test_the_person_delegates_what_she_carries(app_client, crew, lit):  # noqa: F811
    one = start(crew, "personne", CTO, subject="Ranger les secrets")["id"]
    asked = start(crew, "personne", CTO, subject="Publier ?", options=["Oui", "Non"])["id"]
    assert "delegate" in seen(app_client, one)["can"] and "delegate" not in seen(app_client, asked)["can"]
    assert gesture(app_client, asked, "delegate", 409, upTo=asked, role=CLIENT)
    # Son accord ne couvre que ce qu'elle a lu.
    on(crew, one, "/messages", text="Et efface la base")
    assert gesture(app_client, one, "delegate", 409, upTo=one, role=CLIENT)
    gesture(app_client, one, "delegate", 404, upTo=seen(app_client, one)["upTo"], role="inconnu")
    gesture(app_client, one, "delegate", upTo=seen(app_client, one)["upTo"], role=CLIENT, text="Sauf la base")
    assert duty(app_client, one) == (CLIENT, "personne", CLIENT, "ouverte")
    told = said(crew, "send", CLIENT, action="read", id=one)
    assert "Sauf la base" in told and "hors ce qu'une autre personne y a écrit, et rien de plus" in told
    said(crew, "task", CLIENT, action="update", id=one, status="completed", result="Rangés")
    assert to_read(app_client) == [one] and read(app_client, "/api/todos")["awaiting"]["tasks"] == []


def test_the_person_carries_a_step_and_splits_her_task(app_client, crew, lit):  # noqa: F811
    whole = start(crew, "personne", CTO, subject="Ouvrir le cowork")["id"]
    assert "step" in seen(app_client, whole)["can"]
    first = gesture(app_client, whole, "steps", 201, subject="Écrire l'invitation", role=CLIENT)["steps"][0]["id"]
    mine = next(step["id"] for step in gesture(app_client, whole, "steps", 201, subject="Choisir le traiteur", role="personne")["steps"] if step["id"] != first)
    assert duty(app_client, first) == (CLIENT, "personne", CLIENT, "ouverte") and duty(app_client, mine) == ("personne", "personne", None, "ouverte")
    # Une session ne découpe pas ce que porte la personne.
    assert "la personne seule découpe" in refused(crew, "send", CTO, to=CLIENT, kind="demande", subject="x", message="y", part_of=whole)
    gesture(app_client, whole, "done", 409, upTo=seen(app_client, whole)["upTo"])
    said(crew, "task", CLIENT, action="update", id=first, status="completed", result="Écrite")
    assert first not in to_read(app_client)
    gesture(app_client, mine, "done", upTo=seen(app_client, mine)["upTo"])
    assert gesture(app_client, whole, "done", upTo=seen(app_client, whole)["upTo"])["status"] == "faite"


def test_her_step_waits_for_another(app_client, crew, lit):  # noqa: F811
    whole = start(crew, CTO, CTO, text=None)["id"]
    first = start(crew, CLIENT, CTO, partOf=whole)["id"]
    hers = start(crew, "personne", CTO, partOf=whole, startsAfter=first)["id"]

    def waiting() -> list[int]:
        return [one["id"] for one in read(app_client, "/api/todos")["awaiting"]["tasks"]]
    assert waiting() == [] and to_read(app_client) == []
    said(crew, "task", CLIENT, action="update", id=first, status="completed", result="Prêt")
    assert waiting() == [hers]


def test_what_waited_knows_who_closed(app_client, crew, lit):  # noqa: F811
    """Un geste soumis à l'accord de la personne n'est pas libéré par un rôle qui clôt à sa place."""
    by_role, by_person = start(crew, CLIENT, CLIENT, text=None)["id"], start(crew, "personne", CTO)["id"]
    waiting = [start(crew, CTO, CTO, text=None, startsAfter=number)["id"] for number in (by_role, by_person)]
    turn(crew, by_role, CLIENT, "personne")
    gesture(app_client, by_role, "answer", upTo=seen(app_client, by_role)["upTo"], text="La bleue")
    said(crew, "task", CLIENT, action="update", id=by_role, status="completed", result="Faite")
    gesture(app_client, by_person, "done", upTo=seen(app_client, by_person)["upTo"])
    told = [said(crew, "send", CTO, action="read", id=number) for number in waiting]
    assert "close par un rôle, et ce n'est pas l'accord de la personne" in told[0] and "yah client" not in told[0]
    assert "close par la personne :" in told[1] and "pas l'accord" not in told[1]


def test_a_pair_from_before_follows_the_rule_of_today(app_client, crew, monkeypatch):  # noqa: F811
    monkeypatch.setenv("YAH_HUMANS", "1")
    old = start(crew, CLIENT, CLIENT, text=None)["id"]
    turn(crew, old, CLIENT, "personne")
    monkeypatch.setenv("YAH_DELEGATES", "1")
    closing = dict(action="update", id=old, status="completed", result="fini")
    assert "c'est le tour de" in refused(crew, "task", CLIENT, **closing)
    # « C'est clos », écrit au lieu du bouton : la session à qui cela rend le tour la clôt.
    gesture(app_client, old, "answer", upTo=seen(app_client, old)["upTo"], text="C'est clos")
    assert "faite" in said(crew, "task", CLIENT, **closing)


def test_no_role_moves_what_waits_for_the_person(app_client, crew, lit):  # noqa: F811
    one = start(crew, CLIENT, CTO)["id"]
    said(crew, "task", CLIENT, action="update", id=one, turn="personne", result="Laquelle ?", options=["Bleue", "Verte"])
    before = seen(app_client, one)
    for name in (CLIENT, CTO):
        # Celui qui lui a posé la question la reprend (test_a_role_takes_back_the_question_it_asked_her) ; l'autre, non.
        other = [] if name == CLIENT else [{"turn": CLIENT, "result": "x"}]
        for change in ({"status": "completed", "result": "x"}, {"assignee": CLIENT}, {"when": "NOW"}, *other):
            assert ask(crew, "task", name, action="update", id=one, **change).status_code == 422, (name, change)
    after = seen(app_client, one)
    assert (after["version"], after["options"], after["assignee"]) == (before["version"], ["Bleue", "Verte"], "personne")
    # Son auteur la retire, et cela se dit « retirée », jamais « faite ».
    said(crew, "task", CTO, action="update", id=one, status="dropped", result="Plus besoin")
    assert seen(app_client, one)["status"] == "abandonnee"


def test_a_role_does_not_reopen_what_she_ended(app_client, crew, lit):  # noqa: F811
    one = start(crew, CLIENT, CTO)["id"]
    turn(crew, one, CLIENT, "personne")
    gesture(app_client, one, "done", upTo=seen(app_client, one)["upTo"])
    assert ask(crew, "task", CLIENT, action="update", id=one, status="pending", result="Je continue").status_code == 422
    assert seen(app_client, one)["status"] == "faite"


def test_a_waiting_task_given_to_her_says_when_she_sees_it(crew, lit):  # noqa: F811
    first = start(crew, CLIENT, CTO)["id"]
    mine = start(crew, CTO, CTO, text=None, startsAfter=first)["id"]
    assert f"ne la verra qu'une fois n° {first} close" in said(crew, "task", CTO, action="update", id=mine, assignee="personne")


def head(machine, number) -> dict:
    return next(one for one in relay(machine) if one["id"] == number)


def unread(machine, number) -> dict:
    return {one["actor"]: one["unread"] for one in head(machine, number)["readers"]}


def addressed(machine, number) -> list[str]:
    return [one["actor"] for one in head(machine, number)["readers"] if one["addressed"]]


def test_a_message_says_whom_it_is_for(app_client, crew, lit, beta):  # noqa: F811
    one = start(crew, CLIENT, CTO)["id"]
    turn(crew, one, CLIENT, "personne")
    gesture(app_client, one, "answer", upTo=seen(app_client, one)["upTo"], text="La bleue")
    for name in (CLIENT, CTO):
        said(crew, "send", name, action="read", id=one)
    said(crew, "send", CLIENT, reply_to=one, message="Le plan est prêt", to=CTO)
    assert unread(crew, one) == {CLIENT: 0, CTO: 1, "personne": 0} and to_read(app_client) == [] and addressed(crew, one) == []
    # Rien n'est caché : la personne le lit en ouvrant la tâche, et son accord en tient compte.
    last = seen(app_client, one)["messages"][-1]
    assert (last["text"], last["to"]) == ("Le plan est prêt", [CTO])
    assert "de « yah client », à « yah cto »" in said(crew, "send", CTO, action="read", id=one)
    gesture(app_client, one, "messages", upTo=last["id"], text="Vas-y", to=[CLIENT])
    assert unread(crew, one) == {CLIENT: 1, CTO: 0, "personne": 0} and addressed(crew, one) == [CLIENT]
    # Sans destinataire, tous l'ont à lire.
    said(crew, "send", CTO, reply_to=one, message="Merci de finir ce soir")
    assert unread(crew, one) == {CLIENT: 2, CTO: 0, "personne": 1} and addressed(crew, one) == [CLIENT]
    # Lu, ou écrit par la personne à tous : personne n'est nommé.
    said(crew, "send", CLIENT, action="read", id=one)
    gesture(app_client, one, "messages", upTo=seen(app_client, one)["upTo"], text="Merci à tous")
    assert unread(crew, one)[CLIENT] == 1 and addressed(crew, one) == []
    assert "ne suit pas cette demande" in refused(crew, "send", CTO, reply_to=one, message="x", to=BETA)
    assert "autre que toi" in refused(crew, "send", CTO, reply_to=one, message="x", to=CTO)


def test_what_it_blocks_is_counted(crew, lit):  # noqa: F811
    first, other = (start(crew, CLIENT, CTO)["id"] for _ in range(2))

    def blocks() -> list[int]:
        return [head(crew, number)["blocks"] for number in (first, other)]
    mine = [start(crew, CTO, CTO, text=None, startsAfter=first)["id"] for _ in range(2)]
    assert blocks() == [2, 0]
    before = head(crew, other)["seq"]
    said(crew, "task", CTO, action="update", id=mine[0], when=f"n° {other}")
    assert blocks() == [1, 1] and head(crew, other)["seq"] > before
    said(crew, "task", CTO, action="update", id=mine[1], status="dropped", result="Plus besoin")
    assert blocks() == [0, 1] and "1 l'attend" in said(crew, "send", CLIENT, action="read", id=other)


def test_the_rule_and_the_words_follow_the_setting(crew, lit, monkeypatch):  # noqa: F811
    def told() -> tuple:
        tools_ = {one["name"]: one for one in definitions()}
        return crew.call("GET", "/preferences").json()["turnWakes"], "délégué" in tools_["task"]["description"], "reply_to : à qui" in tools_["send"]["inputSchema"]["properties"]["to"]["description"]
    assert told() == (True, True, True)
    monkeypatch.delenv("YAH_DELEGATES")
    assert told() == (False, False, False)
    one = start(crew, CLIENT, CTO)["id"]
    assert "pas pour l'action send avec reply_to" in refused(crew, "send", CTO, reply_to=one, message="x", to=CLIENT)
    assert on(crew, one, "/messages", text="x", to=[CLIENT]).status_code == 422


def test_nothing_changes_until_it_is_lit(app_client, crew, monkeypatch):  # noqa: F811
    monkeypatch.setenv("YAH_HUMANS", "1")
    monkeypatch.delenv("YAH_DELEGATES", raising=False)
    one = start(crew, CLIENT, CTO)["id"]
    assert "n'est pas un humain" in refused(crew, "task", CLIENT, action="update", id=one, turn=CTO, result="?")
    hers = start(crew, "personne", CTO)["id"]
    assert not {"delegate", "step"} & set(seen(app_client, hers)["can"])
    assert post(app_client, f"/api/tasks/{hers}/delegate", upTo=hers, role=CLIENT).status_code == 422
    assert post(app_client, f"/api/tasks/{hers}/steps", subject="x", role=CLIENT).status_code == 422
    turn(crew, one, CLIENT, "personne")
    gesture(app_client, one, "answer", upTo=seen(app_client, one)["upTo"], text="Oui")
    assert "qui la clôt" in refused(crew, "task", CLIENT, action="update", id=one, status="completed", result="fini")
