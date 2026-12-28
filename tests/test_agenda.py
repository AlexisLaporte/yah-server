"""Quand une demande est à faire : ses colonnes, son urgence, ses rappels, son retour le jour venu, et les pages qui le montrent."""
import datetime
import re
import time

import psycopg
import pytest
from conftest import make_app
from fastapi.testclient import TestClient
from test_boite import as_person as from_page
from test_manage import get
from test_team import role_of
from test_threads import call, crew, on, start, unread, views  # noqa: F401 (crew : une fixture)

from yah import agenda
from yah.recall import Clock

DAY = datetime.date(2027, 3, 10)


@pytest.fixture
def at(monkeypatch):
    """Met l'horloge de yah à ce jour (en écart avec DAY) et cette heure."""
    def put(days=0, hour=10):
        moment = datetime.datetime.combine(DAY + datetime.timedelta(days), datetime.time(hour), agenda.settings.timezone())
        monkeypatch.setattr(agenda, "clock", lambda: moment)
    put()
    return put


@pytest.fixture
def tick(app_client):
    state = app_client.app.state
    clock = Clock(state.pool, state.marks)
    clock.tick()
    return clock.tick


def day(days):
    return str(DAY + datetime.timedelta(days))


def mine(machine, role="yah cto", **fields):
    return start(machine, role, role, text=None, **fields)


def head(machine, number):
    return call(machine, "GET", f"/threads/{number}").json()


def refused(answer, *words, status=422):
    assert answer.status_code == status, answer.text
    assert all(word in answer.text for word in words), answer.text


def test_the_urgency_is_said_by_yah(crew, at):  # noqa: F811
    laptop = crew["portable"]
    said = {name: mine(laptop, **fields)["urgency"] for name, fields in {
        "P1": {"priority": "P1"}, "P1 plus tard": {"priority": "P1", "queue": "later"}, "P1 datée": {"priority": "P1", "queue": "later", "due": day(30)},
        "P2": {"priority": "P2"}, "P2 plus tard": {"priority": "P2", "queue": "later"}, "P3": {"priority": "P3"}, "aucune": {},
        "du jour": {"due": day(0)}, "demain": {"due": day(1)}, "en retard": {"due": day(-4)}}.items()}
    assert [name for name, one in said.items() if one == "high"] == ["P1", "du jour", "en retard"]
    assert [name for name, one in said.items() if one == "medium"] == ["P2"]
    # À faire maintenant, mais son jour n'est pas venu : sans couleur.
    dated = {name: mine(laptop, **fields)["urgency"] for name, fields in {
        "rappel P1": {"priority": "P1", "reminders": [day(2)]}, "rappel P2": {"priority": "P2", "reminders": [day(2)]},
        "loin": {"priority": "P2", "due": day(20)}, "proche": {"priority": "P2", "due": day(3)}}.items()}
    assert dated == {"rappel P1": "low", "rappel P2": "low", "loin": "low", "proche": "medium"}
    # Pas encore rangée, elle compte comme à faire ; bloquante, elle presse partout.
    assert start(laptop, "yah client", priority="P1")["urgency"] == "high" and start(laptop, "yah client", blocking=True)["urgency"] == "high"
    done = mine(laptop, priority="P1")["id"]
    assert on(laptop, done, "/close", status="faite", result="ok").json()["urgency"] == "low"


