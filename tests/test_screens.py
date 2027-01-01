"""L'écran d'une session en direct : seulement pendant que la personne le regarde, et pour elle seule."""
import asyncio
import json

import pytest
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect
from test_equipe import as_person
from test_sessions import publish, session

from yah.mask import MASK, masked
from yah.direct import Direct, Refused, Screen, Talk, Turn, Unsaid
from yah.routes import screens

ROUTE = "/machines/serveur/screens/live"


def screen(*lines: str, sid: str = "s", cols: int = 20, rows: int = 5, **more) -> Screen:
    return Screen(sid=sid, cols=cols, rows=rows, lines=list(lines), **more)


async def yes() -> bool:
    return True


async def after(flow) -> tuple[str, dict]:
    async for said in flow:
        if said.startswith("event: "):
            name, data = said.strip().split("\n")
            return name.removeprefix("event: "), json.loads(data.removeprefix("data: "))
    raise AssertionError("le flux s'est fermé")


def test_a_page_gets_the_whole_screen_then_changed_lines_only():
    async def run():
        direct = Direct()
        link = direct.join("serveur")
        flow = direct.watch("serveur", "s", yes)
        assert await after(flow) == ("absent", {"why": "wait"}) and direct.watched("serveur") == ["s"] and link.changed.is_set()
        direct.take("serveur", screen("un", "deux", cursor=[2, 1]))
        name, first = await after(flow)
        assert name == "screen" and first == {"whole": True, "cols": 20, "rows": 5, "cursor": [2, 1], "lines": {"0": "un", "1": "deux"}}
        # Une page lente ne reçoit que le dernier écran.
        direct.take("serveur", screen("un", "raté"))
        direct.take("serveur", screen("un", "", "trois"))
        assert (await after(flow))[1] == {"whole": False, "cols": 20, "rows": 5, "cursor": None, "lines": {"1": "", "2": "trois"}}
        # Une autre page de la même session commence par l'écran entier ; une autre taille aussi.
        other = direct.watch("serveur", "s", yes)
        assert (await after(other))[1]["lines"] == {"0": "un", "1": "", "2": "trois"}
        direct.take("serveur", screen("un", cols=30))
        assert (await after(flow))[1]["whole"] and (await after(other))[1]["cols"] == 30
        direct.take("serveur", Refused(sid="s", refused="setting"))
        assert await after(flow) == ("absent", {"why": "setting"})
        await other.aclose()
        assert direct.watched("serveur") == ["s"]
        await flow.aclose()
        # Plus personne : rien ne reste, et un écran en retard n'est pas pris.
        direct.take("serveur", screen("tard"))
        assert direct.watched("serveur") == [] and not direct.states and not direct.viewers
    asyncio.run(run())


def test_a_lost_machine_takes_its_screens_away():
    async def run():
        direct = Direct()
        flow = direct.watch("serveur", "s", yes)
        assert await after(flow) == ("absent", {"why": "offline"})
        old = direct.join("serveur")
        assert await after(flow) == ("absent", {"why": "wait"})
        new = direct.join("serveur")
        assert old.replaced.is_set() and new.changed.is_set()
        direct.leave("serveur", old)
        direct.take("serveur", screen("un"))
        assert (await after(flow))[0] == "screen"
        direct.leave("serveur", new)
        assert await after(flow) == ("absent", {"why": "offline"}) and not direct.states
        await flow.aclose()
    asyncio.run(run())


def test_the_flow_ends_when_she_may_no_longer_look():
    async def run():
        direct = Direct()

        async def no() -> bool:
            return False
        said = [one async for one in direct.watch("serveur", "s", no, beat=0.02)]
        assert said[-1] == ": là\n\n" and not direct.viewers
        assert [one async for one in direct.watch("serveur", "s", yes, beat=0.02, life=0.1)] and not direct.viewers
    asyncio.run(run())


@pytest.mark.parametrize("line", ["\x1b]52;c;eA==\x07", "\x1b]8;;https://a.b\x1b\\lien", "\x1b[2J", "\x1b[6n", "a\nb", "\x9b31m"])
def test_only_text_and_colours_pass(line):
    screen("\x1b[1;38;2;1;2;3mok\x1b[0m")
    with pytest.raises(ValidationError):
        screen(line)


def test_only_the_machine_of_the_token_connects(app_client, machines, monkeypatch):
    monkeypatch.setattr(screens, "REPEAT_S", 0.05)
    vps, portable = machines["serveur"], machines["portable"]

    def refused(headers: dict) -> bool:
        try:
            with app_client.websocket_connect(ROUTE, headers=headers):
                return False
        except WebSocketDisconnect as error:
            return error.code == screens.DENIED
    assert refused({}) and refused(portable.headers()) and refused(as_person())
    assert refused({**vps.headers(), "Origin": "https://yah.test"})
    with app_client.websocket_connect(ROUTE, headers=vps.headers()) as socket:
        assert [socket.receive_json() for _ in range(3)] == [{"watch": []}] * 3
        socket.send_json({"sid": "s", "touches": "ls"})
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_json()
        assert closed.value.code == screens.UNREADABLE


