"""Les fils : ouvrir, écrire, ranger, passer, clore, rouvrir, lire ; qui peut quoi ; les quatre vues."""
import json
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from yah import idempotency
from yah.recall import Clock

from conftest import actor, make_app, quoted, seat, sid

BAND = {"Yah-Channel": "bandeau"}
INVITE = {"Yah-Channel": "invite"}


@pytest.fixture
def crew(machines):
    """chief alpha › yah cto › yah client, et chief beta."""
    laptop = machines["portable"]
    seat(laptop, "harness", "yah cto", "chief beta")
    assert actor(laptop, "yah client", group="harness", manager="yah cto").status_code == 200
    return machines


def call(machine, method, path, role="yah cto", headers=None, session=None, **body):
    """La session a l'identifiant de son rôle sur sa machine : stable d'un appel à l'autre."""
    who = session or str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{machine.name}/{role}"))
    return machine.call(method, path, role=role and quoted(role), session=who, headers=headers,
                        **({"json": body} if method != "GET" else {}))


def start(machine, to, role="yah cto", kind="demande", text="corps", headers=None, **fields):
    to = to if isinstance(to, dict) else {"actor": to}
    body = {"kind": kind, "to": to, "subject": "Sujet", **({"text": text} if text else {}), **fields}
    answer = call(machine, "POST", "/threads", role, headers, **body)
    assert answer.status_code == 201, answer.text
    return answer.json()


def on(machine, thread, path="", role="yah cto", method="POST", headers=None, version=None, **body):
    """Un geste sur la version en vigueur du fil, ou celle qui est dite."""
    if version is None:
        version = next(one["version"] for one in relay(machine) if one["id"] == thread)
    return call(machine, method, f"/threads/{thread}{path}", role, {"If-Match": f'"{version}"', **(headers or {})}, **body)


def relay(machine, since=1):
    answer = machine.call("GET", f"/threads?since={since}&limit=500")
    return [] if answer.status_code == 304 else answer.json()["threads"]


def views(machine, name):
    found = machine.call("GET", f"/actors/{quoted(name)}/views").json()
    return {view: [one["id"] for one in found[view]] for view in ("news", "now", "later", "waiting")}


def unread(thread):
    return {one["actor"]: one["unread"] for one in thread["readers"]}


def test_nothing_to_read_at_first(crew):
    laptop = crew["portable"]
    assert laptop.call("GET", "/threads").status_code == 304
    assert views(laptop, "yah cto") == {"news": [], "now": [], "later": [], "waiting": []}


