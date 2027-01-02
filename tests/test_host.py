"""Le service en ligne : deux personnes, chacune dans son espace. Rien ne passe de l'une à l'autre, ni d'une machine à une page."""
import json
import os
import re
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor

import jwt
import psycopg
import pytest
from conftest import ACCESS, KEY, ORIGIN, PUSH_KEY, TestKeys, assertion, sid
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from starlette.websockets import WebSocketDisconnect
from test_signin import ISSUER, Service
from test_todos import every_route, every_route_object
from yah import cli, commons
from yah.auth import TOKEN_TTL_S, bearer_of, new_token, token_digest
from yah.db import Hold, migrate
from yah.door import ROUTES, door
from yah.host import COOKIE, GATE, ICONS, LEAVING, create_host, places
from yah.oidc import Oidc
from yah.push import Push
from yah.recall import Clock
from yah.rules import PERSON

NAMES = {"camille": "Camille", "lou": "Lou"}


class Online:
    def __init__(self, server, folder):
        self.sock, self.tokens, spaces = server["sock"], {}, []
        self.commons = self.base(server, "yah_commons", commons.SCHEMA)
        with self.owner(self.commons) as conn:
            for name, said in NAMES.items():
                cli.account(conn, "add", said, ISSUER, f"{name}-1")
            accounts = {row["name"]: row["id"] for row in conn.execute("SELECT id, name FROM accounts")}
        for name, said in NAMES.items():
            role = f"yah_{name}"
            base = self.base(server, role)
            self.tokens[name] = new_token()
            with self.owner(base) as conn:
                conn.execute("INSERT INTO machines (name) VALUES ('serveur')")
                conn.execute("""WITH made AS (INSERT INTO machine_keys (machine, public_key, approved_by) VALUES ('serveur', %s, 'compte') RETURNING id)
                                INSERT INTO machine_tokens (token_sha256, key_id, expires_at) SELECT %s, id, now() + interval '1 hour' FROM made""",
                             (os.urandom(32), token_digest(self.tokens[name])))
            spaces.append({"name": name, "account": accounts[said], "database": self.url(role, base), "workspace_root": f"/home/{name}", "timezone": "Europe/Paris"})
        self.clients = "assist-1=Claude,assist-2=Autre"
        self.accounts, self.spaces, self.file = accounts, spaces, folder / "spaces.json"
        self.file.write_text(json.dumps(spaces))

    def base(self, server, role, *schema) -> str:
        name = f"h_{uuid.uuid4().hex[:12]}"
        with psycopg.connect(server["admin"], autocommit=True) as admin:
            if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                admin.execute(f"CREATE ROLE {role} LOGIN")
            admin.execute(f"CREATE DATABASE {name} OWNER yah_owner")
        with psycopg.connect(self.url("yah_owner", name)) as conn:
            migrate(conn, role, *schema)
        return name

    def url(self, role, base) -> str:
        return f"postgresql://{role}@/{base}?host={self.sock}"

    def owner(self, base):
        return psycopg.connect(self.url("yah_owner", base), row_factory=dict_row, autocommit=True)


@pytest.fixture
def online(server, tmp_path):
    return Online(server, tmp_path)


@pytest.fixture
def service():
    return Service()


@pytest.fixture
def host(online, service, monkeypatch):
    monkeypatch.setenv("YAH_COMMONS_DATABASE_URL", online.url("yah_commons", online.commons))
    monkeypatch.setenv("YAH_SPACES", str(online.file))
    monkeypatch.setenv("YAH_ASSISTANTS", online.clients)
    app = create_host(Oidc(ISSUER, "yah-essai", "s:cret", TestKeys(), service), Push(PUSH_KEY, transport=lambda **_: None, spawn=lambda work: work()))
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as opened:
        yield opened


def enter(host, service, name, target="/a-faire"):
    """Une personne se connecte ; rend la réponse du retour."""
    host.cookies.clear()
    asked = urllib.parse.parse_qs(urllib.parse.urlsplit(host.get("/entrer/aller", params={"vers": target}).headers["location"]).query)
    assert asked["prompt"] == ["login"] and asked["max_age"] == ["0"]
    service.nonce, service.changed = asked["nonce"][0], {"sub": f"{name}-1"}
    return host.get("/entrer/retour", params={"state": asked["state"][0], "code": "c"})


def as_machine(online, name, **more):
    return {"Authorization": f"Bearer {online.tokens[name]}", **more}


def test_each_person_has_only_their_space(host, online, service):
    write = {"title": "Arroser", "to": PERSON}
    back = enter(host, service, "camille")
    assert (back.status_code, back.headers["location"]) == (303, "/a-faire") and LEAVING not in host.cookies
    made = host.post("/api/todos", json=write, headers={"Origin": ORIGIN})
    assert made.status_code < 300 and "Arroser" in host.get("/api/todos").text
    assert enter(host, service, "lou").status_code == 303
    assert "Arroser" not in host.get("/api/todos").text


