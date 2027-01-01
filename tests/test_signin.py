"""Se connecter par le service de connexion : un aller et retour qui ne sert qu'une fois, une identité vérifiée, un compte déjà invité."""
import time
import urllib.error
import urllib.parse

import jwt
import pytest
from conftest import KEY, ORIGIN, TestKeys
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from yah.commons import signin
from yah.oidc import STRONG, Keys, Oidc, challenge

ISSUER = "https://auth.exemple.test/oidc"


class Service:
    """Un faux service de connexion : il rend l'identité que l'essai lui dicte."""

    def __init__(self):
        self.changed, self.key, self.algorithm, self.asked = {}, KEY, "RS256", []

    def __call__(self, url, fields, headers):
        self.asked.append((url, fields, headers))
        now = int(time.time())
        claims = {"iss": ISSUER, "sub": "camille-1", "aud": "yah-essai", "iat": now, "exp": now + 600, "auth_time": now, "acr": STRONG, "nonce": self.nonce, **self.changed}
        claims = {name: value for name, value in claims.items() if value is not None}
        return {"id_token": jwt.encode(claims, self.key, algorithm=self.algorithm, headers={"kid": "k1"})}


@pytest.fixture
def service():
    return Service()


@pytest.fixture
def oidc(service):
    return Oidc(ISSUER, "yah-essai", "s:cret", TestKeys(), service)


@pytest.fixture
def camille(commons_db):
    account = commons_db.execute("INSERT INTO accounts (name) VALUES ('Camille') RETURNING id").fetchone()["id"]
    commons_db.execute("INSERT INTO identities (issuer, sub, account_id) VALUES (%s, 'camille-1', %s)", (ISSUER, account))
    return account


def come_back(conn, oidc, service, code="code"):
    link, state = signin.start(conn, oidc, "/a-faire")
    service.nonce = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)["nonce"][0]
    kept = signin.take(conn, state, state)
    proven = oidc.prove(code, kept["nonce"], kept["verifier"])
    return signin.open_sitting(conn, proven.issuer, proven.sub, proven.at, kept["started"])


def refused(status, gesture, *given):
    with pytest.raises(HTTPException) as error:
        gesture(*given)
    assert error.value.status_code == status


def test_an_invited_person_enters_and_leaves(commons_db, oidc, service, camille):
    token = come_back(commons_db, oidc, service)
    assert signin.sitting(commons_db, token) == signin.Sitting(camille, "Camille", True)
    url, fields, headers = service.asked[0]
    assert url == f"{ISSUER}/token" and fields["redirect_uri"] == f"{ORIGIN}/entrer/retour" and "s:cret" not in str(fields)
    signin.leave(commons_db, token)
    assert signin.sitting(commons_db, token) is None and signin.sitting(commons_db, "autre") is None
    first, second = (come_back(commons_db, oidc, service) for _ in range(2))
    assert {row["days"] for row in commons_db.execute("SELECT round(extract(epoch FROM expires_at - now()) / 86400)::int AS days FROM sittings").fetchall()} == {30}
    signin.leave_everywhere(commons_db, camille)
    assert signin.sitting(commons_db, first) is signin.sitting(commons_db, second) is None


def test_the_link_says_what_it_must(commons_db, oidc):
    link, state = signin.start(commons_db, oidc, "/a-faire", again=True)
    asked = {name: value for name, (value,) in urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).items()}
    row = commons_db.execute("SELECT * FROM signins").fetchone()
    assert link.startswith(f"{ISSUER}/auth?") and asked["state"] == state and asked["code_challenge"] == challenge(row["verifier"])
    assert (asked["code_challenge_method"], asked["prompt"], asked["max_age"], asked["scope"]) == ("S256", "login", "0", "openid")
    assert row["verifier"] not in link and state.encode() not in bytes(row["state_sha256"])


def test_a_round_serves_once_and_only_its_browser(commons_db, oidc):
    _, state = signin.start(commons_db, oidc, "/a-faire")
    for kept in ("", "autre", "é"):
        refused(401, signin.take, commons_db, state, kept)
    refused(401, signin.take, commons_db, "", "")
    assert signin.take(commons_db, state, state)["target"] == "/a-faire"
    refused(401, signin.take, commons_db, state, state)


