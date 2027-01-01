"""L'équipe d'un coup : groupes → rôles → sessions ouvertes, leur demande en cours, ce qui attend la
personne, la dernière session fermée à reprendre ; et ce que le mod publie pour rejoindre ou reprendre."""
import datetime

import psycopg

from conftest import actor, assertion, quoted, seat, text
from test_reservations import reserved  # noqa: F401 (fixture)
from test_sessions import now, publish, session
from test_threads import BAND, call, crew, on, start, views  # noqa: F401 (fixture)

from yah import agenda
from yah.ui_demands import rest_said


def card(machine, role, group="harness"):
    seat(machine, group, role)
    assert text(machine, f"/actors/{quoted(role)}/card", f"# {role}").status_code == 200


def role_of(team, name):
    return next(r for g in team["groups"] for r in g["roles"] if r["role"] == name)


def test_team_groups_roles_with_where_they_run_and_what_waits(machines):
    portable, vps = machines["portable"], machines["serveur"]
    card(vps, "yah cto")
    card(vps, "atelier coo", group="atelier")
    card(vps, "yah client")
    old, recent = now() - 60_000, now() - 1_000
    publish(vps, session("yah cto", state="working", cwd="/data/atelier/yah",
                         terminal={"kind": "tmux", "session": "yah cto"}),
            session("atelier coo", closed=True, cwd="/data/missions/atelier", closedAt=old))
    publish(portable, session("atelier coo", closed=True, cwd="/home/a/atelier", closedAt=recent),
            session("yah cto", closed=True, closedAt=recent), session(None, name="sans rôle"),
            session("vieux", closed=True))
    start(vps, "personne", role="yah client")
    team = vps.call("GET", "/team").json()
    # harness d'abord : « yah client » attend la personne ; dans le groupe, le rang.
    assert [g["group"] for g in team["groups"]] == ["harness", "atelier"]
    assert [r["role"] for r in team["groups"][0]["roles"]] == ["chief alpha", "yah cto", "yah client"]
    cto = role_of(team, "yah cto")
    (where,) = cto["open"]
    assert (where["machine"], where["terminal"], where["cwd"]) == ("serveur", {"kind": "tmux", "session": "yah cto"},
                                                                  "/data/atelier/yah")
    assert cto["resume"] is None and cto["card"]
    coo = role_of(team, "atelier coo")
    assert coo["open"] == [] and coo["resume"]["machine"] == "portable"
    assert (coo["resume"]["cwd"], coo["resume"]["closedAt"]) == ("/home/a/atelier", recent)
    assert role_of(team, "yah client")["waitsPerson"] == {"open": 1, "blocking": 0}
    assert [s["name"] for s in team["alone"]["open"]] == ["sans rôle"]
    assert all(r["role"] != "vieux" for g in team["groups"] for r in g["roles"])
    assert {m["machine"] for m in team["machines"]} == {"portable", "serveur"}


def test_an_open_role_without_card_is_shown_in_the_group_its_session_declares(machines):
    publish(machines["serveur"], session("jardin coo", group="jardin"))
    team = machines["serveur"].call("GET", "/team").json()
    found = role_of(team, "jardin coo")
    assert not found["card"] and [g["group"] for g in team["groups"] if found in g["roles"]] == ["jardin"]


def test_terminal_and_cwd_have_a_fixed_form(machines):
    vps = machines["serveur"]
    for bad in ({"terminal": {"kind": "screen", "session": "x"}}, {"terminal": {"kind": "tmux"}},
                {"terminal": {"kind": "kitty", "listen": "unix:/tmp/kitty-1", "window": 0}},
                {"terminal": {"kind": "kitty", "window": 3}}, {"terminal": {"kind": "kitty", "listen": "/tmp/k", "window": 3}},
                {"terminal": {"kind": "kitty", "listen": "unix:", "window": 3}}, {"terminal": {"kind": "tmux", "session": "a\nb"}},
                {"cwd": "relatif"}, {"cwd": "/a\x07"}):
        answer = vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [session("yah cto", **bad)]})
        assert answer.status_code == 422, bad
    publish(vps, session("yah cto", terminal={"kind": "kitty", "listen": "unix:/tmp/kitty-4242", "window": 3}))


def test_a_date_to_come_is_refused(machines):
    answer = machines["serveur"].call("PUT", "/machines/serveur/sessions", json={"sessions": [
        session("atelier coo", closed=True, closedAt=now() + 3_600_000)]})
    assert answer.status_code == 422


