"""La PWA et ses notifications : fichiers servis sans identification, inscription d'un appareil par la
personne, une demande poussée à chaque appareil quand elle lui arrive (hors pause), un appareil disparu oublié."""
import hashlib
import json

import pytest
from pywebpush import WebPushException

import conftest
from conftest import ORIGIN, PUSHED, assertion
from test_threads import BAND, call, on, start, crew  # noqa: F401 (fixture)

DEVICE = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "expirationTime": None,
          "keys": {"p256dh": "BCdefghij-_", "auth": "klmn_op"}, "label": "Chrome Android"}


def as_person(origin=ORIGIN):
    return {"Cf-Access-Jwt-Assertion": assertion(email="camille@exemple.fr", sub="u-1"), "Origin": origin}


@pytest.fixture(autouse=True)
def nothing_pushed():
    PUSHED.clear()
    yield
    PUSHED.clear()


def test_the_app_files_are_served_behind_access(app_client):
    assert app_client.get("/sw.js").status_code == 401
    app_client.headers["Cf-Access-Jwt-Assertion"] = assertion(email="camille@exemple.fr", sub="u-1")
    manifest = app_client.get("/manifest.webmanifest")
    assert manifest.status_code == 200 and manifest.headers["content-type"] == "application/manifest+json"
    assert json.loads(manifest.content)["start_url"] == "/a-faire"
    for path in ("/sw.js", "/push.js"):
        answer = app_client.get(path)
        assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/javascript")
    assert app_client.get("/icon-512.png").content[:4] == b"\x89PNG"


def test_pages_load_the_one_script_of_yah_and_nothing_else(app_client):
    page = app_client.get("/reglages", headers=as_person())
    policy = page.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy and "'unsafe-inline'" not in policy.split("style-src")[0]
    assert '<script src="/push.js" defer></script>' in page.text and 'rel="manifest"' in page.text
    assert 'id="push" data-key="B' in page.text


def test_a_demand_to_the_person_is_pushed_to_each_device(app_client, crew):
    vps = crew["serveur"]
    assert app_client.post("/push/subscriptions", json=DEVICE, headers=as_person()).status_code == 201
    key = {"Idempotency-Key": "6b0e0a55-2f0b-4e43-9d0f-0d8a5a3c1f11"}
    sent = [start(vps, "personne", subject="Mettre en ligne ?", options=["Oui", "Non"], headers=key)["id"] for _ in range(2)][0]
    (push,) = PUSHED
    assert push["subscription_info"] == {"endpoint": DEVICE["endpoint"], "keys": DEVICE["keys"]}
    assert json.loads(push["data"]) == {"title": "Demande · yah cto", "body": "Mettre en ligne ?",
                                        "url": f"/boite/{sent}", "tag": f"yah-{sent}"}
    assert push["vapid_claims"] == {"sub": "https://yah.test"}
    # Une nouvelle n'attend pas de réponse : pas de notification.
    start(vps, "personne", kind="info", subject="Fini")
    # Ni un message de plus, ni sa propre réponse, ni ce qu'elle tape à l'invite.
    more = call(vps, "POST", f"/threads/{sent}/messages", text="une précision").json()["last"]["id"]
    assert call(vps, "POST", f"/threads/{sent}/messages", None, BAND, choice=0, upTo=more).status_code == 201
    start(vps, "yah cto", headers={"Yah-Channel": "invite"})
    assert len(PUSHED) == 1
    # Rouverte, ou passée par un rôle, elle lui arrive de nouveau.
    call(vps, "POST", f"/threads/{sent}/reopen", text="Un point a changé")
    other = start(vps, "yah cto", role="yah client", blocking=True)["id"]
    on(vps, other, method="PATCH", assignee="personne")
    assert [json.loads(one["data"])["title"] for one in PUSHED[1:]] == ["Demande · yah cto", "Bloqué · yah client"]


def test_nothing_is_pushed_during_the_pause(app_client, crew):
    app_client.post("/push/subscriptions", json=DEVICE, headers=as_person())
    assert app_client.post("/reglages/pause", data={"action": "on"}, headers=as_person(),
                           follow_redirects=False).status_code == 303
    start(crew["serveur"], "personne", blocking=True)
    assert PUSHED == []


