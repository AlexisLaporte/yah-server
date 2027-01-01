"""Le récapitulatif par e-mail : un par heure au plus, ce qui attend la personne et rien d'autre, aucun texte d'échange, et éteint sans réglage."""
import contextvars
import re
import urllib.parse

import pytest
from conftest import ORIGIN, PUSH_KEY, TestKeys
from fastapi.testclient import TestClient
from test_between import coo, linked, two  # noqa: F401
from test_host import enter, online, service  # noqa: F401
from test_humans import go, lit, lou, mare, number, role, said  # noqa: F401
from test_signin import ISSUER
from yah import post
from yah.commons import mailings
from yah.host import create_host
from yah.oidc import Oidc
from yah.push import Push

pytestmark = pytest.mark.usefixtures("lit")


class Box:
    """Un faux service d'envoi."""

    def __init__(self):
        self.sent, self.status = [], 200

    def __call__(self, url, json, headers, timeout, allow_redirects):
        assert url == "https://api.scaleway.com/transactional-email/v1alpha1/regions/fr-par/emails" and headers == {"X-Auth-Token": "clé"} and allow_redirects is False
        self.sent.append(json)
        return type("Answer", (), {"status_code": self.status})()


@pytest.fixture
def box():
    return Box()


@pytest.fixture
def host(online, service, box, monkeypatch):  # noqa: F811
    monkeypatch.setenv("YAH_COMMONS_DATABASE_URL", online.url("yah_commons", online.commons))
    monkeypatch.setenv("YAH_SPACES", str(online.file))
    monkeypatch.setenv("YAH_ASSISTANTS", online.clients)
    mailer = post.Mailer("clé", "projet", "fr-par", "noreply@exemple.test", frozenset(online.accounts.values()), box)
    app = create_host(Oidc(ISSUER, "yah-essai", "s:cret", TestKeys(), service, wants_address=True), Push(PUSH_KEY, transport=lambda **_: None, spawn=lambda work: work()), mailer=mailer)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as opened:
        yield opened


@pytest.fixture
def commons(online):  # noqa: F811
    with online.owner(online.commons) as conn:
        yield conn


@pytest.fixture
def hour(host, online, commons, box):  # noqa: F811
    """Une heure passe : tout ce qui est écrit a assez attendu. Rend les e-mails partis à ce passage."""
    def act(settles=True):
        commons.execute("UPDATE mailings SET tried_at = now() - interval '1 hour' WHERE tried_at IS NOT NULL")
        if settles:
            for one in online.spaces:
                with online.owner(base_of(one)) as conn:
                    conn.execute("UPDATE thread_messages SET at = at - interval '1 hour'")
        before = len(box.sent)
        a_round(host)
        return box.sent[before:]
    return act


@pytest.fixture
def crew(role):  # noqa: F811
    def act():
        role("mare coo", group="mare")
        role("mare web", group="mare", manager="mare coo")
    return act


def a_round(host) -> None:
    """Un passage, comme dans son propre fil d'exécution : l'espace où il est entré ne reste pas ouvert après lui."""
    contextvars.copy_context().run(host.app.app.gate.state.rounds.tick)


def base_of(space) -> str:
    return re.search(r"/(h_\w+)\?", space["database"]).group(1)


def address(commons, online, name, given="camille@exemple.test"):  # noqa: F811
    mailings.keep_address(commons, ISSUER, f"{name}-1", frozenset(online.accounts.values()), given)


def test_what_waits_for_her_and_nothing_else(host, role, hour, crew, commons, online):  # noqa: F811
    crew()
    said(role("mare web", "ask", action="ask", subject="D'avant", text="x", about="avant", options=["Oui", "Non"]))
    address(commons, online, "camille")
    assert hour() == []
    asked = number(said(role("mare web", "ask", action="ask", subject="Bleu <ou> vert ?", text="le détail privé", about="couleur", options=["Bleu", "Vert"])))
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Entre agents", message="x"))
    assert hour(settles=False) == [], "elle vient d'arriver"
    (mail,) = hour()
    assert mail["to"] == [{"email": "camille@exemple.test"}] and mail["subject"] == "yah : 1 tâche à voir"
    assert f"Question · mare web\n  {ORIGIN}/boite/{asked}" in mail["text"] and "Bleu &lt;ou&gt; vert ?" in mail["html"] and f"{ORIGIN}/compte#courriel" in mail["text"]
    for hidden in ("le détail privé", "Entre agents", "D'avant"):
        assert hidden not in mail["text"] and hidden not in mail["html"]
    assert hour() == [], "dite une fois"


