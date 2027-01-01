"""Ouvrir une session fermée depuis la page : demandée par la personne seule, prise une fois, par la bonne machine, à temps."""
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from conftest import ORIGIN, assertion, seat
from test_sessions import now, session
from yah.recall import Clock

MOD = "0.106.0"
NEVER_RAN = 'fermé <span class="when">· aucune session depuis deux jours'
HER = {"Cf-Access-Jwt-Assertion": assertion(email="camille@exemple.fr"), "Origin": ORIGIN}


def tell(machine, *sessions, mod=MOD):
    answer = machine.call("PUT", f"/machines/{machine.name}/sessions", json={"sessions": list(sessions), "mod": mod})
    assert answer.status_code == 200, answer.text


def ask(client, role="yah cto", headers=HER):
    return client.post(f"/api/roles/{role}/open", headers=headers)


def waiting(machine):
    return machine.call("GET", f"/machines/{machine.name}/openings").json()["openings"]


def take(machine, number, of=None):
    return machine.call("POST", f"/machines/{of or machine.name}/openings/{number}/take")


def refuse(machine, number, code="memory"):
    return machine.call("POST", f"/machines/{machine.name}/openings/{number}/refuse", json={"code": code})


def shown(client, role="yah cto"):
    found = client.get(f"/api/roles/{role}", headers=HER).json()["role"]
    return {name: found[name] for name in ("canOpen", "cannotOpen", "opening", "startup")}


@pytest.fixture
def closed(machines):
    """« yah cto » a tourné sur les deux machines, en dernier sur « serveur »."""
    seat(machines["serveur"], "harness", "yah cto")
    tell(machines["portable"], session("yah cto", closed=True, closedAt=now() - 1_800_000))
    tell(machines["serveur"], session("yah cto", closed=True, closedAt=now() - 1_200_000, cwd="/data/a <b>"))
    return machines


def test_the_last_machine_takes_it_once(app_client, closed):
    assert shown(app_client)["canOpen"] and shown(app_client)["opening"] is None
    number = ask(app_client).json()["id"]
    assert shown(app_client)["opening"]["state"] == "asked" and not shown(app_client)["canOpen"]
    assert ask(app_client).status_code == 409
    portable, vps = closed["portable"], closed["serveur"]
    assert waiting(portable) == [] and [(one["id"], one["role"]) for one in waiting(vps)] == [(number, "yah cto")]
    assert take(portable, number).status_code == 410 and take(portable, number, of="serveur").status_code == 403
    assert refuse(vps, number).status_code == 410
    assert take(vps, number).json() == {"id": number, "role": "yah cto"}
    assert take(vps, number).status_code == 410 and waiting(vps) == [] and shown(app_client)["opening"]["state"] == "starting"
    tell(vps, session("yah cto"))
    assert shown(app_client) == {"canOpen": False, "cannotOpen": None, "opening": None, "startup": None}
    assert ask(app_client).status_code == 409


def test_two_takes_at_once_open_one(app_client, closed):
    number = ask(app_client).json()["id"]
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(lambda _: take(closed["serveur"], number).status_code, range(6)))
    assert sorted(found) == [200] + [410] * 5


def test_a_refusal_is_a_known_code_and_nothing_else(app_client, closed):
    vps = closed["serveur"]
    number = ask(app_client).json()["id"]
    take(vps, number)
    assert refuse(vps, number, "CLAUDE_CONFIG_DIR=/home/a claude").status_code == 422
    assert vps.call("POST", f"/machines/serveur/openings/{number}/refuse", json={"code": "failed", "text": "x"}).status_code == 422
    assert refuse(closed["portable"], number).status_code == 410
    assert refuse(vps, number, "account").status_code == 204 and refuse(vps, number, "memory").status_code == 410
    assert (shown(app_client)["opening"]["state"], shown(app_client)["opening"]["why"], shown(app_client)["canOpen"]) == ("refused", "account", True)
    assert ask(app_client).status_code == 201


def test_too_late_is_judged_by_yah(app_client, closed, database):
    number = ask(app_client).json()["id"]
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE openings SET asked_at = now() - interval '11 minutes'")
    assert waiting(closed["serveur"]) == [] and take(closed["serveur"], number).status_code == 410
    assert shown(app_client)["opening"]["state"] == "expired" and shown(app_client)["canOpen"]
    number = ask(app_client).json()["id"]
    assert take(closed["serveur"], number).status_code == 200
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE openings SET taken_at = now() - interval '6 minutes' WHERE id = %s", (number,))
    assert refuse(closed["serveur"], number).status_code == 410 and shown(app_client)["opening"]["state"] == "silent"