def test_a_device_gone_from_its_push_service_is_forgotten(app_client, crew, monkeypatch):
    app_client.post("/push/subscriptions", json=DEVICE, headers=as_person())

    class Gone:
        status_code = 410

    def refuse(**_):
        raise WebPushException("disparu", response=Gone())
    monkeypatch.setattr(app_client.app.state.push, "transport", refuse)
    start(crew["serveur"], "personne", options=["a", "b"])
    test = app_client.post("/push/test", json={"endpoint": DEVICE["endpoint"]}, headers=as_person())
    assert test.status_code == 404


def test_subscribing_is_a_gesture_of_the_person_from_yah(app_client):
    assert app_client.post("/push/subscriptions", json=DEVICE, headers={"Origin": ORIGIN}).status_code == 401
    assert app_client.post("/push/subscriptions", json=DEVICE,
                           headers=as_person("https://ailleurs.exemple")).status_code == 403
    for url in ("http://fcm.googleapis.com/x", "https://169.254.169.254/latest", "https://fcm.googleapis.com.evil.net/x",
                "https://fcm.googleapis.com:8443/x", "https://u@fcm.googleapis.com/x", "https://localhost/x",
                "https://127.0.0.1\\.push.apple.com/", "https://a%2f.push.apple.com/", "https://.push.apple.com/", "https://web.push\t.apple.com/x",
                "https://web.push.apple.com\n/x", "https://web.push.apple.com/ x"):
        bad = {**DEVICE, "endpoint": url}
        assert app_client.post("/push/subscriptions", json=bad, headers=as_person()).status_code == 422, url
    apple = {**DEVICE, "endpoint": "https://web.push.apple.com/QOx"}
    assert app_client.post("/push/subscriptions", json=apple, headers=as_person()).status_code == 201
    assert app_client.post("/push/subscriptions", json=DEVICE, headers=as_person()).status_code == 201
    test = app_client.post("/push/test", json={"endpoint": DEVICE["endpoint"]}, headers=as_person())
    assert test.status_code == 200 and json.loads(PUSHED[0]["data"])["title"] == "yah · essai"
    removed = app_client.post("/push/subscriptions/remove", json={"endpoint": DEVICE["endpoint"]}, headers=as_person())
    assert removed.json() == {"removed": 1}


def test_without_a_key_nothing_is_sent(app_database):
    from fastapi.testclient import TestClient
    from yah.app import create_app
    from yah.entry import ByAccess
    from yah.push import Push
    app = create_app(app_database, entry=ByAccess(conftest.ACCESS, conftest.PEOPLE), notifier=Push(None))
    with TestClient(app) as client:
        assert client.post("/push/subscriptions", json=DEVICE, headers=as_person()).status_code == 503
        assert 'data-key=""' in client.get("/reglages", headers=as_person()).text


def test_a_refused_device_is_said_and_taken_out_from_another(app_client, crew, monkeypatch):  # noqa: F811
    app_client.post("/push/subscriptions", json=DEVICE, headers=as_person())

    def devices():
        answer = app_client.get("/api/settings", headers=as_person())
        assert DEVICE["endpoint"] not in answer.text and DEVICE["keys"]["auth"] not in answer.text
        return answer.json()["devices"]
    (one,) = devices()
    assert (one["id"], one["label"], one["lastSentAt"], one["isRefused"]) == (hashlib.sha256(DEVICE["endpoint"].encode()).hexdigest(), "Chrome Android", None, False)

    class Refusal:
        status_code = 403

    def refuse(**_):
        raise WebPushException("autre clé", response=Refusal())
    monkeypatch.setattr(app_client.app.state.push, "transport", refuse)
    start(crew["serveur"], "personne", options=["a", "b"])
    assert [each["isRefused"] for each in devices()] == [True]
    for bad in ({}, {"id": "x"}, {"id": one["id"], "endpoint": DEVICE["endpoint"]}):
        assert app_client.post("/push/subscriptions/remove", json=bad, headers=as_person()).status_code == 422
    assert app_client.post("/push/subscriptions/remove", json={"id": one["id"]}, headers=as_person()).json() == {"removed": 1} and devices() == []