def test_an_organisation_has_its_own_address(host, online, service):
    """Sous /o/<la sienne>, la même chose que sans préfixe ; celle d'une autre personne répond comme une inconnue."""
    host.cookies.clear()
    assert host.get("/api/organisations").status_code == 401 and host.get("/o/camille/api/todos").headers["location"] == "/entrer?vers=%2Fo%2Fcamille%2Fapi%2Ftodos"
    enter(host, service, "camille")
    assert host.get("/api/organisations").json() == [{"name": "camille", "href": "/o/camille", "isHome": True, "waiting": 0}]
    assert host.post("/o/camille/api/todos", json={"title": "Arroser", "to": PERSON}, headers={"Origin": ORIGIN}).status_code < 300
    assert host.post("/o/camille/api/todos", json={"title": "Forgée", "to": PERSON}, headers={"Origin": "https://ailleurs.test"}).status_code == 403
    assert host.get("/o/camille/api/todos").json()["todos"] == host.get("/api/todos").json()["todos"] != []
    assert host.get("/o/camille/a-faire").status_code == host.get("/a-faire").status_code == 200
    refused = [host.get(f"/o/{path}") for path in ("lou/api/todos", "personne/api/todos", "", "camille/health", "camille/compte", "camille/mcp", "camille/o/camille/api/todos")]
    assert {one.status_code for one in refused} == {404} and "Arroser" not in "".join(one.text for one in refused)
    assert refused[0].json() == refused[1].json()
    # Un jeton de machine n'y ouvre rien, et la personne n'y passe pas pour une machine.
    assert host.get("/o/camille/team").status_code == host.get("/team").status_code == 401
    host.cookies.clear()
    assert host.get("/o/camille/team", headers=as_machine(online, "camille")).status_code == 303


def test_a_machine_speaks_only_in_its_space(host, online):
    mine = as_machine(online, "camille")
    assert host.get("/m/camille/team", headers=mine).status_code == 200
    put = host.put("/m/camille/projects/jardin", json={"status": "active", "folder": "/home/camille/jardin"},
                   headers={**mine, "Yah-Role": "chef", "Yah-Session": sid(), "If-None-Match": "*"})
    assert put.status_code == 200
    assert "jardin" in host.get("/m/camille/projects", headers=mine).text
    assert "jardin" not in host.get("/m/lou/projects", headers=as_machine(online, "lou")).text
    for path, headers in (("/m/lou/team", mine), ("/m/personne/team", mine), ("/m/camille/team", {}), ("/m/camille", {}), ("/m/", mine)):
        answer = host.get(path, headers=headers)
        assert (answer.status_code, answer.json()["detail"]) == (401, "jeton inconnu ou révoqué"), path


def test_bad_tokens_wait_among_themselves(host, online):
    mine, slots = as_machine(online, "camille"), host.app.app.spaces["camille"].from_machines
    wrong = {"Authorization": "Bearer yah_inconnu"}
    assert [host.get("/m/camille/team", headers=wrong).status_code for _ in range(21)] == [401] * 20 + [429]
    # Un bon jeton passe de la même adresse.
    assert host.get("/m/camille/team", headers=mine).status_code == 200
    # Toutes les places de l'espace sont prises : un mauvais jeton n'en attend pas une.
    free, slots._value = slots._value, 0
    try:
        assert host.get("/m/camille/team", headers=wrong).status_code == 429
    finally:
        slots._value = free
    assert free and host.get("/m/camille/team", headers=mine).status_code == 200
    calm(host)


def calm(host):
    """Les essais refusés d'avant ne comptent plus."""
    host.app.app.wrong.seen.clear()
    host.app.app.sent.seen.clear()


def closed_socket(host, path, headers):
    with pytest.raises(WebSocketDisconnect), host.websocket_connect(path, headers=headers) as socket:
        socket.receive_text()


def test_no_route_opens_by_default(host, online, service):
    """Chaque route déclarée, sockets comprises : sans rien, avec un jeton inventé, avec celui d'un autre espace ; à l'adresse des personnes comme à celle des machines."""
    routes = [(method, re.sub(r"\{[^}]+\}", "1", path)) for method, path in every_route()]
    assert len(routes) > 60 and any(method == "SOCKET" for method, _ in routes)
    foreign = as_machine(online, "lou")
    for method, path in routes:
        for headers in ({}, {"Authorization": "Bearer x"}, foreign):
            calm(host)
            if method == "SOCKET":
                closed_socket(host, path, headers)
                closed_socket(host, f"/m/camille{path}", headers)
                continue
            answer = host.request(method, f"/m/camille{path}", headers=headers)
            assert (answer.status_code, answer.json()["detail"]) == (401, "jeton inconnu ou révoqué"), (method, path)
            # À l'adresse des personnes, /health et /entrer sont à l'aiguillage ; GET /mcp ne rend rien à personne.
            if path in ("/health", "/entrer", *ICONS):
                continue
            answer = host.request(method, path, headers=headers)
            assert answer.status_code in ((405,) if (method, path) == ("GET", "/mcp") else (303, 403) if path == "/sortir" else (303,) if method == "GET" else (401,)), (method, path)
            assert answer.status_code != 303 or answer.headers["location"].startswith("/entrer")


