"""Un PostgreSQL jetable pour les tests : initdb dans un dossier temporaire, joint par
socket Unix seulement ; une base neuve par test, copiée d'un modèle déjà migré.

Comme en prod : la base appartient à `yah_owner`, qui migre ; le service tourne sous
`yah_app`, qui n'a que les droits de grants.py."""
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import uuid
from pathlib import Path

import jwt
import psycopg
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from py_vapid import b64urlencode

os.environ.update(YAH_ORIGIN="https://yah.test", YAH_WORKSPACE_ROOT="/data", YAH_TIMEZONE="Europe/Paris")

from yah import commons, grants
from yah.access import Access
from yah.app import create_app
from yah.auth import new_token, token_digest
from yah.db import migrate
from yah.entry import ByAccess
from yah.push import Push


def pg_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for folder in sorted(Path("/usr/lib/postgresql").glob("*/bin"), reverse=True):
        if (folder / name).exists():
            return str(folder / name)
    pytest.skip(f"{name} introuvable : PostgreSQL requis pour les tests")


@pytest.fixture(scope="session")
def server():
    root = Path(tempfile.mkdtemp(prefix="yah-pg-"))
    data, sock = root / "data", root / "sock"
    sock.mkdir()
    subprocess.run([pg_bin("initdb"), "-D", str(data), "-U", "postgres", "-A", "trust", "--no-sync"],
                   check=True, capture_output=True)
    subprocess.run([pg_bin("pg_ctl"), "-D", str(data), "-l", str(root / "log"), "-w", "start", "-o",
                    f"-k {sock} -c listen_addresses='' -c fsync=off"], check=True, capture_output=True)
    admin = f"postgresql://postgres@/postgres?host={sock}"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute("CREATE ROLE yah_owner LOGIN")
        conn.execute("CREATE ROLE yah_app LOGIN")
        conn.execute("CREATE DATABASE yah_template OWNER yah_owner")
    with psycopg.connect(f"postgresql://yah_owner@/yah_template?host={sock}") as conn:
        migrate(conn, "yah_app")
    yield {"admin": admin, "sock": sock}
    subprocess.run([pg_bin("pg_ctl"), "-D", str(data), "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(autouse=True)
def swept(request):
    """Chaque essai rend ses bases : gardées jusqu'au bout, elles rempliraient le disque de la machine d'essais."""
    if "server" not in request.fixturenames:
        yield
        return
    admin = request.getfixturevalue("server")["admin"]
    yield
    with psycopg.connect(admin, autocommit=True) as conn:
        for name, in conn.execute("SELECT datname FROM pg_database WHERE NOT datistemplate AND datname NOT IN ('postgres', 'yah_template')").fetchall():
            conn.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture
def database_name(server) -> str:
    name = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(server["admin"], autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {name} TEMPLATE yah_template OWNER yah_owner")
    return name


@pytest.fixture
def database(server, database_name) -> str:
    """L'URL du propriétaire : migrations, administration, retouches des tests."""
    return f"postgresql://yah_owner@/{database_name}?host={server['sock']}"


@pytest.fixture
def app_database(server, database_name) -> str:
    """L'URL du rôle applicatif, celle du service."""
    return f"postgresql://yah_app@/{database_name}?host={server['sock']}"


@pytest.fixture
def commons_db(server):
    """Le commun, joint sous le rôle du service, qui n'a que ses droits."""
    name = f"c_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(server["admin"], autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name} OWNER yah_owner")
    with psycopg.connect(f"postgresql://yah_owner@/{name}?host={server['sock']}") as owner:
        migrate(owner, "yah_app", commons.SCHEMA)
        assert grants.check(owner, "yah_app", commons.SCHEMA.tables, commons.SCHEMA.sequences) == (set(), set())
    with psycopg.connect(f"postgresql://yah_app@/{name}?host={server['sock']}", row_factory=dict_row, autocommit=True) as opened:
        yield opened


# Cloudflare Access simulé : une clé RSA de test, et l'assertion qu'Access ajouterait.
ISSUER = "https://equipe.cloudflareaccess.com"
AUDIENCE = "aud-yah-test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class TestKeys:
    def fresh(self, kid):
        return self.get_signing_key_from_jwt("") if kid == "k1" else None

    def get_signing_key_from_jwt(self, token):
        return jwt.PyJWK.from_dict({**jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": "k1"})


def assertion(key=KEY, audience=AUDIENCE, issuer=ISSUER, expires_in=300, **identity) -> str:
    """Celle d'un jeton de service par défaut ; avec email=…, celle d'une personne connectée."""
    now = int(time.time())
    who = identity or {"common_name": "client.access"}
    claims = {"iss": issuer, "aud": [audience], "iat": now, "exp": now + expires_in, **who}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


ACCESS = Access(ISSUER, AUDIENCE, TestKeys())


PEOPLE = {"camille@exemple.fr": "Camille"}
ORIGIN = "https://yah.test"


# Les notifications partent vers un faux service (PUSHED), dans le fil de la requête.
PUSH_KEY = b64urlencode(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big"))
PUSHED: list[dict] = []


def fake_webpush(**sent):
    PUSHED.append(sent)


def make_app(database_url):
    notifier = Push(PUSH_KEY, transport=fake_webpush, spawn=lambda work: work())
    return create_app(database_url, entry=ByAccess(ACCESS, PEOPLE), notifier=notifier, is_alone=False)


@pytest.fixture
def app_client(app_database):
    with TestClient(make_app(app_database)) as client:
        yield client


class Machine:
    """Un client au nom d'une machine, qui écrit au nom d'une session et d'un rôle."""

    def __init__(self, client: TestClient, name: str, token: str):
        self.client, self.name, self.token = client, name, token

    def headers(self, role: str | None = None, session: str | None = None, **extra) -> dict:
        out = {"Authorization": f"Bearer {self.token}", "Cf-Access-Jwt-Assertion": assertion(), **extra}
        if session:
            out["Yah-Session"] = session
        if role:
            out["Yah-Role"] = role
        return out

    def call(self, method, path, role=None, session=None, headers=None, **kw):
        return self.client.request(method, path, headers=self.headers(role, session, **(headers or {})), **kw)


@pytest.fixture
def machines(app_client, database):
    made = {}
    with psycopg.connect(database) as conn:
        for name in ("portable", "serveur"):
            token = new_token()
            conn.execute("INSERT INTO machines (name, token_sha256) VALUES (%s, %s)", (name, token_digest(token)))
            made[name] = Machine(app_client, name, token)
    return made


def sid() -> str:
    return str(uuid.uuid4())


def quoted(name: str) -> str:
    return urllib.parse.quote(name)


def found(machine: Machine, path: str) -> dict | None:
    answer = machine.call("GET", path)
    return None if answer.status_code == 404 else answer.json()


def based_on(version: int | None) -> dict:
    return {"If-Match": f'"{version}"'} if version else {"If-None-Match": "*"}


def project(machine: Machine, group: str, by: str = "chief alpha", **fields):
    """Crée ou change un groupe, sur sa version en vigueur ; rend la réponse."""
    now = found(machine, f"/projects/{group}")
    body = {"status": "active", "folder": now and now["folder"], **fields}
    return machine.call("PUT", f"/projects/{group}", role=quoted(by), session=sid(),
                        headers=based_on(now and now["version"]), json=body)


def actor(machine: Machine, role: str, by: str = "chief alpha", **fields):
    """Crée ou change un rôle, sur sa version en vigueur : ce qui n'est pas dit ne change pas."""
    now = found(machine, f"/actors/{quoted(role)}") or {"group": None, "manager": None, "version": None}
    body = {"group": now["group"], "manager": now["manager"], "status": "active", **fields}
    return machine.call("PUT", f"/actors/{quoted(role)}", role=quoted(by), session=sid(),
                        headers=based_on(now["version"]), json=body)


def text(machine: Machine, path: str, body: str, version: int | None = None, by: str = "chief alpha"):
    """Écrit un texte (fiche, brief, en cours) sur `version` ; rend la réponse."""
    return machine.call("PUT", path, role=quoted(by), session=sid(), headers=based_on(version), json={"body": body})


def seat(machine: Machine, group: str, *roles: str, boss: str | None = "chief alpha") -> None:
    """Range des rôles dans un groupe sous `boss`, par l'API, en créant ce qui manque ; « _ » : des
    rôles transverses. `machine` écrit : celle à qui le groupe est réservé, s'il l'est."""
    home = None if group == "_" else group
    if home and found(machine, f"/projects/{home}") is None:
        assert project(machine, home).status_code == 200
    if home is None:
        boss = None
    if boss and found(machine, f"/actors/{quoted(boss)}") is None:
        assert actor(machine, boss, group=home).status_code == 200
    for role in roles:
        if found(machine, f"/actors/{quoted(role)}") is None:
            answer = actor(machine, role, group=home, manager=None if role == boss else boss)
            assert answer.status_code == 200, answer.text


def behind_access(app):
    """Ce que fait Cloudflare Access devant yah : ajouter l'assertion à chaque requête."""
    async def wrapped(scope, receive, send):
        if scope["type"] == "http":
            scope = {**scope, "headers": [*scope["headers"], (b"cf-access-jwt-assertion", assertion().encode())]}
        await app(scope, receive, send)
    return wrapped


def serve(app_database):
    """yah derrière un vrai serveur HTTP (uvicorn dans un fil), pour les scripts."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(behind_access(make_app(app_database)), host="127.0.0.1", port=port,
                                           log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server, f"http://127.0.0.1:{port}"
