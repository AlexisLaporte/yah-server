"""Les réglages de la personne : ils changent ce que yah dit aussitôt, gardent leurs versions, et aucune machine ne les écrit."""
import uuid

import pytest
from conftest import ORIGIN
from test_agenda import DAY, at, crew, day, head, mine, tick  # noqa: F401
from test_equipe import as_person
from yah.preferences import Rules


def save(client, version, origin=ORIGIN, **changed):
    rules = {**Rules().model_dump(), **changed}
    fields = {name: "1" if value is True else value for name, value in rules.items() if value is not False}
    return client.post("/reglages", data={**fields, "version": version}, headers={**as_person(), "Origin": origin}, follow_redirects=False)


def test_a_rule_changes_what_yah_says_everywhere(app_client, crew, at, tick):  # noqa: F811
    laptop = crew["portable"]
    p1, far, plain = mine(laptop, priority="P1"), mine(laptop, priority="P2", due=day(5)), mine(laptop)
    assert (p1["urgency"], far["urgency"]) == ("high", "low")
    seq = head(laptop, plain["id"])["seq"]
    assert save(app_client, 0, noticeDays=6, p1Undated="low", restMinutes=45).headers["location"] == "/reglages?ok=1"
    assert (head(laptop, p1["id"])["urgency"], head(laptop, far["id"])["urgency"]) == ("low", "medium")
    # Chaque poste relit les tâches ouvertes : leur couleur a pu changer.
    assert len(laptop.call("GET", f"/threads?since={seq}").json()["threads"]) == 3
    read = laptop.call("GET", "/preferences").json()
    assert uuid.UUID(read.pop("organisationId"))
    assert read == {"version": 1, "rules": {**Rules().model_dump(), "noticeDays": 6, "p1Undated": "low", "restMinutes": 45}, "site": ORIGIN, "turnWakes": False, "organisation": ""}
    assert app_client.get("/api/preferences", headers=as_person()).json()["restMinutes"] == 45
    page = app_client.get("/reglages", headers=as_person()).text
    assert "Urgente (P1), sans date : rouge → <b>aucune</b>" in page and 'name="version" value="1"' in page


def test_the_hour_and_the_days_move_the_reminders(app_client, crew, at, tick):  # noqa: F811
    laptop = crew["portable"]
    one = mine(laptop, queue="later", due=day(10))
    assert one["returnsOn"] == day(7)
    save(app_client, 0, noticeDays=8, morning=11)
    assert head(laptop, one["id"])["returnsOn"] == day(2)
    at(2, hour=10)
    tick()
    assert head(laptop, one["id"])["queue"] == "later"
    at(2, hour=11)
    tick()
    assert head(laptop, one["id"])["queue"] == "now"


def test_what_is_always_red_can_be_turned_off(app_client, crew, at):  # noqa: F811
    due = mine(crew["portable"], due=day(0))
    assert due["urgency"] == "high"
    save(app_client, 0, redDue=False)
    assert head(crew["portable"], due["id"])["urgency"] == "low"


@pytest.mark.parametrize("wrong", [{"noticeDays": "61"}, {"morning": ""}, {"p1Reached": "violet"}, {"screenMinutes": "600"}])
def test_a_value_out_of_bounds_changes_nothing(app_client, crew, wrong):  # noqa: F811
    refused = save(app_client, 0, **wrong)
    assert refused.status_code == 422 and "valeur hors des limites pour «" in refused.text
    assert crew["portable"].call("GET", "/preferences").json()["version"] == 0


def test_only_the_person_writes_on_the_version_she_saw(app_client, crew):  # noqa: F811
    assert save(app_client, 0, origin="https://ailleurs.fr", morning=9).status_code == 403
    assert crew["portable"].call("POST", "/reglages").status_code == 403
    assert crew["portable"].call("GET", "/api/preferences").status_code == 403
    assert save(app_client, 0, morning=9).status_code == 303 and save(app_client, 0, morning=10).status_code == 409
    assert crew["portable"].call("GET", "/preferences").json()["rules"]["morning"] == 9
    # Rien de changé : pas de nouvelle version.
    assert save(app_client, 1, morning=9).status_code == 303 and crew["portable"].call("GET", "/preferences").json()["version"] == 1