def test_a_machine_does_not_enrol_before_someone_can_approve_it(host, online):
    for space in ("camille", "personne"):
        for path in ("/machines/enrol", "/machines/token"):
            for headers in ({}, as_machine(online, "camille")):
                assert host.post(f"/m/{space}{path}", json={}, headers=headers).status_code == 401


def test_no_lasting_token_online(host, online, monkeypatch):
    base = urllib.parse.urlsplit(online.spaces[0]["database"]).path[1:]
    with online.owner(base) as conn:
        conn.execute("INSERT INTO machines (name, token_sha256) VALUES ('ancienne', %s)", (token_digest("yah_durable"),))
    assert host.get("/m/camille/team", headers={"Authorization": "Bearer yah_durable"}).status_code == 401
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", online.url("yah_owner", base))
    for given in (["machine", "add", "neuve"], ["machine", "rotate", "serveur"], ["agent", "add", "neuf", "chef"]):
        with pytest.raises(SystemExit, match="jeton durable"):
            cli.main(given)


def test_what_a_stranger_sends_is_not_read(host, service):
    """Refusé avant d'être lu : un corps trop gros reçoit le même refus que rien. Et chaque adresse a une limite."""
    big = b"a=b&" * 200_000
    assert host.post("/mcp", content=b"[" * 60_000).status_code == 401
    assert host.post("/compte/assistant", content=big, headers={"Origin": "https://ailleurs.test"}).status_code == 403
    assert host.post("/compte/assistant", content=big, headers={"Origin": ORIGIN}).status_code == 303
    assert {host.post("/compte/assistant", headers={"Origin": ORIGIN}).status_code for _ in range(70)} == {303, 429}
    assert {host.post("/mcp").status_code for _ in range(30)} == {401, 429}
    calm(host)
    enter(host, service, "camille")
    assert host.post("/compte/assistant", content=big, headers={"Origin": ORIGIN}).status_code == 413
    assert host.post("/compte/assistant", content=b"&".join(b"a=b" for _ in range(500)), headers={"Origin": ORIGIN}).status_code == 422


def test_only_its_own_address(host):
    assert host.get("/entrer", headers={"Host": "ailleurs.test"}).status_code == 421
    assert host.get("/health", headers={"Host": "127.0.0.1"}).status_code == 200


def test_health_is_kept_a_while(host, monkeypatch):
    seen = []
    monkeypatch.setattr("yah.host.grants.check", lambda *_: seen.append(1) or [])
    assert [host.get("/health").status_code for _ in range(5)] == [200] * 5 and len(seen) == 3


def test_an_old_proof_does_not_open_a_new_sitting(host, service):
    for proven_at in (int(time.time()) - 3600, None):
        asked = urllib.parse.parse_qs(urllib.parse.urlsplit(host.get("/entrer/aller").headers["location"]).query)
        service.nonce, service.changed = asked["nonce"][0], {"sub": "camille-1", "auth_time": proven_at}
        assert host.get("/entrer/retour", params={"state": asked["state"][0], "code": "c"}).status_code == 401 and COOKIE not in host.cookies


def test_a_new_sitting_closes_the_one_before(host, service):
    enter(host, service, "camille")
    first = host.cookies[COOKIE]
    asked = urllib.parse.parse_qs(urllib.parse.urlsplit(host.get("/entrer/aller").headers["location"]).query)
    service.nonce = asked["nonce"][0]
    assert host.get("/entrer/retour", params={"state": asked["state"][0], "code": "c"}).status_code == 303
    host.cookies.clear()
    host.cookies.set(COOKIE, first)
    assert host.get("/equipe").status_code == 303


def test_what_is_open_ends_with_the_sitting_or_the_account(host, online, service):
    """Un flux et une connexion de machine relisent ceci (entry.still)."""
    camille = online.accounts["Camille"]
    enter(host, service, "camille")
    outer = host.app.app
    token = host.cookies[COOKIE]
    assert outer.sitting(token) and outer.is_open(camille)
    host.post("/compte/sortir-partout", headers={"Origin": ORIGIN})
    assert outer.sitting(token) is None
    with online.owner(online.commons) as conn:
        cli.account(conn, "close", str(camille))
    outer.still_open.clear()
    assert not outer.is_open(camille)


def test_a_person_is_not_a_machine_nor_the_reverse(host, online, service):
    mine = as_machine(online, "camille")
    enter(host, service, "camille")
    for path in ("/equipe", "/reglages", "/api/team", "/api/todos", "/edit"):
        assert host.get(path).status_code == 200, path
        assert host.get(f"/m/camille{path}", headers=mine).status_code == 401, path
    for path in ("/team", "/threads?since=0", "/sessions", "/actors", "/tools"):
        assert host.get(f"/m/camille{path}", headers=mine).status_code in (200, 304), path
        assert host.get(path, headers=mine).status_code == 401, path