def test_what_she_settled_or_read_is_left_out(host, role, hour, crew, commons, online, linked):  # noqa: F811
    crew()
    address(commons, online, "camille")
    hour()
    one, two_ = (number(said(role("mare web", "ask", action="ask", subject=f"Choix {name}", text="x", about=name, options=["Oui", "Non"]))) for name in ("a", "b"))
    linked("camille")
    assert host.post(f"/boite/{one}/reponse", data={"upTo": one, "choice": "0"}, headers={"Origin": ORIGIN}).status_code == 303
    (mail,) = hour()
    assert "Choix b" in mail["text"] and "Choix a" not in mail["text"]
    said(role("mare web", "ask", action="close", id=two_))
    assert hour() == []


def test_a_result_on_what_she_asked(host, role, hour, crew, commons, online, linked):  # noqa: F811
    crew()
    address(commons, online, "camille")
    hour()
    linked("camille")
    one = host.post("/api/roles/mare web/messages", json={"text": "Tailler la haie"}, headers={"Origin": ORIGIN}).json()["id"]
    assert hour() == []
    said(role("mare web", "send", reply_to=one, message="je commence"))
    said(role("mare web", "task", action="update", id=one, status="completed", result="le résultat privé"))
    (mail,) = hour()
    assert mail["text"].count("Tailler la haie") == 1 and "Faite · mare web" in mail["text"] and "le résultat privé" not in mail["text"] + mail["html"]


def test_a_failed_sending_is_said_again_an_hour_later(host, role, hour, crew, commons, online, box):  # noqa: F811
    crew()
    address(commons, online, "camille")
    hour()
    said(role("mare web", "ask", action="ask", subject="Choix", text="x", about="a", options=["Oui", "Non"]))
    box.status = 500
    assert len(hour()) == 1
    a_round(host)
    assert len(box.sent) == 1, "un seul essai par heure"
    box.status = 200
    assert len(hour()) == 1 and hour() == []


def test_a_guest_reads_no_more_than_on_the_page(host, lou, role, hour, commons, online):  # noqa: F811
    address(commons, online, "lou", "lou@exemple.test")
    hour()
    said(role("jardin coo", "send", to="mare web", kind="demande", subject="Venue d'ailleurs", message="x"))
    said(role("mare coo", "send", to="mare web", kind="demande", subject="Entre rôles", message="x"))
    given = number(said(role("mare coo", "send", to="Lou", kind="demande", subject="Choisir la photo", message="texte privé")))
    pair = number(said(role("mare web", "task", action="create", subject="Mise en page")))
    said(role("mare web", "task", action="update", id=pair, turn="Lou", result="bleue ou verte ?"))
    (mail,) = hour()
    assert mail["to"] == [{"email": "lou@exemple.test"}] and mail["subject"] == "yah : 2 tâches à voir"
    assert "Choisir la photo\n  Nouvelle tâche · mare coo · mare, chez Camille" in mail["text"] and "Mise en page\n  À ton tour · mare web" in mail["text"]
    for hidden in ("ailleurs", "Entre rôles", "texte privé", "bleue ou verte", str(given)):
        assert hidden not in mail["text"], hidden
    said(role("mare coo", "send", reply_to=given, message="précision"))
    lou()
    assert hour() == [], "vue sur la page"


def test_a_guest_who_leaves_receives_nothing_more(host, lou, role, go, hour, commons, online):  # noqa: F811
    address(commons, online, "lou", "lou@exemple.test")
    hour()
    said(role("mare coo", "send", to="Lou", kind="demande", subject="Choisir la photo", message="x"))
    assert go("camille", "membres", account=online.accounts["Lou"], group="mare", gesture="retirer").status_code == 303
    assert hour() == []


def test_she_stops_it_and_starts_again_from_that_day(host, service, role, hour, crew, commons, online):  # noqa: F811
    crew()
    address(commons, online, "camille")
    hour()
    said(role("mare web", "ask", action="ask", subject="Pendant l'arrêt", text="x", about="a", options=["Oui", "Non"]))
    enter(host, service, "camille")
    address(commons, online, "camille")

    def change(gesture, origin=ORIGIN):
        return host.post("/compte/courriel", data={"gesture": gesture}, headers={"Origin": origin}).status_code
    assert "camille@exemple.test" in host.get("/compte").text
    assert change("arreter", "https://ailleurs.test") == 403 and change("autre") == 422 and change("arreter") == 303
    assert "Arrêté : aucun e-mail ne part." in host.get("/compte").text and hour() == []
    assert change("reprendre") == 303 and hour() == [] and hour() == []