@pytest.mark.parametrize("changed", [{"iss": "https://ailleurs.test/oidc"}, {"aud": "autre"}, {"aud": ["yah-essai", "autre"]}, {"nonce": "autre"}, {"nonce": None},
                                     {"exp": 1}, {"iat": None}, {"sub": None}, {"sub": ""}, {"auth_time": "hier"}, {"auth_time": 9999999999}])
def test_a_wrong_identity_is_refused(commons_db, oidc, service, camille, changed):
    service.changed = changed
    refused(401, come_back, commons_db, oidc, service)
    assert commons_db.execute("SELECT count(*) AS n FROM sittings").fetchone()["n"] == 0


def test_a_wrong_signature_or_a_silent_service_is_refused(commons_db, oidc, service, camille):
    service.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    refused(401, come_back, commons_db, oidc, service)
    service.key, service.algorithm = "x" * 64, "HS256"
    refused(401, come_back, commons_db, oidc, service)

    def down(*_):
        raise urllib.error.URLError("coupé")
    oidc.transport = down
    refused(401, come_back, commons_db, oidc, service)


def test_only_an_invited_open_account_enters(commons_db, oidc, service, camille):
    token = come_back(commons_db, oidc, service)
    service.changed = {"sub": "inconnu", "email": "camille@exemple.fr"}
    refused(403, come_back, commons_db, oidc, service)
    service.changed = {}
    commons_db.execute("UPDATE accounts SET closed_at = now()")
    refused(403, come_back, commons_db, oidc, service)
    assert signin.sitting(commons_db, token) is None


def test_a_second_factor_is_required(commons_db, oidc, service, camille):
    for acr in (None, "", "urn:logto:acr:autre", [STRONG]):
        service.changed = {"acr": acr}
        refused(403, come_back, commons_db, oidc, service)
    assert STRONG in urllib.parse.unquote(signin.start(commons_db, oidc, "/a-faire")[0])


def test_proving_again_keeps_the_same_account(commons_db, camille):
    now = int(time.time())
    assert signin.open_sitting(commons_db, ISSUER, "camille-1", now, now, camille)
    refused(403, signin.open_sitting, commons_db, ISSUER, "camille-1", now, now, camille + 1)


def test_an_old_proof_opens_nothing(commons_db, oidc, service, camille):
    # Trop vieille, ou sans date : le service a pu rendre une connexion déjà ouverte.
    for at in (int(time.time()) - 60, None):
        service.changed = {"auth_time": at}
        refused(401, come_back, commons_db, oidc, service)


def test_a_sitting_is_not_fresh_for_long(commons_db, camille):
    then = int(time.time()) - signin.FRESH_S - 1
    token = signin.open_sitting(commons_db, ISSUER, "camille-1", then, then)
    assert signin.sitting(commons_db, token).is_fresh is False


def test_keys_are_read_once_and_a_silent_service_blocks_nobody():
    now, seen, answer = [1000.0], [], {"keys": [{**jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": "k1", "alg": "RS256", "use": "sig"}]}

    def read(url, timeout):
        seen.append(url)
        if answer is None:
            raise urllib.error.URLError("muet")
        return answer
    keys = Keys("https://auth.exemple.test/oidc/jwks", read, lambda: now[0])

    def ask(kid, algorithm="RS256", key=KEY):
        try:
            return keys.get_signing_key_from_jwt(jwt.encode({"sub": "x"}, key, algorithm=algorithm, headers={"kid": kid})) and True
        except (OSError, jwt.PyJWTError):
            return False
    assert not ask("k1", "HS256", "k" * 40) and seen == []
    assert ask("k1") and not any(ask("inventee") for _ in range(10)) and len(seen) == 1
    now[0] += 31
    assert not ask("inventee") and len(seen) == 2 and ask("k1")
    answer = None
    now[0] += 700
    assert not any(ask("k1") for _ in range(10)) and len(seen) == 3
