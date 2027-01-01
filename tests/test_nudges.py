"""La relance d'une session au repos avec du travail à faire, et chacune de ses limites ; un rangement qui ne demande rien."""
import psycopg
import pytest
from psycopg.rows import dict_row
from test_agenda import head, mine
from test_preferences import save
from test_sessions import now, session
from test_threads import call, crew, on, start, unread, views  # noqa: F401 (crew : une fixture)

from yah import nudges
from yah.recall import Clock

MINUTE = 60_000


@pytest.fixture
def tick(app_client, crew):  # noqa: F811
    """L'horloge, une fois la relance allumée par la personne."""
    assert save(app_client, 0, nudges=True).status_code == 303
    state = app_client.app.state
    clock = Clock(state.pool, state.marks)
    clock.tick()
    return clock.tick


def publish(machine, *sessions, mod="0.103.0"):
    answer = machine.call("PUT", f"/machines/{machine.name}/sessions", json={"sessions": list(sessions), "mod": mod})
    assert answer.status_code == 200, answer.text


def resting(role="yah cto", minutes=16, **extra):
    return session(role, **{"state": "idle", "stateAt": now() - minutes * MINUTE, **extra})


def nudged(machine, number):
    return [one for one in head(machine, number)["messages"] if (one["detail"] or {}).get("nudge")]


def test_a_resting_session_is_told_once_a_day_of_all_that_is_stopped(crew, tick, database):  # noqa: F811
    laptop = crew["portable"]
    first, second, later = mine(laptop), mine(laptop), mine(laptop, queue="later")
    publish(laptop, resting())
    assert tick() == 2 and tick() == 0
    (said,), (other,) = nudged(laptop, first["id"]), nudged(laptop, second["id"])
    assert (said["kind"], said["author"], said["channel"], said["text"]) == ("rangee", None, "rappel", nudges.TEXT)
    # Une même heure : un seul tour.
    assert said["at"] == other["at"] and nudged(laptop, later["id"]) == []
    seen = head(laptop, first["id"])
    assert unread(seen)["yah cto"] == 1 and seen["last"]["isNudge"] and not later["last"]["isNudge"]
    assert views(laptop, "yah cto")["news"] == []
    assert (seen["version"], seen["changedAt"], seen["queue"]) == (first["version"], first["changedAt"], "now") and seen["seq"] > first["seq"]
    with psycopg.connect(database, row_factory=dict_row) as conn:
        assert nudges.spent(conn) == 1
        conn.execute("UPDATE thread_messages SET at = at - interval '25 hours' WHERE detail ? 'nudge'")
    assert tick() == 2


@pytest.mark.parametrize("state", [{"minutes": 14}, {"state": "working"}, {"state": "waiting"}, {"closed": True}])
def test_a_session_that_is_not_at_rest_is_left_alone(crew, tick, state):  # noqa: F811
    mine(crew["portable"])
    publish(crew["portable"], resting(**state))
    assert tick() == 0


def test_nothing_is_nudged_until_the_person_wants_it(crew, app_client):  # noqa: F811
    mine(crew["portable"])
    publish(crew["portable"], resting())
    state = app_client.app.state
    clock = Clock(state.pool, state.marks)
    clock.tick()
    assert clock.tick() == 0


def test_an_older_mod_is_never_nudged(crew, tick):  # noqa: F811
    laptop = crew["portable"]
    mine(laptop)
    publish(laptop, resting(), mod="0.102.0")
    assert tick() == 0
    publish(laptop, resting(), mod="0.103.0")
    assert tick() == 1


@pytest.mark.parametrize("asked", [{"to": "personne"}, {"to": "yah client", "blocking": True}])
def test_who_waits_for_someone_is_left_alone(crew, tick, asked):  # noqa: F811
    mine(crew["portable"])
    start(crew["portable"], role="yah cto", **asked)
    publish(crew["portable"], resting())
    assert tick() == 0