def test_a_lost_conversation_stays_the_latest_but_is_not_resumed(machines, app_client):
    portable, vps = machines["portable"], machines["serveur"]
    card(vps, "atelier coo", group="atelier")
    publish(vps, session("atelier coo", closed=True, cwd="/data/atelier", closedAt=now() - 60_000))
    publish(portable, session("atelier coo", closed=True, cwd="/home/a/atelier", resumable=False))
    found = role_of(vps.call("GET", "/team").json(), "atelier coo")["resume"]
    assert (found["machine"], found["resumable"]) == ("portable", False)
    for path in ("/projet/atelier", "/role/atelier%20coo"):
        page = app_client.get(path, headers={"Cf-Access-Jwt-Assertion": assertion(email="camille@exemple.fr", sub="u-1")})
        assert page.status_code == 200 and "claude --resume" not in page.text
    assert "session neuve" in page.text
    publish(portable)
    assert role_of(vps.call("GET", "/team").json(), "atelier coo")["resume"]["resumable"] is True


def test_an_impostor_of_a_reserved_role_is_neither_shown_nor_resumable(reserved):
    portable, vps = reserved["portable"], reserved["serveur"]
    publish(portable, session("infra coffre", group="infra-coffre"), session("infra coffre", closed=True, cwd="/tmp/x"))
    found = role_of(vps.call("GET", "/team").json(), "infra coffre")
    assert found["open"] == [] and found["resume"] is None


def test_team_needs_a_machine_token(app_client):
    assert app_client.get("/team").status_code == 401


def test_roles_follow_their_rank_and_archived_ones_leave_the_team(machines):
    laptop, vps = machines["portable"], machines["serveur"]
    for role in ("yah cto", "yah client"):
        card(vps, role)
    publish(vps, session("yah client", state="working"), session("inconnu", group="harness", state="working"))

    def harness():
        return next(g for g in vps.call("GET", "/team").json()["groups"] if g["group"] == "harness")
    # Le rang, ouvert ou fermé ; un rôle que yah ne connaît pas vient après.
    assert [r["role"] for r in harness()["roles"]] == ["chief alpha", "yah cto", "yah client", "inconnu"]
    ranks = [r["rank"] for r in harness()["roles"]]
    assert ranks[:3] == sorted(ranks[:3]) and ranks[3] is None
    # Le centre range sur la version que /team lui donne.
    client = role_of(vps.call("GET", "/team").json(), "yah client")
    moved = laptop.call("PUT", "/actors/yah%20client", headers={"Yah-Surface": "centre", "If-Match": f'"{client["version"]}"'},
                        json={"group": "harness", "manager": "chief alpha", "status": "active", "after": None})
    assert moved.status_code == 200
    assert harness()["roles"][0]["role"] == "yah client"
    start(vps, "personne", role="yah cto", blocking=True)
    assert actor(vps, "yah cto", status="archived").status_code == 200
    publish(vps, session("yah cto"))
    team = vps.call("GET", "/team").json()
    assert all(r["role"] != "yah cto" for g in team["groups"] for r in g["roles"])
    # Sa session et sa question ne disparaissent pas : elles se montrent sans rôle.
    assert [s["role"] for s in team["alone"]["open"]] == ["yah cto"]
    assert team["alone"]["waitsPerson"] == {"open": 1, "blocking": 1}