def test_dates_are_checked(crew, at):  # noqa: F811
    laptop = crew["portable"]
    one = mine(laptop, queue="later", due=day(20), reminders=[day(9), day(5), day(9)])
    assert one["reminders"] == [day(5), day(9)] and one["returnsOn"] == day(5)
    number = one["id"]
    refused(on(laptop, number, method="PATCH", reminders=[day(0)]), "10/03/2027", "8 h", "11/03/2027")
    refused(on(laptop, number, method="PATCH", reminders=[day(21)]), "après l'échéance")
    refused(on(laptop, number, method="PATCH", due=day(8)), "après l'échéance")
    refused(on(laptop, number, method="PATCH", reminders=["demain"]), "AAAA-MM-JJ")
    refused(on(laptop, number, method="PATCH", reminders=[day(n) for n in range(1, 12)]))
    at(hour=7)
    assert on(laptop, number, method="PATCH", reminders=[day(0), day(20)]).json()["reminders"] == [day(0), day(20)]
    at()
    # Sans rappel, elle revient trois jours avant son échéance ; trop près, « plus tard » n'a pas de sens.
    assert on(laptop, number, method="PATCH", reminders=[]).json()["returnsOn"] == day(17)
    near = mine(laptop, due=day(3))["id"]
    refused(on(laptop, near, method="PATCH", queue="later"), "aussitôt")
    assert on(laptop, near, method="PATCH", queue="later", reminders=[day(2)]).json()["returnsOn"] == day(2)
    # Chez un autre, son porteur les pose, ou un manager au-dessus de lui ; jamais sur ce que porte la personne.
    refused(call(laptop, "POST", "/threads", kind="demande", to={"actor": "yah client"}, subject="S", text="t", reminders=[day(3)]), "son porteur")
    given = start(laptop, "yah cto", role="yah client")["id"]
    refused(on(laptop, given, role="yah client", method="PATCH", reminders=[day(3)]), "yah cto", status=403)
    assert unread(on(laptop, given, role="chief alpha", method="PATCH", reminders=[day(3)]).json())["yah cto"] == 2
    assert head(laptop, given)["messages"][-1]["detail"] == {"reminders": [day(3)]}
    assert on(laptop, given, method="PATCH", assignee="personne").json()["reminders"] == []
    # Close, elle n'a plus de rappel.
    assert on(laptop, number, method="PATCH", reminders=[day(4)]).status_code == 200
    closed = on(laptop, number, "/close", status="faite", result="ok").json()
    assert closed["reminders"] == [] and closed["returnsOn"] is None


def test_a_demand_comes_back_on_its_day(crew, at, tick):  # noqa: F811
    laptop = crew["portable"]
    first = mine(laptop)["id"]
    starred = mine(laptop)["id"]
    assert on(laptop, starred, method="PATCH", starred=True).status_code == 200
    reminded = mine(laptop, queue="later", reminders=[day(1), day(2), day(9)])["id"]
    due = mine(laptop, queue="later", due=day(5), priority="P1")["id"]
    undated = mine(laptop, queue="later")["id"]
    outside = mine(laptop, owner="Sacha", reminders=[day(2)], due=day(3))["id"]
    at(1, hour=7)
    assert tick() == 0
    # Le service était arrêté hier : une seule annonce, le rappel à venir reste.
    at(2, hour=8)
    # Trois reviennent ; l'une est aussi relue, son échéance est à trois jours.
    assert tick() == 4 and tick() == 0
    assert views(laptop, "yah cto") == {"news": [reminded, due, outside], "now": [starred, due, reminded, first], "later": [undated], "waiting": [outside]}
    back = head(laptop, reminded)
    assert back["reminders"] == [day(9)] and unread(back)["yah cto"] == 1
    said = back["messages"][-1]
    assert (said["kind"], said["author"], said["channel"], said["detail"]) == ("rangee", None, "rappel", {"queue": "now", "reminder": day(1)})
    assert said["text"] == "Rappel du 11/03 : la demande revient en tête de « maintenant »."
    said = head(laptop, due)["messages"][-1]
    assert said["detail"] == {"queue": "now", "reminder": day(2)} and said["text"].startswith("À rendre le 15/03 :")
    assert "« Sacha » devait avancer" in head(laptop, outside)["messages"][-1]["text"]
    # Remise en « plus tard », elle attend son rappel suivant.
    assert on(laptop, reminded, method="PATCH", queue="later").json()["returnsOn"] == day(9)
    assert tick() == 0


def test_a_due_day_is_read_again_by_every_machine(crew, at, tick):  # noqa: F811
    laptop = crew["portable"]
    one = mine(laptop, due=day(1))
    assert one["urgency"] == "low" and tick() == 0
    at(1, hour=0)
    assert tick() == 1 and tick() == 0
    (read,) = laptop.call("GET", f"/threads?since={one['seq']}").json()["threads"]
    assert read["id"] == one["id"] and read["urgency"] == "high" and read["version"] == one["version"] and read["changedAt"] == one["changedAt"]


