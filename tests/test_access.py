"""L'accès à l'API, et les bornes d'un texte."""
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from conftest import assertion, based_on, seat, text
from yah.access import Access
from yah.oidc import Keys


def test_requests_without_a_known_token_are_refused(app_client, machines):
    assert app_client.get("/projects", headers={"Cf-Access-Jwt-Assertion": assertion()}).status_code == 401
    faux = {"Authorization": "Bearer faux", "Cf-Access-Jwt-Assertion": assertion()}
    assert app_client.get("/projects", headers=faux).json()["detail"] == "jeton inconnu ou révoqué"


def test_requests_that_did_not_pass_cloudflare_access_are_refused(app_client, machines):
    bearer = {"Authorization": f"Bearer {machines['portable'].token}"}
    assert app_client.get("/projects", headers=bearer).status_code == 401
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for bad in (assertion(key=other_key), assertion(audience="autre"), assertion(issuer="https://autre.example"),
                assertion(expires_in=-120), "pas-un-jwt"):
        answer = app_client.get("/projects", headers={**bearer, "Cf-Access-Jwt-Assertion": bad})
        assert answer.status_code == 401 and "Cloudflare Access" in answer.json()["detail"], bad
    assert app_client.get("/health").status_code == 200


def test_a_write_needs_a_session_header(machines):
    answer = machines["serveur"].call("PUT", "/projects/harness", role="x", headers=based_on(None),
                                    json={"status": "active", "folder": None})
    assert answer.status_code == 400


def test_a_text_is_bounded(machines):
    vps = machines["serveur"]
    seat(vps, "harness", "yah cto")
    assert text(vps, "/projects/harness/brief", "x" * (256 * 1024 + 1)).status_code == 422
    refused = text(vps, "/actors/yah%20cto/card", "é" * 8001)
    assert refused.status_code == 422 and "8 000 caractères au plus" in refused.text
    assert text(vps, "/actors/yah%20cto/card", "-----BEGIN PRIVATE KEY-----").status_code == 422


def test_a_mute_cloudflare_refuses_without_an_error():
    def read(url, timeout):
        raise TimeoutError
    with pytest.raises(jwt.PyJWKClientError):
        Access("https://equipe.cloudflareaccess.com", "a", Keys("https://equipe.cloudflareaccess.com/certs", read)).verify(assertion())