def test_the_team_counts_the_threads_of_each_role(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    empty = {"now": None, "urgent": {"count": 0, "first": None}, "counts": {"news": 0, "infos": 0, "now": 0, "later": 0, "waiting": 0}, "waitsPerson": {"open": 0, "blocking": 0}}

    def counted(role):
        return {k: v for k, v in role_of(vps.call("GET", "/team").json(), role).items() if k in empty}
    assert counted("yah client") == empty
    first = start(laptop, "yah client", role="yah client", text=None, subject="La première")["id"]
    second = start(laptop, "yah client", role="yah client", text=None, subject="La seconde")["id"]
    start(laptop, "yah client", role="yah client", text=None, queue="later")
    start(laptop, "yah client", role="yah client", text=None, owner="Sacha")
    asked = start(laptop, "yah client", subject="Du manager")["id"]
    start(laptop, "personne", role="yah client")
    start(laptop, "personne", role="yah client", blocking=True)
    told = start(laptop, "yah client", kind="info")["id"]
    changed = counted("yah client")["now"]["changedAt"]
    nothing = empty["urgent"]
    assert counted("yah client") == {"now": {"id": first, "subject": "La première", "starred": False, "priority": None,
                                             "blocking": False, "due": None, "urgency": "low", "changedAt": changed}, "urgent": nothing, "waitsPerson": {"open": 2, "blocking": 1},
                                     "counts": {"news": 1, "infos": 1, "now": 3, "later": 1, "waiting": 3}}
    # Les mêmes comptes que ses vues ; ranger change la demande en cours.
    assert {k: len(v) for k, v in views(laptop, "yah client").items()} == {k: n for k, n in counted("yah client")["counts"].items() if k != "infos"}
    assert views(laptop, "yah client")["news"] == [told] and views(laptop, "yah client")["now"] == [first, second, asked]
    # Une demande jamais lue n'est pas en cours, même seule dans la liste.
    arrived = start(laptop, "yah cto", role="chief beta")["id"]
    assert (counted("yah cto")["now"], counted("yah cto")["counts"]["now"]) == (None, 1)
    mine = start(laptop, "yah cto", role="yah cto", text=None)["id"]
    assert counted("yah cto")["now"]["id"] == mine and views(laptop, "yah cto")["now"] == [arrived, mine]
    call(laptop, "POST", f"/threads/{arrived}/read", "yah cto", upTo=arrived)
    assert counted("yah cto")["now"]["id"] == arrived
    on(laptop, second, role="yah client", method="PATCH", after=None)
    assert counted("yah client")["now"]["id"] == second and counted("yah cto")["counts"]["waiting"] == 1


def test_a_role_at_rest_with_work_in_hand_is_stalled(crew, database):
    laptop, vps = crew["portable"], crew["serveur"]

    def stalled(**state):
        publish(vps, session("yah client", **state))
        return role_of(vps.call("GET", "/team").json(), "yah client")["stalledSince"]
    long_ago, just_now = now() - 25 * 60_000, now() - 60_000
    assert stalled(state="idle", stateAt=long_ago) is None  # rien en cours
    number = start(laptop, "yah client", role="yah client", text=None)["id"]
    assert stalled(state="idle", stateAt=long_ago) == long_ago
    assert stalled(state="waiting", waiting="reply", stateAt=long_ago) == long_ago
    assert stalled(state="idle", stateAt=just_now) is None and stalled(state="working", stateAt=long_ago) is None
    assert stalled(state="waiting", waiting="question", stateAt=long_ago) is None
    # Arrêté sur une demande à la personne : c'est elle qu'il attend.
    asked = start(laptop, "personne", role="yah client")["id"]
    assert stalled(state="idle", stateAt=long_ago) is None
    on(laptop, asked, "/close", role="yah client", status="abandonnee", result="Plus utile")
    # Ou sur une demande qui le bloque, chez un autre rôle.
    held = start(laptop, "yah cto", role="yah client", blocking=True)["id"]
    assert stalled(state="idle", stateAt=long_ago) is None
    on(laptop, held, "/close", role="yah client", status="abandonnee", result="Plus utile")
    assert stalled(state="idle", stateAt=long_ago) == long_ago
    # Au repos, mais elle reprendra seule : un travail de fond récent, un réveil à venir ou tout juste passé.
    for awaits, said in (({"kind": "work", "since": long_ago}, None), ({"kind": "work", "since": now() - 7 * 3600_000}, long_ago),
                         ({"kind": "wakeup", "since": long_ago, "until": now() + 60_000}, None), ({"kind": "wakeup", "since": long_ago, "until": now() - 60_000}, None),
                         ({"kind": "wakeup", "since": long_ago, "until": now() - 10 * 60_000}, long_ago), (None, long_ago)):
        assert stalled(state="idle", stateAt=long_ago, awaits=awaits) == said, awaits
    # Une machine muette ne dit plus ce que font ses sessions.
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE session_snapshots SET published_at = now() - interval '1 day'")
    assert role_of(vps.call("GET", "/team").json(), "yah client")["stalledSince"] is None
    # Fermée : depuis sa fermeture.
    assert stalled(closed=True, closedAt=long_ago) == long_ago
    on(laptop, number, role="yah client", method="PATCH", queue="later")
    assert stalled(closed=True, closedAt=long_ago) is None


def test_a_role_says_whom_it_waits_for(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    long_ago = now() - 25 * 60_000

    def seen(**state):
        publish(vps, session("yah client", **state))
        return role_of(vps.call("GET", "/team").json(), "yah client")
    start(laptop, "yah client", role="yah client", text=None)
    alone = seen(state="idle", stateAt=long_ago)
    assert alone["waitsOn"] == [] and rest_said(alone) == "au repos depuis 25 min"
    # La personne n'y est pas : ce qu'elle doit se dit autrement.
    asked = start(laptop, "personne", role="yah client")["id"]
    assert seen(state="idle", stateAt=long_ago)["waitsOn"] == [] and rest_said(seen(state="idle", stateAt=long_ago)) == ""
    on(laptop, asked, "/close", role="yah client", status="abandonnee", result="Plus utile")
    start(laptop, "yah client", role="yah client", text=None, owner="Sacha <b>")
    assert rest_said(seen(state="idle", stateAt=long_ago)) == "au repos depuis 25 min · attend Sacha &lt;b&gt;"
    held = start(laptop, "yah cto", role="yah client", blocking=True)["id"]
    found = seen(state="idle", stateAt=long_ago)
    assert found["waitsOn"] == ["yah cto", "Sacha <b>"] and rest_said(found) == "attend yah cto, Sacha &lt;b&gt;"
    assert rest_said(seen(state="working", stateAt=long_ago)) == ""
    on(laptop, held, "/close", role="yah client", status="abandonnee", result="Plus utile")
    assert rest_said(seen(closed=True, closedAt=long_ago)) == "session fermée depuis 25 min · attend Sacha &lt;b&gt;"


def test_where_a_session_is_shown(machines):
    vps = machines["serveur"]
    card(vps, "yah cto")
    publish(vps, session("yah cto", renders=["portable", "?"]))
    assert role_of(vps.call("GET", "/team").json(), "yah cto")["open"][0]["renders"] == ["portable", "?"]
    for bad in (["a b"], ["portable", "portable"], "portable", [f"m{i}" for i in range(9)]):
        answer = vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [session("yah cto", renders=bad)]})
        assert answer.status_code == 422, bad