def test_a_reached_reminder_brings_the_colour(crew, at, tick):  # noqa: F811
    laptop = crew["portable"]
    one = mine(laptop, priority="P2", due=day(30), reminders=[day(2)])
    at(2)
    assert one["urgency"] == "low" and tick() == 1
    back = head(laptop, one["id"])
    assert (back["reminders"], back["urgency"]) == ([], "medium")
    # Une nouvelle date la remet à plus tard.
    assert on(laptop, one["id"], method="PATCH", reminders=[day(9)]).json()["urgency"] == "low"
    assert on(laptop, one["id"], method="PATCH", reminders=[]).json()["urgency"] == "low"


def test_a_near_due_day_brings_the_colour(crew, at, tick):  # noqa: F811
    one = mine(crew["portable"], priority="P1", due=day(5))
    at(2, hour=0)
    assert one["urgency"] == "low" and tick() == 1
    assert head(crew["portable"], one["id"])["urgency"] == "high"


def test_the_clock_runs_with_the_service(database, app_database, monkeypatch):
    """Sans aucun appel : le service seul ramène la demande."""
    monkeypatch.setattr("yah.recall.PERIOD_S", 0.05)
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO actors (name_key, name, rank, status, version, author_machine) VALUES ('essai', 'essai', 1, 'active', 1, 'essai')")
        conn.execute("""INSERT INTO threads (id, kind, author_key, channel, dest_kind, dest_key, assignee_key, subject, status, queue, rank, reminders)
                        VALUES (1, 'demande', 'essai', 'session', 'actor', 'essai', 'essai', 'S', 'ouverte', 'later', 1, '{2020-01-01}')""")
    with TestClient(make_app(app_database)), psycopg.connect(database, autocommit=True) as conn:
        end = time.monotonic() + 10
        while (found := conn.execute("SELECT queue, reminders FROM threads").fetchone()) != ("now", []) and time.monotonic() < end:
            time.sleep(0.05)
    assert found == ("now", [])


def test_the_clock_survives_a_failure(app_client, monkeypatch, caplog):
    clock = Clock(app_client.app.state.pool, app_client.app.state.marks)
    seen = []

    def broken():
        seen.append(1)
        if len(seen) == 2:
            clock.stopped.set()
        raise RuntimeError("base muette")
    monkeypatch.setattr(clock, "tick", broken)
    monkeypatch.setattr("yah.recall.PERIOD_S", 0)
    clock.run()
    assert len(seen) == 2 and "passage raté" in caplog.text


def test_the_team_says_what_to_do_first(crew, at):  # noqa: F811
    laptop = crew["portable"]

    def urgent(role="yah cto"):
        return role_of(laptop.call("GET", "/team").json(), role)["urgent"]
    assert urgent() == {"count": 0, "first": None}
    mine(laptop, priority="P2")
    mine(laptop, priority="P1", queue="later", due=day(30))
    assert urgent()["count"] == 0
    p1 = mine(laptop, priority="P1", subject="Une P1")["id"]
    assert urgent()["count"] == 1 and urgent()["first"]["id"] == p1 and urgent()["first"]["urgency"] == "high"
    due = mine(laptop, due=day(0))["id"]
    assert urgent() == {"count": 2, "first": {**urgent()["first"], "id": due}}
    blocking = start(laptop, "yah cto", role="chief alpha", blocking=True)["id"]
    assert urgent()["first"]["id"] == blocking and urgent()["count"] == 3
    late = mine(laptop, queue="later")["id"]
    on(laptop, late, method="PATCH", starred=True)
    assert urgent()["first"]["id"] == late


# ---------- Les pages ----------

def cells(page):
    """Les neuf nombres de la matrice, par ligne."""
    found = [int(n) for n in re.findall(r'aria-label="P\d, [^:]+ : (\d+) tâche', page)]
    return [found[i:i + 3] for i in (0, 3, 6)]


