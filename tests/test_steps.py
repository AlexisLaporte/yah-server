"""Les étapes d'une demande (yah/steps.py) : qui découpe, dans quel ordre elles démarrent, ce que le porteur de l'ensemble en sait."""
import json

import pytest

from conftest import actor, quoted
from yah import actors, gestures
from test_agenda import at, day, tick  # noqa: F401 (des fixtures)
from test_manage import get, post
from test_threads import call, on, start, unread, views
from test_tools import ask, crew as base, refused, said  # noqa: F401 (base : une fixture)

CTO, CLIENT, SHIP = "yah cto", "yah client", "yah ship"


@pytest.fixture
def crew(base):  # noqa: F811
    """yah cto › yah client › yah ship."""
    assert actor(base["portable"], SHIP, group="harness", manager=CLIENT).status_code == 200
    return base


@pytest.fixture
def laptop(crew):
    return crew["portable"]


def whole(laptop, role=CTO, **fields):
    return start(laptop, role, role, text=None, **fields)["id"]


def step(laptop, part_of, to=CLIENT, by=CTO, **fields):
    return start(laptop, to, by, partOf=part_of, **fields)["id"]


def head(laptop, number, role=CTO):
    answer = call(laptop, "GET", f"/threads/{number}", role)
    assert answer.status_code == 200, answer.text
    return answer.json()


def done(laptop, number, role, status="faite"):
    answer = on(laptop, number, "/close", role, status=status, result=f"résultat de {number}")
    assert answer.status_code == 200, answer.text


def test_a_finished_step_shows_in_its_whole_and_wakes_nobody(laptop):
    one = whole(laptop)
    first, second = step(laptop, one), step(laptop, one, SHIP)
    # Chez son porteur, une tâche comme une autre ; chez celui de l'ensemble, seulement dans l'ensemble.
    assert views(laptop, CLIENT)["now"] == [first] and views(laptop, CTO) == {"news": [], "now": [one], "later": [], "waiting": []}
    assert head(laptop, first)["partOf"] == {"id": one, "subject": "Sujet", "assignee": CTO}
    done(laptop, first, CLIENT)
    assert views(laptop, CTO)["news"] == []
    steps = head(laptop, one)["steps"]
    assert [(each["id"], each["status"], each["result"]) for each in steps] == [(first, "faite", f"résultat de {first}"), (second, "ouverte", None)]
    done(laptop, second, SHIP)
    # La dernière close, une seule annonce : sur l'ensemble.
    assert views(laptop, CTO)["news"] == [one] and head(laptop, one)["messages"][-1]["text"] == "Toutes ses étapes sont closes : à toi de conclure."
    done(laptop, one, CTO)


def test_a_whole_in_later_comes_back_when_all_is_done(laptop):
    one = whole(laptop, queue="later")
    done(laptop, step(laptop, one), CLIENT)
    assert views(laptop, CTO)["now"] == [one]


def test_a_whole_that_waits_for_something_else_stays_in_later_when_all_is_done(laptop):
    one, elsewhere = whole(laptop), start(laptop, CLIENT, SHIP)["id"]
    last = step(laptop, one)
    assert on(laptop, one, "", CTO, "PATCH", startsAfter=elsewhere).status_code == 200
    done(laptop, last, CLIENT)
    assert views(laptop, CTO)["later"] == [one] and head(laptop, one)["startsAfter"] == elsewhere
    assert head(laptop, one)["messages"][-1]["text"] == "Toutes ses étapes sont closes : à toi de conclure."
    done(laptop, elsewhere, CLIENT)
    assert views(laptop, CTO)["now"] == [one] and head(laptop, one)["startsAfter"] is None