def test_the_mod_version_of_each_machine_and_session(machines):
    vps, laptop = machines["serveur"], machines["portable"]
    published = vps.call("PUT", "/machines/serveur/sessions",
                         json={"sessions": [session("yah cto", mod="0.66.1")], "mod": "0.67.0"})
    assert published.status_code == 200, published.text
    publish(laptop, session("chief alpha"))
    by_machine = {m["machine"]: m for m in vps.call("GET", "/sessions").json()["machines"]}
    assert by_machine["serveur"]["mod"] == "0.67.0" and by_machine["portable"]["mod"] is None
    assert by_machine["serveur"]["sessions"][0]["mod"] == "0.66.1"
    team = vps.call("GET", "/team").json()
    assert {m["machine"]: m["mod"] for m in team["machines"]} == {"portable": None, "serveur": "0.67.0"}
    for bad in ("0.67", "0.67.0-beta", "١.٢.٣", "12345.0.0"):
        assert vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [], "mod": bad}).status_code == 422, bad


def test_since_when_a_session_is_in_its_state(machines):
    vps = machines["serveur"]
    since = now() - 12 * 60_000
    assert vps.call("PUT", "/machines/serveur/sessions",
                    json={"sessions": [session("yah cto", stateAt=since)]}).status_code == 200
    assert vps.call("GET", "/sessions").json()["machines"][0]["sessions"][0]["stateAt"] == since
    (opened,) = [s for g in vps.call("GET", "/team").json()["groups"] for r in g["roles"] for s in r["open"]]
    assert opened["stateAt"] == since
    later = now() + 3_600_000
    assert vps.call("PUT", "/machines/serveur/sessions",
                    json={"sessions": [session("yah cto", stateAt=later)]}).status_code == 422


def test_a_role_says_its_state_and_since_when(machines):
    portable = machines["portable"]
    card(portable, "yah cto")

    def told(*sessions):
        publish(portable, *sessions)
        one = role_of(portable.call("GET", "/team").json(), "yah cto")
        return one["state"], one["since"]
    assert told() == ("closed", None)
    assert told(session("yah cto", state="working", stateAt=1000)) == ("working", 1000)
    # Un tour fini que personne n'a relancé n'attend rien.
    assert told(session("yah cto", state="waiting", waiting="reply", stateAt=2000)) == ("idle", 2000)
    gone = session("yah cto", closed=True)
    assert told(gone) == ("closed", gone["closedAt"])


def test_what_the_person_put_off_does_not_wait_for_her(crew):
    """Une demande remise à plus tard ne fait pas dire au rôle qu'il attend une réponse."""
    laptop = crew["portable"]

    def role():
        return role_of(laptop.call("GET", "/team").json(), "yah client")
    asked = start(laptop, "personne", role="yah client", blocking=True)["id"]
    assert role()["waitsPerson"] == {"open": 1, "blocking": 1}
    until = (agenda.today() + datetime.timedelta(days=9)).isoformat()
    assert on(laptop, asked, "/put-off", None, headers=BAND, upTo=asked, until=until).status_code == 200
    assert role()["waitsPerson"] == {"open": 0, "blocking": 0}
    kept = on(laptop, asked, "/put-off", None, headers=BAND, upTo=asked, until=None)
    assert kept.status_code == 200 and role()["waitsPerson"] == {"open": 1, "blocking": 1}