def test_only_the_person_from_a_page_of_yah(app_client, closed):
    vps = closed["serveur"]
    for headers in ({**HER, "Origin": "https://ailleurs.test"}, {"Cf-Access-Jwt-Assertion": HER["Cf-Access-Jwt-Assertion"]}):
        assert ask(app_client, headers=headers).status_code == 403
    assert ask(app_client, headers=vps.headers("yah cto", Origin=ORIGIN)).status_code in (401, 403)
    assert app_client.get("/machines/serveur/openings", headers=HER).status_code == 401
    assert waiting(vps) == []


def test_what_cannot_be_opened_says_why(app_client, closed, database):
    vps = closed["serveur"]
    assert ask(app_client, "inconnu").status_code == 404
    seat(vps, "harness", "jamais vu")
    assert "aucune machine" in ask(app_client, "jamais vu").json()["detail"]
    tell(vps, session("yah cto", closed=True, closedAt=now()), mod="0.105.0")
    assert "trop ancienne" in ask(app_client).json()["detail"] and "trop ancienne" in shown(app_client)["cannotOpen"]
    one = session("yah cto")
    tell(vps, one)
    tell(vps, {**one, "role": None, "closedAt": now()}, session("yah cto", closed=True, closedAt=now() - 30_000))
    assert "a quitté" in ask(app_client).json()["detail"]
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE session_snapshots SET published_at = now() - interval '1 hour'")
    assert "ne répond pas" in ask(app_client).json()["detail"]


def test_an_archived_role_and_a_pause_open_nothing(app_client, closed, database):
    vps = closed["serveur"]
    number = ask(app_client).json()["id"]
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE delivery SET paused_at = now(), paused_by = 'x'")
    assert waiting(vps) == [] and take(vps, number).status_code == 410 and ask(app_client).status_code == 409
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE delivery SET paused_at = NULL, paused_by = NULL")
        conn.execute("UPDATE actors SET status = 'archived' WHERE name = 'yah cto'")
    assert waiting(vps) == [] and take(vps, number).status_code == 410 and "archivé" in ask(app_client).json()["detail"]


def test_a_reserved_role_opens_on_its_machine_only(app_client, closed, database):
    """Une session de l'autre machine, plus récente, qui se dit de ce rôle ne compte pas."""
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO group_reservations (group_name, machine) VALUES ('harness', 'portable')")
    number = ask(app_client).json()["id"]
    assert waiting(closed["serveur"]) == [] and [one["id"] for one in waiting(closed["portable"])] == [number]


def test_ten_an_hour_for_the_whole_space(app_client, closed, database):
    for _ in range(10):
        number = ask(app_client).json()["id"]
        take(closed["serveur"], number)
        refuse(closed["serveur"], number)
    assert ask(app_client).status_code == 429
    with psycopg.connect(database) as conn:
        assert conn.execute("SELECT count(DISTINCT asked_by) FROM openings").fetchone()[0] == 1


def test_a_session_stopped_at_its_start_is_not_said_closed(app_client, closed):
    vps = closed["serveur"]
    tell(vps, session("yah cto", closed=True, startup="trust", cwd="/home/a"))
    assert shown(app_client)["startup"] == {"machine": "serveur", "reason": "trust", "folder": "/home/a"}
    assert not shown(app_client)["canOpen"] and "attend une réponse" in ask(app_client).json()["detail"]
    tell(vps, session("yah cto", closed=True, startup="screen", cwd="/home/a"))
    assert shown(app_client)["startup"]["folder"] is None
    answer = vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [session("yah cto", closed=True, startup="autre")]})
    assert answer.status_code == 422


def test_the_pages_without_the_application_say_the_same(app_client, closed):
    vps = closed["serveur"]
    pages = ("/projet/harness?voir=equipe", "/role/yah%20cto")
    for path in pages:
        assert 'href="/equipe/yah%20cto">Ouvrir' in app_client.get(path, headers=HER).text
    tell(vps, session("yah cto", closed=True, startup="trust", cwd="/data/a <b>"))
    for path in pages:
        page = app_client.get(path, headers=HER).text
        assert "attend ta réponse sur serveur\u00a0: faire confiance au dossier /data/a &lt;b&gt;\u00a0?" in page and "<b>;" not in page
        assert ">Ouvrir" not in page and "fermé" not in page.replace(NEVER_RAN, "")


def test_an_old_request_is_erased(app_client, closed, database):
    """Au bout de 90 jours, par l'horloge et sous les droits du service ; les autres restent."""
    state = app_client.app.state
    with psycopg.connect(database, autocommit=True) as owner:
        for days in (91, 89):
            owner.execute("INSERT INTO openings (role_key, machine, asked_by, asked_at) VALUES ('yah cto', 'serveur', 'personne', now() - make_interval(days => %s))", (days,))
        Clock(state.pool, state.marks).tick()
        assert owner.execute("SELECT extract(day FROM now() - asked_at)::int FROM openings").fetchall() == [(89,)]