def test_leaving_and_closing_an_account(host, online, service):
    enter(host, service, "camille")
    assert host.post("/sortir", headers={"Origin": "https://ailleurs.test"}).status_code == 403
    kept = host.cookies[COOKIE]
    assert host.post("/sortir", headers={"Origin": ORIGIN}).headers["location"] == "/entrer"
    host.cookies.set(COOKIE, kept)
    assert host.get("/equipe").status_code == 303
    enter(host, service, "lou")
    with online.owner(online.commons) as conn:
        cli.account(conn, "close", str(online.accounts["Lou"]))
    assert host.get("/equipe").status_code == 303 and enter(host, service, "lou").status_code == 403
    assert host.get("/m/lou/team", headers=as_machine(online, "lou")).status_code == 401
    assert host.get("/m/camille/team", headers=as_machine(online, "camille")).status_code == 200


def test_a_return_that_nobody_started_is_refused(host, online, service):
    for given in ({}, {"state": "x", "code": "c"}):
        answer = host.get("/entrer/retour", params=given)
        assert answer.status_code == 401 and "Se connecter" in answer.text and COOKIE not in answer.cookies
    assert enter(host, service, "inconnue").status_code == 403
    assert enter(host, service, "camille", "//ailleurs.test").headers["location"] == "/a-faire"
    codes = {host.get("/entrer/aller").status_code for _ in range(25)}
    assert codes == {303, 429}


def test_health_says_nothing_of_the_spaces(host):
    assert (host.get("/health").status_code, host.get("/health").json()) == (200, {"status": "ok"})


@pytest.mark.parametrize("change", [{"name": "camille"}, {"name": "Lou !"}, {"account": "2"}, {"timezone": "Nulle/Part"}, {"plus": 1}, "base"])
def test_two_spaces_share_nothing(online, change):
    first, second = online.spaces
    change = {"database": first["database"]} if change == "base" else change
    online.file.write_text(json.dumps([first, second]))
    assert [one.name for one in places(str(online.file), online.url("yah_commons", online.commons))] == ["camille", "lou"]
    online.file.write_text(json.dumps([first, {**second, **change}]))
    with pytest.raises(RuntimeError, match="YAH_SPACES") as error:
        places(str(online.file), online.url("yah_commons", online.commons))
    assert "postgresql://" not in str(error.value)


def token(name="camille", **changed) -> dict:
    """L'en-tête d'un assistant, avec le jeton que donnerait le service de connexion."""
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": f"{name}-1", "aud": f"{ORIGIN}/mcp", "client_id": "assist-1", "scope": "todos:read todos:write", "iat": now, "exp": now + 3600, **changed}
    signed = jwt.encode({key: value for key, value in claims.items() if value is not None}, KEY, algorithm="RS256", headers={"kid": "k1"})
    return {"Authorization": f"Bearer {signed}"}


def rpc(host, method, headers=None, **params):
    return host.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=headers or token())


def tool(host, name, headers=None, **arguments):
    answer = rpc(host, "tools/call", headers, name=name, arguments=arguments).json()["result"]
    return answer["content"][0]["text"], answer["isError"]


@pytest.fixture
def let_in(host, service):
    """Camille laisse entrer Claude, depuis la page de son compte."""
    enter(host, service, "camille", "/compte")
    assert "fermé" in host.get("/compte").text
    assert host.post("/compte/assistant", data={"client": "assist-1", "gesture": "ouvrir"}, headers={"Origin": ORIGIN}).status_code == 303


def test_an_assistant_keeps_the_todos_of_its_person_only(host, online, service, let_in):
    assert rpc(host, "initialize", protocolVersion="2025-06-18").json()["result"]["protocolVersion"] == "2025-06-18"
    assert [one["name"] for one in rpc(host, "tools/list").json()["result"]["tools"]] == ["todos_list", "todos_add", "todos_close"]
    said, is_refused = tool(host, "todos_add", title="Arroser", text="Le soir\nseulement", due="2027-01-04")
    number = int(re.search(r"n° (\d+)", said)[1])
    assert not is_refused and "pour le 2027-01-04 · « Arroser »\n  > Le soir\n  > seulement" in tool(host, "todos_list")[0]
    assert "Arroser" in host.get("/api/todos").text
    assert tool(host, "todos_close", id=number, status="faite") == (f"n° {number} : faite.", False)
    assert tool(host, "todos_close", id=number + 99, status="faite")[1] and tool(host, "todos_add", title="x", to="lou")[1]
    enter(host, service, "lou", "/compte")
    host.post("/compte/assistant", data={"client": "assist-1", "gesture": "ouvrir"}, headers={"Origin": ORIGIN})
    assert tool(host, "todos_list", token("lou")) == ("Rien à faire.", False)
    assert tool(host, "todos_close", token("lou"), id=number, status="abandonnee")[1]