def test_a_demand_cut_in_steps_elsewhere_is_not_stopped(crew, tick):  # noqa: F811
    laptop = crew["portable"]
    whole = mine(laptop)["id"]
    start(laptop, "yah client", role="yah cto", partOf=whole)
    publish(laptop, resting())
    assert tick() == 0


def test_the_person_cuts_it_with_one_box_and_the_pause_holds_it(crew, tick, app_client):  # noqa: F811
    mine(crew["portable"])
    publish(crew["portable"], resting())
    assert save(app_client, 1, nudges=False).status_code == 303
    assert tick() == 0
    assert save(app_client, 2, nudges=True).status_code == 303
    with app_client.app.state.pool.connection() as conn:
        conn.execute("UPDATE delivery SET paused_at = now(), paused_by = 'essai'")
    assert tick() == 0
    with app_client.app.state.pool.connection() as conn:
        conn.execute("UPDATE delivery SET paused_at = NULL, paused_by = NULL")
    assert tick() == 1


def test_it_never_goes_over_its_pace_nor_its_day(crew, tick, monkeypatch):  # noqa: F811
    laptop = crew["portable"]
    for role in ("yah cto", "yah client", "chief alpha"):
        mine(laptop, role)
    publish(laptop, *(resting(role, minutes) for role, minutes in (("yah cto", 20), ("yah client", 40), ("chief alpha", 30))))
    monkeypatch.setattr(nudges, "PER_PASS", 1)
    monkeypatch.setattr(nudges, "PER_DAY", 2)
    assert [tick(), tick(), tick()] == [1, 1, 0]
    # La plus ancienne d'abord ; la plus récente reste sous le plafond du jour.
    assert unread(head(laptop, views(laptop, "yah client")["now"][0]))["yah client"] == 1
    assert nudged(laptop, views(laptop, "yah cto")["now"][0]) == []


def test_what_a_manager_arranges_asks_nothing_unless_it_is_for_now(crew):  # noqa: F811
    laptop = crew["portable"]
    number = mine(laptop, queue="later")["id"]

    def put(role="chief alpha", **fields):
        return unread(on(laptop, number, role=role, method="PATCH", **fields).json())["yah cto"]
    assert put(priority="P3", reminders=["2099-01-04"]) == 0 and views(laptop, "yah cto")["news"] == []
    assert put(queue="now") == 1 and views(laptop, "yah cto")["news"] == [number]


def test_infos_are_counted_apart(crew):  # noqa: F811
    laptop = crew["portable"]
    assert call(laptop, "POST", "/threads", kind="info", to={"actor": "yah cto"}, subject="S", text="t", role="yah client").status_code == 201
    (counts,) = [one["counts"] for group in laptop.call("GET", "/team").json()["groups"] for one in group["roles"] if one["role"] == "yah cto"]
    assert (counts["news"], counts["infos"]) == (1, 1)


def test_once_closed_what_yah_wrote_says_nothing_more_but_what_others_wrote_does(crew):  # noqa: F811
    laptop = crew["portable"]

    def whole(says=None):
        """Une demande dont les étapes se closent, puis que son porteur clôt sans avoir lu la suite."""
        number = mine(laptop)["id"]
        steps = [start(laptop, "yah client", role="yah cto", partOf=number)["id"] for _ in range(2)]
        for step in steps:
            assert on(laptop, step, "/close", role="yah client", status="faite", result="ok").status_code == 200
        if says:
            assert call(laptop, "POST", f"/threads/{number}/messages", says, text="Attention").status_code < 300
        before = unread(head(laptop, number))["yah cto"]
        assert on(laptop, number, "/close", status="faite", result="ok").status_code == 200
        return before, unread(head(laptop, number))["yah cto"], number in views(laptop, "yah cto")["news"]
    before, after, is_new = whole()
    assert before > 0 and (after, is_new) == (0, False)
    before, after, is_new = whole(says="chief alpha")
    assert before > 1 and (after, is_new) == (1, True)