def test_the_relay_gives_the_whole_again_when_a_step_moves(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    mark = laptop.call("GET", "/threads?since=1").json()["seq"]
    assert on(laptop, first, "/read", CLIENT, upTo=first).status_code == 200
    changed = {each["id"]: each for each in laptop.call("GET", f"/threads?since={mark}").json()["threads"]}
    assert changed.keys() == {one, first} and changed[one]["steps"][0]["isToRead"] is False


def test_what_the_carrier_of_the_whole_is_told(laptop):
    one = whole(laptop)
    first, blocking, last = step(laptop, one), step(laptop, one, SHIP, blocking=True), step(laptop, one, SHIP)
    assert on(laptop, first, "/messages", CLIENT, text="une précision").status_code == 201
    assert views(laptop, CTO)["news"] == [first]
    assert on(laptop, first, "/read", upTo=head(laptop, first)["last"]["id"]).status_code == 200
    done(laptop, blocking, SHIP)
    assert views(laptop, CTO)["news"] == [blocking]
    done(laptop, last, SHIP, "abandonnee")
    assert views(laptop, CTO)["news"] == [blocking, last]


def test_a_step_waits_for_another_then_starts(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    second = step(laptop, one, SHIP, startsAfter=first)
    assert views(laptop, SHIP) == {"news": [], "now": [], "later": [second], "waiting": []}
    assert unread(head(laptop, second))[SHIP] == 0
    done(laptop, first, CLIENT)
    found = head(laptop, second)
    assert views(laptop, SHIP)["now"] == [second] and found["startsAfter"] is None
    # Elle arrive comme une neuve : tout y est à lire.
    assert unread(found)[SHIP] == 2 and head(laptop, one)["steps"][1]["isToRead"]
    # Après une étape déjà finie, elle démarre aussitôt.
    third = step(laptop, one, SHIP, startsAfter=first)
    assert views(laptop, SHIP)["now"] == [second, third]


def test_an_abandoned_step_does_not_start_the_next(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    second = step(laptop, one, SHIP, startsAfter=first)
    done(laptop, first, CLIENT, "abandonnee")
    assert views(laptop, SHIP)["later"] == [second] and views(laptop, CTO)["news"] == [one, first]
    assert f"n° {second}" in head(laptop, one)["messages"][-1]["text"] and head(laptop, one)["last"]["why"] == "blocked"
    refused_ = call(laptop, "POST", "/threads", CTO, kind="demande", to={"actor": SHIP}, subject="x", text="x", partOf=one, startsAfter=first)
    assert refused_.status_code == 409
    # Le porteur de l'ensemble la fait démarrer, sans être le manager direct de son porteur.
    assert on(laptop, second, "", CTO, "PATCH", startsAfter=None).status_code == 200
    assert views(laptop, SHIP)["now"] == [second]


def test_its_carrier_may_start_a_waiting_step_early(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    second = step(laptop, one, SHIP, startsAfter=first)
    assert on(laptop, second, "", SHIP, "PATCH", queue="now").json()["startsAfter"] is None
    done(laptop, first, CLIENT)
    assert head(laptop, second)["last"]["channel"] != "etapes"


def test_a_waiting_step_can_be_passed_or_closed(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    second, third = step(laptop, one, CLIENT, startsAfter=first), step(laptop, one, CLIENT, startsAfter=first)
    assert on(laptop, second, "", CLIENT, "PATCH", assignee=SHIP).json()["queue"] == "later"
    done(laptop, third, CLIENT, "abandonnee")
    done(laptop, first, CLIENT)
    assert views(laptop, SHIP)["now"] == [second]


def test_who_adds_a_step(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    # Qui porte une étape en ajoute une sœur, par le numéro de la sienne ; qui n'en porte pas, non.
    sister = step(laptop, first, SHIP, CLIENT)
    assert head(laptop, one)["steps"][1]["id"] == sister
    done(laptop, sister, SHIP)
    outsider = call(laptop, "POST", "/threads", SHIP, kind="demande", to={"actor": SHIP}, subject="x", partOf=one)
    assert outsider.status_code == 403
    # Un manager au-dessus aussi ; le porteur de l'ensemble la suit.
    under = whole(laptop, CLIENT)
    added = step(laptop, under, SHIP, CTO)
    assert unread(head(laptop, added)) == {CLIENT: 0, CTO: 0, SHIP: 1}


def test_a_whole_does_not_close_over_open_steps(laptop):
    one = whole(laptop)
    first = step(laptop, one)
    for status in ("faite", "abandonnee"):
        answer = on(laptop, one, "/close", status=status, result="x")
        assert answer.status_code == 409 and answer.json()["detail"]["ids"] == [first]
    done(laptop, first, CLIENT)
    done(laptop, one, CTO)
    late = call(laptop, "POST", f"/threads/{first}/reopen", CLIENT, text="pas fini")
    assert late.status_code == 409 and "le rouvrir d'abord" in late.text
    assert call(laptop, "POST", "/threads", CTO, kind="demande", to={"actor": SHIP}, subject="x", text="x", partOf=one).status_code == 409


def test_only_one_level_and_no_loop(laptop):
    one, other = whole(laptop), whole(laptop)
    first = step(laptop, one)
    second = step(laptop, one, SHIP, startsAfter=first)

    def patched(number, **fields):
        return on(laptop, number, "", CTO, "PATCH", **fields)
    assert patched(one, partOf=other).status_code == 422
    assert patched(one, partOf=one).status_code == 422
    assert patched(first, startsAfter=second).status_code == 422
    assert patched(first, startsAfter=first).status_code == 422
    assert patched(first, startsAfter=one).status_code == 422
    assert patched(other, startsAfter=first).status_code == 200
    assert patched(first, startsAfter=other).status_code == 422
    assert patched(first, partOf=other, priority="P1").status_code == 422
    # Une question à la personne n'est pas une étape.
    assert call(laptop, "POST", "/threads", CTO, kind="demande", to={"actor": "personne"}, subject="x", text="x", partOf=one).status_code == 422
    assert patched(one, assignee="personne").status_code == 409


def test_an_open_demand_becomes_a_step_and_leaves(laptop):
    one, loose = whole(laptop), start(laptop, CLIENT)["id"]
    assert views(laptop, CTO)["waiting"] == [loose]
    assert on(laptop, loose, "", CTO, "PATCH", partOf=one).json()["partOf"]["id"] == one
    assert views(laptop, CTO)["waiting"] == [] and [each["id"] for each in head(laptop, one)["steps"]] == [loose]
    assert on(laptop, loose, "", CTO, "PATCH", partOf=None).json()["partOf"] is None
    assert views(laptop, CTO)["waiting"] == [loose] and head(laptop, one)["steps"] == []


def test_the_new_carrier_of_a_whole_follows_its_steps(laptop):
    one = whole(laptop)
    first = step(laptop, one, SHIP)
    assert on(laptop, one, "", CTO, "PATCH", assignee=CLIENT).status_code == 200
    assert head(laptop, first)["partOf"]["assignee"] == CLIENT
    done(laptop, first, SHIP, "abandonnee")
    assert first in views(laptop, CLIENT)["news"]


def test_a_late_step_is_said_once(laptop, at, tick):  # noqa: F811
    one = whole(laptop)
    first = step(laptop, one, due=day(1))
    at(1)
    tick()
    assert views(laptop, CTO)["news"] == []
    at(2)
    tick()
    assert views(laptop, CTO)["news"] == [one] and f"n° {first}" in head(laptop, one)["messages"][-1]["text"]
    assert head(laptop, one)["last"]["why"] == "late"
    at(3)
    tick()
    assert len(head(laptop, one)["messages"]) == 2


def test_a_waiting_step_does_not_come_back_for_its_date(laptop, at, tick):  # noqa: F811
    one = whole(laptop)
    second = step(laptop, one, SHIP, startsAfter=step(laptop, one), due=day(5))
    assert head(laptop, second)["returnsOn"] is None
    at(4)
    tick()
    assert views(laptop, SHIP)["later"] == [second]


def test_archiving_a_role_frees_the_steps_of_its_wholes(laptop, app_client):
    one = whole(laptop, CLIENT)
    first = step(laptop, one, SHIP, CLIENT)
    waiting = step(laptop, one, SHIP, CLIENT, startsAfter=first)
    with app_client.app.state.pool.connection() as conn, conn.transaction():
        gestures.give_back(conn, gestures.Speaker(None, "session", "portable", None), [actors.named(conn, CLIENT)["name_key"]], "rôle archivé")
    assert views(laptop, SHIP)["now"] == [first, waiting]
    assert head(laptop, one)["status"] == "abandonnee" and head(laptop, first)["partOf"] is None


def test_the_tools_cut_and_show_a_whole(laptop):
    one = ask(laptop, "task", action="create", subject="Essayer le portail").json()["threads"][0]["id"]
    sent = ask(laptop, "send", to=CLIENT, kind="demande", subject="Préparer l'essai", message="corps", part_of=one)
    assert "Étape n°" in sent.json()["text"] and "Rien à suivre" in sent.json()["text"]
    first = next(each["id"] for each in sent.json()["threads"] if each["partOf"])
    waiting = said(laptop, "send", to=SHIP, kind="demande", subject="Livrer", message="corps", part_of=one, starts_after=first)
    assert f"elle démarrera seule après n° {first}" in waiting
    listed = said(laptop, "task")
    assert "0 étape sur 2 close" in listed and "J'attends" not in listed
    assert f"étape de n° {one} « Essayer le portail » (« yah cto »)" in said(laptop, "task", CLIENT)
    assert "qui montre son résultat" in said(laptop, "task", CLIENT, action="update", id=first, status="completed", result="trois cas prêts")
    shown = said(laptop, "task", action="get", id=one)
    assert f"· n° {first} « Préparer l'essai », « yah client », faite : trois cas prêts" in shown and "« yah ship », à lire" in shown
    assert "à toi maintenant" in said(laptop, "task", SHIP) or "à lire" in said(laptop, "task", SHIP)
    assert "encore ouverte" in refused(laptop, "task", action="update", id=one, status="completed", result="x")


def test_the_task_tool_groups_and_frees(laptop):
    one, two = (ask(laptop, "task", action="create", subject=name).json()["threads"][0]["id"] for name in ("Tout", "Part"))
    assert f"étape de n° {one}" in said(laptop, "task", action="update", id=two, part_of=one)
    assert "demande à part" in said(laptop, "task", action="update", id=two, part_of=0)
    assert "dans un autre update" in refused(laptop, "task", action="update", id=two, part_of=one, priority="P1")


def test_the_person_passes_a_demand_from_its_page(laptop, app_client):
    one = whole(laptop)
    page = get(app_client, f"/demande/{one}")
    assert "Passer à un autre agent" in page
    version = head(laptop, one)["version"]
    given = {"role": SHIP, "version": version}
    assert post(app_client, f"/demande/{one}/passer", **{**given, "role": ""}).status_code == 422
    assert post(app_client, f"/demande/{one}/passer", **{**given, "role": "personne"}).status_code == 422
    assert post(app_client, f"/demande/{one}/passer", **given, text="Vois avec le client").headers["location"] == f"/demande/{one}?ok=passer"
    after = head(laptop, one)
    assert (after["assignee"], after["queue"], after["author"]) == (SHIP, "now", CTO)
    shown = get(app_client, f"/demande/{one}")
    assert "Vois avec le client" in shown and f"portée par <a href=\"/role/{quoted(SHIP)}\"><b>{SHIP}</b></a>" in shown
    # La page d'avant ne la repasse pas à un autre.
    assert post(app_client, f"/demande/{one}/passer", **{**given, "role": CLIENT}).status_code in (409, 412)


def test_the_pages_show_the_steps_and_the_person_adds_one(laptop, app_client):
    one = whole(laptop)
    first = step(laptop, one)
    step(laptop, one, SHIP, startsAfter=first)
    done(laptop, first, CLIENT)
    page = get(app_client, f"/demande/{one}")
    assert "1 étape sur 2 finie" in page and f"résultat de {first}" in page and "pas commencée" in page
    assert f'Étape de <a href="/demande/{one}">' in get(app_client, f"/demande/{first}")
    added = post(app_client, f"/demande/{one}/etape", role=CLIENT, subject="Relire", text="")
    assert added.status_code == 303 and [each["subject"] for each in head(laptop, one)["steps"]][-1] == "Relire"
    assert post(app_client, f"/demande/{one}/etape", role="personne", subject="x").status_code == 422
    assert "2 étapes" not in get(app_client, "/taches") and "1 étape sur 3 finie" in get(app_client, "/taches")
    found = json.loads(get(app_client, f"/api/roles/{quoted(CTO)}"))["now"][0]
    assert [(each["role"], each["tone"], each["said"]) for each in found["steps"]] == [
        (CLIENT, "done", "faite"), (SHIP, "idle", "pas commencée"), (CLIENT, "idle", "pas commencée")]
    assert json.loads(get(app_client, f"/api/roles/{quoted(SHIP)}"))["now"][0]["whole"]["id"] == one


def test_a_task_waits_for_any_demand_or_an_answer_and_comes_back_alone(laptop, app_client):
    asked = start(laptop, "personne", CTO, options=["Oui", "Non"])["id"]
    elsewhere = start(laptop, CLIENT, SHIP)["id"]
    for number, end in ((asked, lambda: on(laptop, asked, "/messages", None, choice=0, upTo=asked, headers={"Yah-Channel": "bandeau"})),
                        (elsewhere, lambda: on(laptop, elsewhere, "/close", SHIP, status="abandonnee", result="plus utile"))):
        mine = whole(laptop)
        answer = said(laptop, "task", CTO, action="update", id=mine, when=f"n° {number}")
        assert f"revient seule après n° {number}" in answer
        assert mine in views(laptop, CTO)["later"]
        assert end().status_code in (200, 201)
        assert mine in views(laptop, CTO)["now"] and head(laptop, mine)["startsAfter"] is None
        last = head(laptop, mine)["messages"][-1]["text"]
        assert f"n° {number}" in last and "Sujet" not in last and head(laptop, mine)["last"]["why"] == "awaited"
        assert "ce qu'elle attendait est clos" in said(laptop, "task", CTO)
        done(laptop, mine, CTO)


def test_what_is_already_closed_holds_nothing(laptop):
    other = whole(laptop)
    done(laptop, other, CTO)
    created = said(laptop, "task", CTO, action="create", subject="Suite", when=str(other))
    assert "en maintenant" in created
    # Celle d'un autre rôle ne se met pas en attente sans être une étape.
    assert call(laptop, "POST", "/threads", CTO, kind="demande", to={"actor": SHIP}, subject="x", text="x", startsAfter=whole(laptop)).status_code == 422


def test_its_deadline_brings_it_back_even_if_it_still_waits(laptop, at, tick):  # noqa: F811
    mine = whole(laptop, due=day(10))
    other = start(laptop, SHIP, CTO)["id"]
    assert on(laptop, mine, "", CTO, "PATCH", startsAfter=other).json()["returnsOn"] == day(7)
    at(7, 9)
    tick()
    assert mine in views(laptop, CTO)["now"] and head(laptop, mine)["startsAfter"] is None