def test_the_matrix(app_client, crew, at):  # noqa: F811
    laptop = crew["portable"]
    assert "Aucune tâche ouverte" in get(app_client, "/taches")
    mine(laptop, priority="P1", subject="Livrer <Star>")
    mine(laptop, priority="P1", queue="later", reminders=[day(3)], due=day(9), subject="Accusé de dépôt")
    mine(laptop, priority="P1", queue="later", subject="À trancher ici")
    mine(laptop, priority="P2", subject="Relire")
    start(laptop, "yah client", blocking=True, subject="Le brief")
    mine(laptop, queue="later", due=day(20), subject="Sirene")
    mine(laptop, owner="Sacha", subject="Le devis")
    start(laptop, "personne", subject="On publie ?")
    page = get(app_client, "/taches")
    assert cells(page) == [[1, 1, 1], [1, 0, 0], [1, 1, 0]]
    assert "7 ouvertes" in page and "2 remontent" in page and "chez 2 rôles" in page and "On publie ?" not in page
    assert "Livrer &lt;Star&gt;" in page and "<Star>" not in page
    assert "les 2 tâches sans priorité" in page and "1 attend quelqu'un d'extérieur" in page
    listed = page[page.index('<ul class="items tasks">'):]
    assert "Livrer" in listed and "Relire" not in listed
    assert "rappel 13/03 · échéance 19/03" in get(app_client, "/taches?case=p1-dated")
    assert "revient le 27/03" in get(app_client, "/taches?case=p3-dated")
    rising = get(app_client, "/taches?case=remontent")
    assert "bloque yah cto" in rising[rising.index("Ce qui remonte"):]
    outside = get(app_client, "/taches?case=dehors")
    assert "attend Sacha" in outside[outside.index("Chez quelqu"):]
    assert cells(get(app_client, "/projet/harness")) == cells(page)
    assert 'href="/projet/harness?case=p1-later#demandes"' in get(app_client, "/projet/harness")


def test_the_person_dates_a_demand(app_client, crew, at):  # noqa: F811
    laptop = crew["portable"]
    number = mine(laptop, priority="P1", subject="Accusé")["id"]

    def post(status=303, **fields):
        now = head(laptop, number)
        given = {"version": str(now["version"]), "priority": now["priority"] or "", "due": now["due"] or "", **fields}
        answer = app_client.post(f"/demande/{number}/quand", headers=from_page(), data=given, follow_redirects=False)
        assert answer.status_code == status, answer.text
        return answer.text if status != 303 else head(laptop, number)
    assert "À faire maintenant." in get(app_client, f"/demande/{number}")
    assert "choisis un rappel ou une échéance" in post(422, when="dated")
    one = post(when="dated", due=day(9))
    assert (one["queue"], one["due"], one["returnsOn"], one["urgency"]) == ("later", day(9), day(6), "low")
    page = get(app_client, f"/demande/{number}?ok=quand")
    assert "Enregistré." in page and "Sans rappel, elle revient 3 jours avant" in page and "16/03" in page
    assert post(when="dated", reminder=day(4))["reminders"] == [day(4)]
    assert "Revient en Now le 14/03 vers 8 h." in get(app_client, f"/demande/{number}")
    # L'échéance ramenée avant un rappel l'emporte ; le rappel se retire d'un geste ; rien de changé, rien d'écrit.
    assert post(when="dated", due=day(3), reminder=day(2))["reminders"] == [day(2)]
    before = head(laptop, number)
    assert post(when="dated") == before
    assert "elle reviendrait aussitôt" in post(422, when="dated", drop=day(2))
    assert post(when="now", priority="P2", due="", drop=day(2))["queue"] == "now"
    # « Plus tard » retire ses dates ; une date la rend datée.
    assert post(when="now", due=day(12))["due"] == day(12)
    one = post(when="later")
    assert (one["queue"], one["due"], one["reminders"]) == ("later", None, [])
    assert post(when="later", reminder=day(5))["returnsOn"] == day(5)
    # Le rôle l'apprend, la personne n'entre pas dans le fil.
    assert unread(head(laptop, number))["yah cto"] > 0 and "personne" not in unread(head(laptop, number))
    assert "rappels : 15/03" in get(app_client, f"/demande/{number}")
    assert app_client.post(f"/demande/{number}/quand", headers=from_page("https://ailleurs.test"), data={"when": "now"}).status_code == 403
    assert app_client.post(f"/demande/{number}/quand", headers=from_page(), data={"when": "now", "version": "1", "priority": ""}).status_code == 412


def test_the_star_leads_back_to_the_same_list(app_client, crew):  # noqa: F811
    number = mine(crew["portable"])["id"]

    def back_to(referer):
        answer = app_client.post(f"/demande/{number}/etoile", headers={**from_page(), "Referer": referer}, data={"on": "1"}, follow_redirects=False)
        return answer.headers["location"]
    assert back_to("https://yah.test/taches?case=p3-now") == "/taches?case=p3-now"
    assert back_to("https://yah.test/taches?case=//mal.test") == "/taches"