def test_what_a_session_does_or_another_asks_stays_unseen(host, online, let_in):
    base = urllib.parse.urlsplit(online.spaces[0]["database"]).path[1:]
    with online.owner(base) as conn:
        number = conn.execute("INSERT INTO todos (title, author, assignee, status) VALUES ('De lou', 'lou', %s, 'ouverte') RETURNING id", (PERSON,)).fetchone()["id"]
    assert "De lou" not in tool(host, "todos_list")[0] and tool(host, "todos_close", id=number, status="faite")[1]


def test_rights_are_those_of_the_token(host, let_in):
    reading = token(scope="todos:read")
    assert [one["name"] for one in rpc(host, "tools/list", reading).json()["result"]["tools"]] == ["todos_list"]
    assert "error" in rpc(host, "tools/call", reading, name="todos_add", arguments={"title": "x"}).json()
    for scope in ("", None, "openid"):
        assert rpc(host, "tools/list", token(scope=scope)).status_code == 403


@pytest.mark.parametrize("changed", [{"aud": ORIGIN}, {"aud": "yah-essai"}, {"aud": [f"{ORIGIN}/mcp"]}, {"iss": "https://ailleurs.test/oidc"}, {"exp": 1}, {"sub": "inconnue"},
                                     {"sub": None}, {"client_id": "assist-2"}, {"client_id": "assist-9"}, {"client_id": None}, {"name": "lou"}])
def test_any_other_token_is_refused(host, let_in, changed):
    answer = rpc(host, "tools/list", token(**changed))
    assert answer.status_code == 401 and f'{ORIGIN}/.well-known/oauth-protected-resource/mcp"' in answer.headers["www-authenticate"]


def test_an_account_nobody_invited_is_refused_and_leaves_no_trace(host, online, let_in, monkeypatch):
    """Inscription ouverte au service de connexion : un jeton en règle, d'un compte que yah ne connaît pas."""
    monkeypatch.setenv("YAH_HUMANS", "1")
    monkeypatch.setenv("YAH_INVITATIONS", "1")

    def rows() -> dict:
        with online.owner(online.commons) as conn:
            tables = [row["tablename"] for row in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()]
            return {name: conn.execute(f'SELECT md5(coalesce(string_agg(t::text, chr(10) ORDER BY t::text), \'\')) AS seen FROM "{name}" t').fetchone()["seen"] for name in tables}
    before = rows()
    assert {"accounts", "identities", "assistants", "entries", "links"} <= before.keys()
    for method, params in (("initialize", {"protocolVersion": "2025-06-18"}), ("tools/list", {}), ("tools/call", {"name": "todos_add", "arguments": {"title": "x"}})):
        assert rpc(host, method, token("inconnue"), **params).status_code == 401
    assert rows() == before


def test_an_assistant_opens_only_mcp_and_nobody_else_does(host, online, let_in):
    host.cookies.clear()
    assert host.get("/api/todos", headers=token()).status_code == 303 and host.get("/m/camille/team", headers=token()).status_code == 401
    assert rpc(host, "tools/list", as_machine(online, "camille")).status_code == 401
    assert rpc(host, "tools/list", {"Accept": "*/*"}).status_code == 401
    described = host.get("/.well-known/oauth-protected-resource/mcp").json()
    assert (described["resource"], described["authorization_servers"], described["scopes_supported"]) == (f"{ORIGIN}/mcp", [ISSUER], ["todos:read", "todos:write"])


def test_shutting_an_assistant_out_cuts_it_at_once(host, online, let_in):
    assert rpc(host, "tools/list").status_code == 200
    said = {"client": "assist-1", "gesture": "fermer"}
    assert host.post("/compte/assistant", data=said).status_code == 403
    host.post("/compte/assistant", data=said, headers={"Origin": ORIGIN})
    assert rpc(host, "tools/list").status_code == 401
    # Une preuve ancienne ne suffit pas pour rouvrir ; une application inconnue ne s'ouvre jamais.
    with online.owner(online.commons) as conn:
        conn.execute("UPDATE sittings SET authenticated_at = now() - interval '1 hour'")
    assert host.post("/compte/assistant", data={**said, "gesture": "ouvrir"}, headers={"Origin": ORIGIN}).headers["location"].startswith("/entrer")
    assert rpc(host, "tools/list").status_code == 401
    assert host.post("/compte/assistant", data={"client": "assist-9", "gesture": "ouvrir"}, headers={"Origin": ORIGIN}).status_code == 422


def test_leaving_everywhere(host, service):
    enter(host, service, "camille")
    first = host.cookies[COOKIE]
    enter(host, service, "camille")
    assert host.post("/compte/sortir-partout", headers={"Origin": ORIGIN}).status_code == 303
    for one in (first, host.cookies.get(COOKIE)):
        host.cookies.clear()
        host.cookies.set(COOKIE, one or "x")
        assert host.get("/compte").status_code == 303


DOOR = "https://porte.example.org"