def test_only_an_address_the_sign_in_vouches_for(host, service, commons, online):  # noqa: F811
    def kept(**claims):
        service.changed = {}
        host.cookies.clear()
        asked = urllib.parse.parse_qs(urllib.parse.urlsplit(host.get("/entrer/aller").headers["location"]).query)
        assert asked["scope"] == ["openid email"]
        service.nonce, service.changed = asked["nonce"][0], {"sub": "camille-1", **claims}
        assert host.get("/entrer/retour", params={"state": asked["state"][0], "code": "c"}).status_code == 303
        return mailings.of(commons, online.accounts["Camille"])["address"]
    assert kept(email="camille@exemple.test", email_verified=True) == "camille@exemple.test"
    for claims in ({"email": "camille@exemple.test", "email_verified": False}, {"email": "camille@exemple.test"}, {}, {"email": "a@b.fr,c@d.fr", "email_verified": True}, {"email": 3, "email_verified": True}):
        assert kept(**claims) is None, claims


def test_it_is_all_or_nothing_and_shut_by_default(monkeypatch):
    for name in post.NAMES:
        monkeypatch.delenv(name, raising=False)
    assert post.from_env() is None
    good = dict(zip(post.NAMES, ("clé-secrète", "projet", "fr-par", "noreply@exemple.test", "1,22")))
    for name, value in good.items():
        monkeypatch.setenv(name, value)
    found = post.from_env()
    assert found.accounts == {1, 22} and "clé-secrète" not in repr(found)
    for name, value in (("YAH_MAIL_KEY", ""), ("YAH_MAIL_TO", "tous"), ("YAH_MAIL_FROM", "yah"), ("YAH_MAIL_REGION", "fr-par/../x")):
        monkeypatch.setenv(name, value)
        with pytest.raises(RuntimeError) as error:
            post.from_env()
        assert "clé-secrète" not in str(error.value)
        monkeypatch.setenv(name, good[name])


def test_an_account_not_named_keeps_no_address(commons, online):  # noqa: F811
    mailings.keep_address(commons, ISSUER, "lou-1", frozenset([online.accounts["Camille"]]), "lou@exemple.test")
    assert mailings.of(commons, online.accounts["Lou"]) is None and mailings.take_hour(commons, online.accounts["Lou"]) is None


def test_a_confidential_title_stays_in_yah(host, role, hour, crew, commons, online):  # noqa: F811
    crew()
    address(commons, online, "camille")
    hour()
    asked = number(said(role("mare web", "ask", action="ask", subject="CONFIDENTIEL : vendre le verger ?", text="x", about="a", options=["Oui", "Non"])))
    (mail,) = hour()
    assert f"Une tâche confidentielle\n  Question · mare web\n  {ORIGIN}/boite/{asked}" in mail["text"] and "verger" not in mail["text"] + mail["html"]


def test_an_address_that_no_longer_serves_is_forgotten(commons, online):  # noqa: F811
    camille, lou_ = online.accounts["Camille"], online.accounts["Lou"]
    for name in ("camille", "lou"):
        address(commons, online, name)
    mailings.forget_others(commons, frozenset([camille]))
    assert mailings.of(commons, camille)["address"] and mailings.of(commons, lou_)["address"] is None
    commons.execute("UPDATE accounts SET closed_at = now() WHERE id = %s", (camille,))
    mailings.forget_others(commons, frozenset([camille]))
    assert mailings.of(commons, camille)["address"] is None


def test_a_task_opened_alone_is_told_without_its_group(host, linked, role, coo, hour, commons, online, monkeypatch):  # noqa: F811
    monkeypatch.setenv("YAH_PLACES", "1")
    address(commons, online, "lou", "lou@exemple.test")
    role("jardin coo", group="jardin")
    role("jardin semis", group="jardin", manager="jardin coo")
    one = number(said(role("jardin coo", "send", to="jardin semis", kind="demande", subject="Choisir les tomates", message="Trois au plus")))
    linked("camille")
    host.post("/groupes/taches", data={"account": online.accounts["Lou"], "id": one, "gesture": "ouvrir", "upTo": host.get(f"/api/tasks/{one}").json()["upTo"]}, headers={"Origin": ORIGIN})
    hour()
    said(role("jardin semis", "task", action="update", id=one, turn="Lou", result="Noire ou rose ?"))
    [mail] = hour()
    assert "Choisir les tomates\n  À ton tour · un agent · chez Camille" in mail["text"] and "jardin" not in mail["text"] and "Noire" not in mail["text"]
    assert hour() == []