def test_the_link_is_renewed(app_client, machines, monkeypatch):
    monkeypatch.setattr(screens, "LIFE_S", 0.05)
    with app_client.websocket_connect(ROUTE, headers=machines["serveur"].headers()) as socket:
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_json()
        assert closed.value.code == screens.AGAIN


def test_only_she_opens_the_screen_of_an_open_session(app_client, machines):
    vps = machines["serveur"]
    shown = session("yah cto", terminal={"kind": "tmux", "session": "yah cto"})
    publish(vps, shown)
    route = f"/api/sessions/{shown['sid']}/screen"
    assert vps.call("GET", route).status_code == 403 and app_client.get(route).status_code == 401
    assert app_client.get("/api/sessions/inconnue/screen", headers=as_person()).status_code == 404
    assert app_client.get(f"/ecran/{shown['sid']}", headers=as_person()).status_code == 200


def said_in(*texts: str) -> Talk:
    return Talk(sid="s", turns=[Turn(who="session", text=one) for one in texts])


def test_a_conversation_flows_beside_the_screen():
    async def run():
        direct = Direct()
        link = direct.join("serveur", has_talks=True)
        flow = direct.watch("serveur", "s", yes, kind="talk")
        assert await after(flow) == ("absent", {"why": "wait"}) and link.changed.is_set()
        # Regarder la conversation ne montre pas l'écran, ni l'inverse.
        assert direct.watched("serveur", "talk") == ["s"] and direct.watched("serveur") == []
        assert not direct.take("serveur", screen("un")) and direct.take("serveur", said_in("Bonjour"))
        assert await after(flow) == ("talk", {"turns": [{"who": "session", "text": "Bonjour", "at": None}]})
        direct.take("serveur", Unsaid(sid="s", unsaid="setting"))
        assert await after(flow) == ("absent", {"why": "setting"})
        direct.leave("serveur", link)
        # Sans ce programme, l'extension peut encore l'envoyer ; une connexion pour l'écran seul n'y touche pas.
        assert await after(flow) == ("absent", {"why": "wait"}) and direct.take("serveur", said_in("Encore"))
        assert (await after(flow))[0] == "talk"
        direct.leave("serveur", direct.join("serveur"))
        assert direct.states
        await flow.aclose()
        assert not direct.states and not direct.viewers and not direct.take("serveur", said_in("tard"))
    asyncio.run(run())


def test_a_machine_that_knows_conversations_is_told_which(app_client, machines):
    vps = machines["serveur"]
    with app_client.websocket_connect(f"{ROUTE}?talks=1", headers=vps.headers()) as socket:
        assert socket.receive_json() == {"watch": [], "talks": []}
        socket.send_json({"sid": "s", "turns": [{"who": "tool", "text": "x"}]})
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_json()
        assert closed.value.code == screens.UNREADABLE


def test_known_secrets_are_masked():
    for secret in ("sk-ant-api03-" + "a" * 40, "yah_" + "b" * 43, "Bearer " + "c" * 30, "postgres://yah:motdepasse@db/yah",
                   "PASSWORD=motdepasse", "eyJhbGciOiJI.eyJzdWIiOiIx.c2ln", "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----"):
        said = masked(f"avant {secret} après")
        assert MASK in said and said.startswith("avant") and said.endswith("après"), said
        assert "motdepasse" not in said and "abc" not in said
    plain = "3 tests passés · tâche-suivante · https://github.com/a/b"
    assert masked(plain) == plain


def test_the_team_says_whether_the_live_program_of_a_machine_is_on(app_client, machines):
    vps = machines["serveur"]
    def told(**more):
        sent = vps.call("PUT", "/machines/serveur/sessions", json={"sessions": [], **more})
        found = vps.call("GET", "/team").json()["machines"]
        return sent.status_code, next(one["live"] for one in found if one["machine"] == "serveur")
    assert told() == (200, None)
    on = {"active": True, "allowed": True}
    assert told(live=on) == (200, {**on, "linked": False})
    with app_client.websocket_connect(ROUTE, headers=vps.headers()) as socket:
        socket.receive_json()
        assert told(live=on) == (200, {**on, "linked": True})
    # Des états, rien de ce qui est ouvert ; une machine qui n'en dit plus rien n'en garde pas.
    assert told(live={**on, "groups": ["jardin"]})[0] == 422
    assert told() == (200, None)