@pytest.fixture
def doored(online, service, monkeypatch):
    """Camille a une porte pour ses machines, et l'une d'elles y entre encore par un jeton durable."""
    monkeypatch.setenv("YAH_COMMONS_DATABASE_URL", online.url("yah_commons", online.commons))
    monkeypatch.setenv("YAH_SPACES", str(online.file))
    monkeypatch.setenv("YAH_ASSISTANTS", online.clients)
    for name in ("camille", "lou"):
        with online.owner(base_of(online, name)) as conn:
            conn.execute("INSERT INTO machines (name, token_sha256) VALUES ('ancienne', %s)", (token_digest(f"yah_durable_{name}"),))
    app = create_host(Oidc(ISSUER, "yah-essai", "s:cret", TestKeys(), service), Push(PUSH_KEY, transport=lambda **_: None, spawn=lambda work: work()),
                      door("camille", DOOR, ACCESS, ["client.access"]))
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as opened:
        yield opened


def base_of(online, name):
    return next(urllib.parse.urlsplit(one["database"]).path[1:] for one in online.spaces if one["name"] == name)


def durable(name="camille", **more):
    return {"Authorization": f"Bearer yah_durable_{name}", "Cf-Access-Jwt-Assertion": assertion(), **more}


def test_a_lasting_token_enters_by_the_door_only(doored):
    assert doored.get(f"{DOOR}/team", headers=durable()).status_code == 200
    # Ni sans Access, ni avec l'assertion d'une autre application, ni avec le jeton d'un autre espace.
    for headers in ({"Authorization": "Bearer yah_durable_camille"}, durable(**{"Cf-Access-Jwt-Assertion": assertion(audience="autre")}), durable("lou")):
        assert doored.get(f"{DOOR}/team", headers=headers).status_code == 401
    # Ni ailleurs, même juste après avoir servi à la porte.
    for path in ("/m/camille/team", "/m/lou/team"):
        assert doored.get(path, headers=durable()).status_code == 401, path
    assert doored.get("/team", headers=durable()).headers["location"].startswith("/entrer")
    assert doored.get("/m/lou/team", headers=durable("lou")).status_code == 401


def test_nobody_is_a_person_at_the_door(doored, service):
    enter(doored, service, "camille")
    seated = {"Cookie": f"{COOKIE}={doored.cookies[COOKIE]}", "Cf-Access-Jwt-Assertion": assertion(email="camille@example.org")}
    doored.cookies.clear()
    sent = doored.get(f"{DOOR}/boite/12?a=1", headers=seated)
    assert (sent.status_code, sent.headers["location"]) == (303, f"{ORIGIN}/boite/12")
    assert doored.get(f"{DOOR}//ailleurs.test", headers=seated).headers["location"].startswith(f"{ORIGIN}/")
    # Une personne admise par Access n'y passe pas, même avec le jeton d'une machine ; ni un jeton de service qui n'est pas nommé.
    for one in (assertion(email="camille@example.org"), assertion(common_name="autre.access"), assertion(email="a@b.c", common_name="client.access")):
        assert doored.get(f"{DOOR}/team", headers=durable(**{"Cf-Access-Jwt-Assertion": one})).status_code == 401
    for path in ("/equipe", "/api/todos", "/boite", "/machines/enrol"):
        assert doored.get(f"{DOOR}{path}", headers=durable()).status_code == 404, path
    assert doored.post(f"{DOOR}/sortir", headers={**seated, "Origin": DOOR}).status_code == 401


def test_the_door_opens_the_routes_of_a_machine_and_no_other():
    """La liste de door.py est celle des routes qui demandent un jeton de machine ou d'agent."""
    def calls(one):
        yield one.call
        for inner in one.dependencies:
            yield from calls(inner)
    asked = {(method, route.path) for route in every_route_object() if bearer_of in set(calls(route.dependant)) for method in route.methods}
    listed = {(method, line.split()[-1]) for line in ROUTES.strip().splitlines() for method in line.split()[:-1]}
    assert listed == asked | {("SOCKET", "/machines/{machine}/screens/live")}


def test_no_route_opens_by_default_at_the_door(doored):
    """Sans assertion, avec le jeton d'un autre espace ; et rien de ce qui passe la porte ne passe à côté, assertion comprise."""
    for method, path in ((method, re.sub(r"\{[^}]+\}", "1", path)) for method, path in every_route()):
        doored.app.app.wrong.seen.clear()
        for address, headers in ((DOOR, {"Authorization": "Bearer yah_durable_camille"}), (DOOR, durable("lou")), (ORIGIN, durable()), (f"{ORIGIN}/m/camille", durable())):
            if method == "SOCKET":
                with pytest.raises(WebSocketDisconnect), doored.websocket_connect(f"{address.replace('https', 'wss')}{path}", headers=headers) as socket:
                    socket.receive_text()
            elif path != "/health" and not (address == ORIGIN and path in ("/entrer", *ICONS)):
                calm(doored)
                answer = doored.request(method, f"{address}{path}", headers=headers)
                assert answer.status_code in ((401, 404) if address == DOOR else (401, 403, 405)) or address == ORIGIN and answer.headers["location"].startswith("/entrer"), (method, path)


def test_two_services_never_share_a_base(online, doored):
    with pytest.raises(RuntimeError, match="un autre service"):
        Hold(online.spaces[0]["database"], wait_s=0)