def test_a_demand_goes_from_its_arrival_to_done_and_back_to_its_author(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    asked = start(laptop, "Yah Client", priority="P1", due="2026-12-24", ref="https://github.com/x/y/issues/1", blocking=True)
    number = asked["id"]
    assert (asked["author"], asked["to"], asked["assignee"], asked["status"], asked["queue"]) == \
        ("yah cto", {"actor": "yah client"}, "yah client", "ouverte", "now")
    assert (asked["priority"], asked["due"], asked["blocking"], asked["last"]["id"]) == ("P1", "2026-12-24", True, number)
    # Elle entre dans la liste de son porteur, à un seul endroit, lue ou non.
    assert views(vps, "yah client") == {"news": [], "now": [number], "later": [], "waiting": []} and views(vps, "yah cto")["waiting"] == [number]
    seen = call(vps, "POST", f"/threads/{number}/read", "yah client", upTo=number).json()
    assert unread(seen) == {"yah client": 0, "yah cto": 0}
    ranked = on(vps, number, role="yah client", method="PATCH", queue="now")
    assert ranked.status_code == 200 and ranked.json()["version"] == 2
    assert views(vps, "yah client") == {"news": [], "now": [number], "later": [], "waiting": []}
    # Un message de l'auteur la remontre en nouvelles sans la sortir de sa file, ni changer sa version.
    more = call(laptop, "POST", f"/threads/{number}/messages", text="une précision").json()
    assert more["version"] == 2 and unread(more) == {"yah client": 1, "yah cto": 0}
    assert (views(vps, "yah client")["news"], views(vps, "yah client")["now"]) == ([number], [number])
    # Seul le porteur (ou un manager au-dessus) la clôt ; l'auteur, à l'inverse, ne peut que la retirer.
    assert on(vps, number, "/close", "chief beta", status="faite", result="x").status_code == 403
    assert on(vps, number, "/close", "yah client", version=1, status="faite", result="x").status_code == 412
    assert on(vps, number, "/close", "yah client", status="faite", result="").status_code == 422
    done = on(vps, number, "/close", "yah client", status="faite", result="Livré en abc123").json()
    assert (done["status"], done["queue"], unread(done)["yah cto"]) == ("faite", None, 1) and done["closedAt"]
    assert views(vps, "yah cto") == {"news": [number], "now": [], "later": [], "waiting": []}
    assert call(laptop, "POST", f"/threads/{number}/messages", text="encore").status_code == 409
    again = call(laptop, "POST", f"/threads/{number}/reopen", text="Il manque le test").json()
    assert (again["status"], again["closedAt"], again["last"]["kind"]) == ("ouverte", None, "rouverte")
    # Rouverte, elle revient dans la liste ; déjà lue une fois, son nouveau message se voit aussi en nouvelles.
    assert (again["queue"], views(vps, "yah client")["news"], views(vps, "yah client")["now"]) == ("now", [number], [number])


def test_an_arriving_demand_takes_its_place(crew):
    laptop = crew["portable"]

    def arrives(role="chief beta", **fields):
        return start(laptop, "yah client", role=role, **fields)["id"]

    def queue():
        return views(laptop, "yah client")["now"]
    # Rien n'est en cours tant que rien n'est lu : une P1 passe devant.
    plain, pressing = arrives(), arrives(priority="P1")
    assert queue() == [pressing, plain]
    # La demande en cours garde la tête ; les pressantes la suivent, dans leur ordre d'arrivée ; les autres au bout.
    assert call(laptop, "POST", f"/threads/{pressing}/read", "yah client", upTo=pressing).status_code == 200
    blocking, second, last = arrives(blocking=True), arrives(priority="P1"), arrives(priority="P2")
    assert queue() == [pressing, blocking, second, plain, last]
    # Ce à quoi la personne tient reste devant une P1.
    assert on(laptop, last, role="yah client", method="PATCH", starred=True).status_code == 200
    third = arrives(priority="P1")
    assert queue() == [last, pressing, blocking, second, third, plain]
    # Passée ou rouverte, une demande arrive de la même façon.
    passed = start(laptop, "yah cto", role="chief beta", priority="P1")["id"]
    assert on(laptop, passed, method="PATCH", assignee="yah client").json()["queue"] == "now"
    assert queue() == [last, pressing, blocking, second, third, passed, plain]
    on(laptop, plain, "/close", "yah client", status="faite", result="x")
    assert call(laptop, "POST", f"/threads/{plain}/reopen", "chief beta", text="Encore").json()["queue"] == "now"
    assert queue()[-1] == plain
    # Une demande jamais lue, même passée en tête, ne prend pas la place de celle qui est en cours.
    assert on(laptop, last, role="yah client", method="PATCH", queue="later").status_code == 409
    fresh = start(laptop, "chief beta", role="yah cto")["id"]
    doing = start(laptop, "chief beta", role="chief beta", text=None)["id"]
    urgent = start(laptop, "chief beta", role="yah cto", priority="P1")["id"]
    assert views(laptop, "chief beta")["now"] == [fresh, doing, urgent]
    # La personne n'a pas de files.
    assert start(laptop, "personne", priority="P1")["queue"] is None


def test_the_unsorted_demands_enter_the_list_without_a_word(crew, database, app_database):
    laptop = crew["portable"]
    own = [start(laptop, "yah client", role="yah client", text=None, queue="now")["id"] for _ in range(2)]
    plain, pressing, alone = start(laptop, "yah client")["id"], start(laptop, "yah client", priority="P1")["id"], start(laptop, "chief beta")["id"]
    asked, outside = start(laptop, "personne")["id"], start(laptop, "yah cto", text=None, owner="Sacha")["id"]
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute("UPDATE threads SET queue = NULL, rank = NULL WHERE id = ANY(%s)", ([plain, pressing, alone],))
        written = conn.execute("SELECT count(*) FROM thread_messages").fetchone()
        # Le service les prend en démarrant.
        with TestClient(make_app(app_database)):
            pass
        assert conn.execute("SELECT count(*) FROM thread_messages").fetchone() == written
        assert conn.execute("SELECT id FROM threads WHERE queue IS NULL ORDER BY id").fetchall() == [(asked,), (outside,)]
    assert views(laptop, "yah client")["now"] == [own[0], pressing, own[1], plain] and views(laptop, "chief beta")["now"] == [alone]


def test_what_the_person_cares_for_goes_first_and_stays(crew):
    laptop = crew["portable"]
    a, b, c = (start(laptop, "yah client", role="yah client", text=None, queue="now")["id"] for _ in range(3))
    later = start(laptop, "yah client", role="yah client", text=None, queue="later")["id"]
    news = start(laptop, "yah client", role="chief beta")["id"]

    def star(number, role="yah client", **body):
        return on(laptop, number, role=role, method="PATCH", **{"starred": True, **body})

    def queue():
        return views(laptop, "yah client")["now"]
    # Elle garde son rang d'avant, mais passe devant ; de « plus tard », elle vient en « maintenant ».
    assert star(c).json()["starred"] and queue() == [c, a, b, news]
    assert star(later).status_code == star(news, role="yah cto").status_code == 200
    assert queue() == [c, later, news, a, b] and views(laptop, "yah client")["later"] == []
    # Ranger une autre en tête la met après elles ; elles se rangent entre elles.
    assert on(laptop, b, role="yah client", method="PATCH", after=None).status_code == 200
    assert queue() == [c, later, news, b, a]
    on(laptop, b, role="yah client", method="PATCH", after=c)
    on(laptop, a, role="yah client", method="PATCH", after=c)
    on(laptop, news, role="yah client", method="PATCH", after=None)
    assert queue() == [news, c, later, a, b]
    # Une session ne la range pas en « plus tard », ne retire pas l'étoile, et ne marque pas celle d'un autre.
    assert on(laptop, c, role="yah client", method="PATCH", queue="later").status_code == 409
    assert star(c, starred=False).status_code == 403 and star(c, starred=None).status_code == 422
    assert star(a, priority="P1").status_code == 422 and star(a, role="chief beta").status_code == 403
    # Ni à la sienne chez un autre : il passerait devant sans que le porteur puisse la ranger.
    pushy = start(laptop, "yah client", role="chief beta")["id"]
    assert star(pushy, role="chief beta").status_code == 403
    assert star(start(laptop, "personne", role="yah client")["id"]).status_code == 422
    # Close, elle dit encore qu'elle y tenait.
    done = on(laptop, c, "/close", "yah client", status="faite", result="Fini").json()
    assert done["starred"] and queue() == [news, later, a, b, pushy] and star(done["id"]).status_code == 409


def test_only_the_carrier_closes_and_the_author_withdraws(crew):
    laptop = crew["portable"]
    # Du manager à son rôle : l'auteur est au-dessus du porteur, il peut donc clore à sa place.
    down = start(laptop, "yah client")["id"]
    assert on(laptop, down, "/close", "yah cto", status="faite", result="fait à sa place").status_code == 200
    side = start(laptop, "chief beta")["id"]
    refused = on(laptop, side, "/close", "yah cto", status="faite", result="x")
    assert refused.status_code == 403 and "chief beta" in refused.json()["detail"]
    assert on(laptop, side, "/close", "yah client", status="abandonnee", result="x").status_code == 403
    gone = on(laptop, side, "/close", "yah cto", status="abandonnee", result="Plus utile").json()
    assert (gone["status"], unread(gone)["chief beta"]) == ("abandonnee", 2)


def test_queues_keep_their_order(crew, database):
    laptop = crew["portable"]
    a, b, c = (start(laptop, "yah cto", text=None, queue="now")["id"] for _ in range(3))
    assert views(laptop, "yah cto")["now"] == [a, b, c] and views(laptop, "yah cto")["news"] == []
    on(laptop, c, method="PATCH", after=None)
    on(laptop, a, method="PATCH", after=b)
    assert views(laptop, "yah cto")["now"] == [c, b, a]
    on(laptop, b, method="PATCH", queue="later")
    first = start(laptop, "yah cto", text=None, queue="later", after=None)["id"]
    assert (views(laptop, "yah cto")["now"], views(laptop, "yah cto")["later"]) == ([c, a], [first, b])
    assert on(laptop, a, method="PATCH", after=b).status_code == 422
    # Plus d'écart entre deux rangs : la file est renumérotée, et chaque fil touché prend un nouveau repère.
    with psycopg.connect(database) as conn:
        conn.execute("UPDATE threads SET rank = CASE id WHEN %s THEN 1 ELSE 2 END WHERE queue = 'now'", (c,))
    before = max(one["seq"] for one in relay(laptop))
    on(laptop, first, method="PATCH", queue="now", after=c)
    assert views(laptop, "yah cto")["now"] == [c, first, a]
    assert {one["id"] for one in relay(laptop, before)} == {c, first, a}
    assert on(laptop, a, method="PATCH", queue=None).status_code == 422
    assert on(laptop, a, method="PATCH").status_code == 422


def test_a_manager_acts_for_the_roles_under_it(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    number = start(vps, "yah client", role="chief beta")["id"]
    assert on(laptop, number, role="chief beta", method="PATCH", queue="now").status_code == 403
    # Le rangement d'un manager se voit chez le porteur, pas chez l'auteur.
    ranked = on(laptop, number, role="chief alpha", method="PATCH", queue="later").json()
    assert unread(ranked)["yah client"] == 1 and unread(ranked)["chief beta"] == 0 and ranked["last"]["kind"] == "rangee"
    assert views(laptop, "yah client") == {"news": [], "now": [], "later": [number], "waiting": []}
    passed = on(laptop, number, role="yah cto", method="PATCH", assignee="yah cto").json()
    assert (passed["assignee"], passed["queue"], passed["last"]["kind"]) == ("yah cto", "now", "passee")
    assert views(laptop, "yah cto")["now"] == [number] and views(laptop, "yah client")["now"] == []
    assert on(laptop, number, method="PATCH", assignee="yah client", queue="now").status_code == 422
    assert on(laptop, number, method="PATCH", assignee="inconnu").status_code == 404
    # Seul l'auteur dit qu'il est bloqué ; il change aussi la priorité.
    assert on(laptop, number, method="PATCH", blocking=True).status_code == 403
    assert on(vps, number, role="chief beta", method="PATCH", blocking=True, priority="P1").json()["blocking"] is True
    assert on(vps, number, role="chief beta", method="PATCH", queue="now").status_code == 403
    (whole,) = call(laptop, "GET", f"/threads?ids={number}").json()["threads"]
    assert [one["kind"] for one in whole["messages"]] == ["message", "rangee", "passee"]
    assert whole["messages"][2]["detail"] == {"from": "yah client", "to": "yah cto"}


def test_a_group_demand_goes_to_its_manager_and_an_info_to_its_roles(crew):
    laptop = crew["portable"]
    seat(laptop, "atelier", "atelier dev", boss="atelier coo")
    asked = start(laptop, {"group": "atelier"})
    assert (asked["to"], asked["assignee"]) == ({"group": "atelier"}, "atelier coo")
    assert call(laptop, "POST", "/threads", "atelier coo", kind="demande", to={"group": "atelier"}, subject="x",
                text="y").status_code == 422
    told = start(laptop, {"group": "harness"}, kind="info")
    assert unread(told) == {"chief alpha": 1, "chief beta": 1, "yah client": 1, "yah cto": 0}
    assert (told["status"], told["assignee"]) == (None, None)
    everyone = start(laptop, {"all": True}, kind="info")
    assert unread(everyone)["personne"] == 1 and unread(everyone)["atelier dev"] == 1
    # On ne répond pas à tous : un fil à l'auteur.
    assert call(laptop, "POST", f"/threads/{told['id']}/messages", "chief beta", text="reçu").status_code == 409
    assert call(laptop, "POST", f"/threads/{told['id']}/messages", text="suite").status_code == 201
    assert on(laptop, told["id"], "/close", status="faite", result="x").status_code == 409
    assert call(laptop, "POST", "/threads", kind="demande", to={"all": True}, subject="x", text="y").status_code == 422
    assert call(laptop, "POST", "/threads", kind="info", to={"group": "absent"}, subject="x", text="y").status_code == 404


def test_only_the_person_settles_what_she_carries(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    asked = start(vps, "personne", options=["Oui", "Non"], about="mise-en-ligne", blocking=True)
    number = asked["id"]
    twice = call(vps, "POST", "/threads", kind="demande", to={"actor": "personne"}, subject="x", text="y", about="mise-en-ligne")
    assert twice.status_code == 409 and twice.json()["detail"]["id"] == number
    # Ni la session qui demande, ni un manager, ni ce qu'on tape à l'invite, ni le bandeau d'une autre machine.
    for role in ("yah cto", "chief alpha"):
        assert on(vps, number, "/close", role, status="faite", result="oui").status_code == 403
        assert call(vps, "POST", f"/threads/{number}/messages", role, choice=0).status_code == 403
        assert on(vps, number, role=role, method="PATCH", assignee="chief beta").status_code == 403
    assert call(vps, "POST", f"/threads/{number}/messages", headers=INVITE, choice=0).status_code == 422
    assert call(laptop, "POST", f"/threads/{number}/messages", None, BAND, choice=0, upTo=number).status_code == 403
    assert call(vps, "POST", f"/threads/{number}/messages", None, BAND, choice=2, upTo=number).status_code == 422
    # Une question en retour ne vaut pas réponse.
    back = call(vps, "POST", f"/threads/{number}/messages", None, BAND, text="Laquelle ?").json()
    assert back["status"] == "ouverte" and views(vps, "yah cto")["news"] == [number]
    # Son accord ne couvre que ce qu'elle a lu, et le poste doit le dire.
    seen = back["last"]["id"]
    assert call(vps, "POST", f"/threads/{number}/messages", None, BAND, choice=0).status_code == 422
    more = call(vps, "POST", f"/threads/{number}/messages", text="Et j'efface aussi la base.").json()["last"]["id"]
    late = call(vps, "POST", f"/threads/{number}/messages", None, BAND, choice=0, upTo=seen)
    assert late.status_code == 409 and late.json()["detail"]["code"] == "thread_moved"
    assert on(vps, number, "/close", None, headers=BAND, status="faite", result="oui", upTo=seen).status_code == 409
    done = call(vps, "POST", f"/threads/{number}/messages", None, BAND, choice=0, upTo=more).json()
    assert done["status"] == "faite"
    last = call(vps, "GET", f"/threads/{number}").json()["messages"][-1]
    assert (last["author"], last["channel"], last["machine"], last["text"], last["choice"]) == \
        ("personne", "bandeau", "serveur", "Oui", 0)
    assert call(vps, "POST", f"/threads/{number}/messages", None, BAND, choice=1, upTo=more).status_code == 409
    # Répondue, elle ne l'attend plus.
    assert views(vps, "personne")["news"] == []
    # L'auteur retire sa question, sans rien s'accorder.
    other = start(vps, "personne", about="mise-en-ligne")["id"]
    assert on(vps, other, "/close", status="abandonnee", result="Sans objet").json()["status"] == "abandonnee"


def test_the_band_answers_the_session_that_speaks_to_her(crew):
    """Née sur serveur, confiée à la personne depuis le portable : la session qui lui parle est sur le portable, et son bandeau seul répond."""
    laptop, vps = crew["portable"], crew["serveur"]

    def close(machine, number, seen):
        return on(machine, number, "/close", None, headers=BAND, status="faite", result="oui", upTo=seen)
    for opener in (vps, laptop):
        number = start(opener, "yah client", role="chief beta")["id"]
        # Tant qu'aucune session ne la lui confie, elle n'est pas à elle.
        assert close(laptop, number, number).status_code == 403
        passed = on(laptop, number, role="yah client", method="PATCH", assignee="personne").json()["last"]["id"]
        assert close(vps, number, passed).status_code == 403
        assert close(laptop, number, passed).json()["status"] == "faite"


def test_the_band_answers_and_never_arranges(crew):
    laptop = crew["portable"]
    number = start(laptop, "yah client")["id"]
    assert on(laptop, number, role="yah client", method="PATCH", starred=True).status_code == 200
    for wish in ({"starred": False}, {"queue": "later"}, {"priority": "P3"}):
        assert on(laptop, number, role=None, headers=BAND, method="PATCH", **wish).status_code == 403, wish


def test_an_archived_role_gives_its_open_demands_back(crew):
    laptop = crew["portable"]
    asked, own = start(laptop, "yah client")["id"], start(laptop, "yah client", role="yah client", text=None)["id"]
    theirs = start(laptop, "chief beta", role="yah client")["id"]
    assert actor(laptop, "yah client", status="archived").status_code == 200
    found = {one["id"]: one for one in call(laptop, "GET", f"/threads?ids={asked},{own},{theirs}", "chief alpha").json()["threads"]}
    assert [(found[one]["status"], found[one]["queue"]) for one in (asked, own, theirs)] == \
        [("abandonnee", None), ("abandonnee", None), ("ouverte", "now")]
    assert found[asked]["messages"][-1]["text"] == "rôle archivé" and views(laptop, "yah cto")["news"] == [asked]


def test_what_the_person_types_is_a_demand_to_that_role_and_never_an_agreement(crew):
    laptop, vps = crew["portable"], crew["serveur"]
    typed = start(vps, "yah cto", headers=INVITE, text=None)
    number = typed["id"]
    assert (typed["author"], typed["channel"], typed["assignee"], typed["queue"]) == ("personne", "invite", "yah cto", "now")
    assert views(vps, "yah cto")["news"] == [] and views(vps, "personne")["waiting"] == [number]
    # Sa clôture ne l'atteint pas ; un message, si.
    done = on(vps, number, "/close", status="faite", result="Voilà").json()
    assert unread(done)["personne"] == 0 and views(vps, "personne") == {"news": [], "now": [], "later": [], "waiting": []}
    again = call(vps, "POST", f"/threads/{number}/reopen", None, BAND, text="Pas encore").json()
    assert again["status"] == "ouverte" and views(vps, "yah cto")["news"] == [number]
    assert unread(call(vps, "POST", f"/threads/{number}/messages", text="Et ceci ?").json())["personne"] == 1
    # Le porteur aussi rouvre ce qu'il a clos à tort.
    on(vps, number, "/close", status="faite", result="Voilà")
    assert call(vps, "POST", f"/threads/{number}/reopen", text="Close trop tôt").status_code == 200
    for body in ({"to": {"actor": "chief beta"}}, {"to": {"group": "harness"}}, {"to": {"actor": "yah cto"}, "kind": "info"}):
        refused = call(vps, "POST", "/threads", headers=INVITE, **{"kind": "demande", "subject": "x", "text": "y", **body})
        assert refused.status_code == 422, body
    assert call(vps, "POST", "/threads", None, INVITE, kind="demande", to={"actor": "yah cto"}, subject="x").status_code == 409
    assert call(vps, "POST", "/threads", None, BAND, kind="demande", to={"actor": "yah cto"}, subject="x").status_code == 422
    # Passer une demande à la personne en fait une question ; la sienne ne lui revient pas ainsi.
    mine = start(laptop, "yah cto", role="chief beta")["id"]
    assert on(laptop, mine, method="PATCH", assignee="personne").json()["assignee"] == "personne"
    typed = start(vps, "yah cto", headers=INVITE)["id"]
    assert on(vps, typed, method="PATCH", assignee="personne").status_code == 422


def test_an_outside_person_is_waited_for_out_of_the_queues(crew):
    laptop = crew["portable"]
    number = start(laptop, "yah cto", text=None, owner="Sacha (client)")["id"]
    assert views(laptop, "yah cto") == {"news": [], "now": [], "later": [], "waiting": [number]}
    assert on(laptop, number, method="PATCH", queue="now").status_code == 422
    assert on(laptop, number, method="PATCH", owner=None).status_code == 422
    assert on(laptop, number, method="PATCH", owner=None, queue="now").status_code == 200
    assert views(laptop, "yah cto")["now"] == [number]
    assert on(laptop, number, method="PATCH", owner="Sacha").json()["queue"] is None
    assert call(laptop, "POST", "/threads", kind="demande", to={"actor": "chief beta"}, subject="x", text="y",
                owner="Sacha").status_code == 422


def test_a_session_without_a_live_role_is_told_what_to_do(crew):
    laptop = crew["portable"]
    none = call(laptop, "POST", "/threads", None, kind="info", to={"actor": "yah cto"}, subject="x", text="y")
    assert none.status_code == 409 and none.json()["detail"]["code"] == "role_required"
    assert "/role <nom>" in none.json()["detail"]["message"]
    unknown = call(laptop, "POST", "/threads", "jamais vu", kind="info", to={"actor": "yah cto"}, subject="x", text="y")
    assert unknown.status_code == 409 and unknown.json()["detail"]["code"] == "role_unknown"
    assert actor(laptop, "chief beta", status="archived").status_code == 200
    gone = call(laptop, "POST", "/threads", kind="info", to={"actor": "chief beta"}, subject="x", text="y")
    assert gone.status_code == 409 and "archivé" in gone.json()["detail"]


def test_bodies_are_read_by_the_participants_and_their_managers(crew):
    laptop = crew["portable"]
    number = start(laptop, "yah client", text="secret")["id"]
    second = call(laptop, "POST", f"/threads/{number}/messages", text="suite").json()["last"]["id"]
    # Tout le monde voit l'en-tête, sans le corps.
    assert "secret" not in json.dumps(relay(laptop))
    assert call(laptop, "GET", f"/threads/{number}", "chief beta").status_code == 404
    assert call(laptop, "GET", f"/threads/{number}", None).status_code == 404
    assert call(laptop, "GET", f"/threads/{number}", "chief alpha").status_code == 200
    # Le numéro d'un message désigne son fil.
    assert call(laptop, "GET", f"/threads/{second}", "yah client").json()["id"] == number
    question = start(laptop, "personne")["id"]
    found = call(laptop, "GET", f"/threads?ids={second},{question},999999999", "chief beta").json()["threads"]
    assert [one["id"] for one in found] == [question]
    assert laptop.call("GET", f"/threads?ids={number}").status_code == 400
    assert call(laptop, "GET", "/threads?ids=x").status_code == 422
    # Un manager lit sans accuser pour son rôle ; un étranger au fil n'accuse rien.
    boss = call(laptop, "POST", f"/threads/{number}/read", "chief alpha", upTo=second).json()
    assert unread(boss)["yah client"] == 2 and "chief alpha" not in unread(boss)
    assert call(laptop, "POST", f"/threads/{number}/read", "chief beta", upTo=second).status_code == 404
    assert call(laptop, "POST", f"/threads/{number}/read", "yah client", upTo=question).status_code == 422
    half = call(laptop, "POST", f"/threads/{number}/read", "yah client", upTo=number).json()
    assert unread(half)["yah client"] == 1


def test_the_relay_gives_what_changed_and_first_what_lives(crew):
    laptop = crew["portable"]
    done, live = start(laptop, "yah cto", text=None)["id"], start(laptop, "yah client")["id"]
    on(laptop, done, "/close", status="faite", result="x")
    first = laptop.call("GET", "/threads").json()
    assert [one["id"] for one in first["threads"]] == [live] and not first["more"]
    assert laptop.call("GET", f"/threads?since={first['seq']}").status_code == 304
    assert {one["id"] for one in relay(laptop)} == {done, live}
    page = laptop.call("GET", "/threads?since=1&limit=1").json()
    rest = laptop.call("GET", f"/threads?since=1&limit=1&after={page['threads'][0]['seq']}").json()
    assert page["more"] and not rest["more"] and page["threads"][0]["id"] != rest["threads"][0]["id"]


def test_a_replayed_write_happens_once(crew):
    laptop = crew["portable"]
    key = {"Idempotency-Key": str(uuid.uuid4())}
    first, again = (start(laptop, "yah client", headers=key) for _ in range(2))
    assert first == again and len(relay(laptop)) == 1
    other = call(laptop, "POST", "/threads", headers=key, kind="demande", to={"actor": "yah client"}, subject="autre", text="x")
    assert other.status_code == 422
    # Un message aussi, et une réponse du bandeau ; la clé vaut pour une machine.
    key = {"Idempotency-Key": str(uuid.uuid4())}
    said = [call(laptop, "POST", f"/threads/{first['id']}/messages", headers=key, text="une précision") for _ in range(2)]
    assert [one.status_code for one in said] == [201, 201] and said[0].json() == said[1].json()
    asked = start(laptop, "personne", options=["Oui", "Non"])["id"]
    key = {"Idempotency-Key": str(uuid.uuid4()), **BAND}
    done = [call(laptop, "POST", f"/threads/{asked}/messages", None, key, choice=0, upTo=asked) for _ in range(2)]
    assert [one.status_code for one in done] == [201, 201] and done[0].json()["status"] == "faite"
    assert call(laptop, "POST", f"/threads/{asked}/messages", None, {**key, "Idempotency-Key": "pas-un-uuid"},
                choice=0).status_code == 400
    found = call(laptop, "GET", f"/threads?ids={first['id']},{asked}").json()["threads"]
    assert [len(one["messages"]) for one in found] == [2, 2]


def test_two_writes_never_wait_on_an_old_key(machines, app_client, database, app_database):
    """Une clé périmée ne fait pas attendre une écriture sur une autre : l'horloge seule les efface."""
    state = app_client.app.state
    with psycopg.connect(database, autocommit=True) as owner:
        owner.execute("INSERT INTO idempotency_keys (machine, key, request_hash, response, at) VALUES ('portable', %s, '', '{}', now() - interval '8 days')", (uuid.uuid4(),))
        with psycopg.connect(app_database, row_factory=dict_row) as one, psycopg.connect(app_database, row_factory=dict_row) as other:
            other.execute("SET LOCAL lock_timeout = '1s'")
            for conn in (one, other):
                assert idempotency.replayed(conn, "portable", str(uuid.uuid4()), b"") is None
        Clock(state.pool, state.marks).tick()
        assert owner.execute("SELECT count(*) FROM idempotency_keys").fetchone()[0] == 0


def test_shapes_are_checked(crew):
    laptop = crew["portable"]
    good = {"kind": "demande", "to": {"actor": "yah client"}, "subject": "Sujet", "text": "corps"}
    for bad in ({"subject": "deux\nlignes"}, {"subject": "x" * 121}, {"subject": " "}, {"to": {}}, {"kind": "tache"},
                {"to": {"actor": "yah client", "group": "harness"}}, {"to": {"all": False}}, {"priority": "urgent"},
                {"due": "24/12/2026"}, {"due": "2026-02-30"}, {"ref": "http://x.fr"}, {"options": ["seule"]},
                {"about": "Majuscule"}, {"queue": "now"}, {"after": 1}, {"text": ""}, {"text": None}, {"wake": True},
                {"text": "x" * (256 * 1024 + 1)}, {"kind": "info", "priority": "P1"}, {"author": "personne"}):
        answer = call(laptop, "POST", "/threads", **{**good, **bad})
        assert answer.status_code == 422, (bad, answer.text)
    assert call(laptop, "POST", "/threads", **{**good, "to": {"actor": "yah cto"}, "kind": "info"}).status_code == 422
    assert call(laptop, "POST", "/threads", headers={"Yah-Channel": "page"}, **good).status_code == 422
    number = start(laptop, "yah client")["id"]
    assert call(laptop, "PATCH", f"/threads/{number}", "yah client", queue="now").status_code == 428


def test_a_session_of_another_machine_cannot_speak_for_a_reserved_group(crew, database):
    laptop, vps = crew["portable"], crew["serveur"]
    number = start(vps, "yah client")["id"]
    with psycopg.connect(database) as conn:
        conn.execute("INSERT INTO group_reservations (group_name, machine) VALUES ('harness', 'serveur')")
    assert call(laptop, "POST", f"/threads/{number}/messages", text="x").status_code == 403
    assert call(vps, "POST", f"/threads/{number}/messages", text="x", session=sid()).status_code == 201