@pytest.mark.parametrize("given", [("camille", ORIGIN), ("camille", "http://porte.example.org"), ("camille", f"{DOOR}/m"), ("", DOOR)])
def test_a_wrong_door_stops_the_start(given):
    with pytest.raises(RuntimeError, match="YAH_DOOR"):
        door(*given, ACCESS, ["client.access"])
    with pytest.raises(RuntimeError, match="YAH_DOOR_SERVICES"):
        door("camille", DOOR, ACCESS, [])


def test_an_agent_enters_by_the_door_only(doored, online, monkeypatch, capsys):
    base = base_of(online, "camille")
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", online.url("yah_owner", base))
    monkeypatch.setenv("YAH_DOOR", f"camille={DOOR}")
    with online.owner(base) as conn:
        conn.execute("""INSERT INTO actors (name_key, name, kind, group_name, rank, status, version, author_machine, author_surface)
                        VALUES ('petit', 'petit', 'role', NULL, 1, 'active', 1, 'ancienne', 'centre')""")
    capsys.readouterr()
    cli.main(["agent", "add", "petit", "petit"])
    held = {"Authorization": f"Bearer {capsys.readouterr().out.strip()}"}
    listed = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    by_door = {**held, "Cf-Access-Jwt-Assertion": assertion()}
    assert doored.post(f"{DOOR}/mcp", json=listed, headers=by_door).status_code == 200
    # Ni sans Access, ni à l'adresse du service, ni sur une autre route.
    assert doored.post(f"{DOOR}/mcp", json=listed, headers=held).status_code == 401
    assert doored.post("/mcp", json=listed, headers=held).status_code == 401
    assert doored.get(f"{DOOR}/threads", headers=by_door).status_code == 403
    cli.main(["machine", "revoke", "petit"])
    monkeypatch.setattr("yah.auth.time.monotonic", lambda clock=time.monotonic: clock() + TOKEN_TTL_S)
    assert doored.post(f"{DOOR}/mcp", json=listed, headers=by_door).status_code == 401


def test_a_door_to_no_space_stops_the_start(online, service, monkeypatch):
    monkeypatch.setenv("YAH_COMMONS_DATABASE_URL", online.url("yah_commons", online.commons))
    monkeypatch.setenv("YAH_SPACES", str(online.file))
    with pytest.raises(RuntimeError, match="aucun espace"):
        create_host(Oidc(ISSUER, "yah-essai", "s:cret", TestKeys(), service), Push(None), door("personne", DOOR, ACCESS, ["client.access"]))


def test_a_good_token_passes_whatever_others_try_from_its_address(host, online, let_in):
    assert {host.get("/m/camille/team", headers={"Authorization": "Bearer x"}).status_code for _ in range(30)} == {401, 429}
    assert host.get("/m/camille/team", headers=as_machine(online, "camille")).status_code == 200
    assert {rpc(host, "tools/list", token(sub="inconnue")).status_code for _ in range(30)} == {401, 429}
    assert rpc(host, "tools/list").status_code == 200


def test_the_gate_itself_opens_nothing_by_default(host, monkeypatch):
    """Les routes de l'aiguillage, celles entre deux personnes comprises : sans connexion, aucune ne rend autre chose que l'entrée."""
    monkeypatch.setenv("YAH_HUMANS", "1")
    monkeypatch.setenv("YAH_INVITATIONS", "1")

    def declared(router):
        for one in router.routes:
            yield from declared(one.original_router) if hasattr(one, "original_router") else [(method, one.path) for method in one.methods]
    routes = set(declared(host.app.app.gate))
    assert {path for _, path in routes} == GATE
    opened = {(method, path) for method, path in routes for _ in (calm(host),)
              if not ((answer := host.request(method, path, headers={"Origin": ORIGIN})).status_code in (401, 403)
                      or answer.status_code == 303 and answer.headers["location"].startswith("/entrer"))}
    # /entrer/aller mène au service de connexion ; GET /mcp ne rend rien ; la page d'une invitation et son script ne portent rien de personne ; le reste décrit la porte.
    assert opened == {*(("GET", one) for one in ICONS), ("GET", "/invitation.js"), ("GET", "/invitation"), ("GET", "/health"), ("GET", "/entrer"), ("GET", "/entrer/aller"), ("GET", "/mcp"),
                      ("GET", "/.well-known/oauth-protected-resource"), ("GET", "/.well-known/oauth-protected-resource/mcp")}


def test_leaving_everywhere_silences_every_device(host, online, service):
    enter(host, service, "camille")
    with online.owner(base_of(online, "camille")) as conn:
        conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth, person) VALUES ('https://fcm.googleapis.com/x', 'a', 'b', 'Camille')")
        host.post("/compte/sortir-partout", headers={"Origin": ORIGIN})
        assert conn.execute("SELECT count(*) AS n FROM push_subscriptions").fetchone()["n"] == 0


def test_what_an_assistant_adds_says_so(host, let_in):
    tool(host, "todos_add", title="Arroser", text="Le soir")
    host.post("/api/todos", json={"title": "Tailler", "to": PERSON}, headers={"Origin": ORIGIN})
    found = {one["title"]: (one["byAssistant"], [said["byAssistant"] for said in one["messages"]]) for one in host.get("/api/todos").json()["todos"]}
    assert found == {"Arroser": (True, [True]), "Tailler": (False, [])}


def test_a_busy_space_does_not_hold_the_others(host, online, service):
    """L'espace de Camille est verrouillé : Lou entre et lit le sien ; Camille a une réponse, pas une attente sans fin."""
    enter(host, service, "lou")
    with online.owner(base_of(online, "camille")) as conn, conn.transaction():
        conn.execute("LOCK TABLE actors IN ACCESS EXCLUSIVE MODE")
        start = time.monotonic()
        assert host.get("/api/todos").status_code == 200 and time.monotonic() - start < 3
        assert host.get("/m/camille/actors", headers=as_machine(online, "camille")).status_code == 503


def test_a_lost_base_is_taken_back_or_left(online):
    url, stopped = online.spaces[0]["database"], []
    held = Hold(url, wait_s=0)
    held.conn.close()
    assert held.is_kept() and held.is_kept()
    held.conn.close()
    other = Hold(url, wait_s=0)
    assert not held.is_kept()
    clock = Clock(None, None, None, held.is_kept, lambda: stopped.append(1))
    clock.stopped.wait = lambda _: False
    clock.run()
    assert stopped == [1]
    other.close()


def test_a_busy_space_answers_503_even_to_read_a_token(host, online, monkeypatch):
    mine = as_machine(online, "camille")
    with online.owner(base_of(online, "camille")) as conn, conn.transaction():
        conn.execute("LOCK TABLE machines IN ACCESS EXCLUSIVE MODE")
        with ThreadPoolExecutor(12) as many:
            waiting = [many.submit(host.get, "/m/camille/team", headers=mine) for _ in range(10)]
            time.sleep(0.3)
            start = time.monotonic()
            assert host.get("/health").status_code in (200, 503)
            assert host.get("/m/lou/team", headers=as_machine(online, "lou")).status_code == 200 and time.monotonic() - start < 9
        assert {one.result().status_code for one in waiting} == {503}


def test_check_reads_the_door(online, monkeypatch):
    for name, value in {"YAH_COMMONS_DATABASE_URL": online.url("yah_commons", online.commons), "YAH_SPACES": str(online.file), "YAH_OIDC_ISSUER": ISSUER, "YAH_OIDC_CLIENT_ID": "a",
                        "YAH_OIDC_CLIENT_SECRET": "b", "YAH_ACCESS_ISSUER": ISSUER, "YAH_ACCESS_AUDIENCE": "c", "YAH_DOOR_SERVICES": "x", "YAH_DOOR": f"camille={DOOR}"}.items():
        monkeypatch.setenv(name, value)
    cli.check()
    monkeypatch.setenv("YAH_DOOR", f"personne={DOOR}")
    with pytest.raises(SystemExit, match="aucun espace"):
        cli.check()


def test_the_usual_address_leads_in(host, service):
    assert host.get("/login").headers["location"].startswith("/entrer")
    enter(host, service, "camille")
    assert (host.get("/login").status_code, host.get("/login").headers["location"]) == (303, "/a-faire")


def test_leaving_everywhere_closes_the_sittings_even_if_devices_resist(host, online, service):
    enter(host, service, "camille")
    with online.owner(base_of(online, "camille")) as conn, conn.transaction():
        conn.execute("LOCK TABLE push_subscriptions IN ACCESS EXCLUSIVE MODE")
        answer = host.post("/compte/sortir-partout", headers={"Origin": ORIGIN})
    assert answer.status_code == 503 and "recommence" in answer.text
    assert host.get("/compte").status_code == 303


def test_a_space_that_lost_its_base_closes_alone(host, online):
    clock = host.app.app.spaces["camille"].app.state.clock
    clock.stop_service()
    assert host.get("/m/camille/team", headers=as_machine(online, "camille")).status_code == 401
    assert host.get("/m/lou/team", headers=as_machine(online, "lou")).status_code == 200
    assert host.get("/health").status_code == 503


def test_a_page_comes_with_its_files(host, service):
    """Tout ce que la page demande lui est rendu, une fois la personne connectée ; sans elle, seules les images de l'onglet."""
    icon = host.get("/icon-192.png")
    assert icon.status_code == 200 and icon.headers["content-type"] == "image/png"
    assert "/icon-192.png" in host.get("/entrer").text
    enter(host, service, "camille")
    for page in ("/equipe", "/reglages", "/personnes", "/compte"):
        answer = host.get(page)
        assert answer.status_code == 200, page
        found = set(re.findall(r'(?:src|href)="(/[^"]+\.(?:js|css|png|webmanifest))"', answer.text))
        assert found, page
        for one in found | {"/sw.js"}:
            assert host.get(one).status_code == 200, f"{page} : {one}"
    host.cookies.clear()
    assert host.get("/sw.js").status_code == 303
