"""Inviter une personne dans un groupe par un lien : tout ce qu'il faut pour entrer, et chaque façon d'être refusé."""
import contextvars
import re
import threading
import urllib.parse

import pytest
from conftest import ORIGIN, sid
from test_host import as_machine, calm, enter, host, online, rpc, service, token  # noqa: F401
from yah import entry_page, humans, ui_invite
from yah.commons import entries
from yah.forms import Inside
from yah.host import COOKIE

ADDRESS = "sam@exemple.test"
HEAD = {"Origin": ORIGIN}
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605 Version/19.0 Mobile/15E148 Safari/604.1"


@pytest.fixture(autouse=True)
def lit(monkeypatch):
    monkeypatch.setenv("YAH_HUMANS", "1")
    monkeypatch.setenv("YAH_INVITATIONS", "1")


@pytest.fixture
def mare(host, online):  # noqa: F811
    first = as_machine(online, "camille", **{"Yah-Role": "chef", "Yah-Session": sid(), "If-None-Match": "*"})
    for group in ("mare", "jardin"):
        assert host.put(f"/m/camille/projects/{group}", json={"status": "active", "folder": None}, headers=first).status_code == 200
        assert host.put(f"/m/camille/actors/{group} coo", json={"group": group, "manager": None, "status": "active"}, headers=first).status_code == 200


@pytest.fixture
def path(host, online, service, mare):  # noqa: F811
    return Path(host, online, service)


class Path:
    def __init__(self, host, online, service):  # noqa: F811
        self.host, self.online, self.service = host, online, service

    def commons(self, sql, *given):
        with self.online.owner(self.online.commons) as conn:
            done = conn.execute(sql, given)
            return done.fetchall() if done.description else None

    def space(self, sql):
        with self.online.owner(urllib.parse.urlsplit(self.online.spaces[0]["database"]).path[1:]) as conn:
            return conn.execute(sql).fetchall()

    def sweep(self):
        contextvars.copy_context().run(entry_page.Sweep(self.host.app.app.gate.state.pool, Inside(self.host.app.app.spaces)).tick)

    def links(self):
        return len(self.commons("SELECT 1 FROM links WHERE cut_at IS NULL"))

    def as_camille(self):
        calm(self.host)
        enter(self.host, self.service, "camille")

    def invite(self, address=ADDRESS, group="mare"):
        self.as_camille()
        return self.host.post("/groupes/invitations", data={"group": group, "address": address}, headers=HEAD)

    def link(self, **given) -> str:
        made = self.invite(**given)
        assert made.status_code == 200, made.text
        return re.search(r"/invitation#([\w-]{43})<", made.text).group(1)

    def read(self, secret):
        return self.host.post("/invitation", json={"secret": secret}, headers=HEAD)

    def leave(self, secret, is_new=True):
        if is_new:
            self.host.cookies.clear()
        calm(self.host)
        assert self.read(secret).status_code == 200
        gone = self.host.get("/invitation/aller")
        return urllib.parse.parse_qs(urllib.parse.urlsplit(gone.headers["location"]).query)

    def back(self, asked, sub="sam-1", email=ADDRESS, code="c", **more):
        self.service.nonce, self.service.changed = asked["nonce"][0], {"sub": sub, "email": email, "email_verified": True, **more}
        return self.host.get("/entrer/retour", params={"state": asked["state"][0], "code": code})

    def arrive(self, secret, **more):
        return self.back(self.leave(secret), **more)

    def name(self, name="Sam", **more):
        return self.host.post("/invitation/nom", data={"name": name}, headers={**HEAD, "User-Agent": PHONE}, **more)


def is_refused(answer) -> bool:
    return answer.status_code == 403 and ui_invite.REFUSED in answer.text


def test_the_whole_way(path):
    secret = path.link()
    page = path.host.get("/projet/mare?voir=equipe").text
    assert ADDRESS in page and "invitée, jusqu" in page
    asked = path.leave(secret)
    assert (asked["scope"], asked["first_screen"], asked["prompt"]) == (["openid email"], ["register"], ["login"]) and ADDRESS not in str(asked)
    back = path.back(asked)
    assert back.headers["location"] == "/invitation/nom" and COOKIE not in path.host.cookies
    # Connectée, elle n'est encore ni créée ni entrée : le bouton est à elle.
    assert len(path.commons("SELECT 1 FROM accounts")) == 2 and "Entrer dans le groupe mare de Camille" in path.host.get("/invitation/nom").text
    entered = path.name()
    assert entered.status_code == 303 and entered.headers["location"].startswith("/groupes/chez?"), entered.text
    assert "mare" in path.host.get(entered.headers["location"]).text and COOKIE in path.host.cookies
    assert path.host.get("/a-faire").headers["location"] == "/groupes"
    row = path.commons("SELECT * FROM entries")[0]
    assert row["entered_at"] and row["address"] is row["issuer"] is row["sub"] is row["arrival_sha256"] is None
    assert [one["group_name"] for one in path.space("SELECT group_name FROM humans WHERE left_at IS NULL")] == ["mare"]
    # L'avis est chez Camille, et Sam ne le voit pas.
    assert "Est-ce bien" not in path.host.get(entered.headers["location"]).text
    path.as_camille()
    todos = path.host.get("/api/todos").text
    assert "Est-ce bien Sam qui vient d'entrer dans" in todos and '"isOwn":true' in todos
    notice = path.host.get(f"/boite/{path.space("SELECT id FROM threads WHERE assignee_key = 'personne'")[0]['id']}").text
    assert "yah" in notice and "sans rôle" not in notice and f'<a href="{ORIGIN}/projet/mare?voir=equipe"' in notice
    page = path.host.get("/projet/mare?voir=equipe").text
    assert "Safari sur iPhone, d'après son navigateur" in page and ADDRESS not in page
    assert is_refused_json(path.read(secret))


def is_refused_json(answer) -> bool:
    return (answer.status_code, answer.json()["detail"]) == (403, entries.REFUSED)


def test_taking_out_shuts_at_once(path):
    path.arrive(path.link())
    where = path.name().headers["location"]
    hers = dict(path.host.cookies)
    path.as_camille()
    account = path.commons("SELECT used_by FROM entries")[0]["used_by"]
    out = path.host.post("/groupes/membres", data={"account": account, "group": "mare", "gesture": "retirer", "from": "equipe"}, headers=HEAD)
    assert out.headers["location"] == "/projet/mare?voir=equipe"
    path.host.cookies.clear()
    path.host.cookies.update(hers)
    assert path.host.get(where).status_code == 404
    # Le lien né de l'invitation part avec le dernier groupe.
    assert path.links() == 0 and "Camille" not in path.host.get("/personnes").text


def test_the_link_stays_with_another_group(path):
    lou = path.online.accounts["Lou"]
    for group in ("mare", "jardin"):
        path.arrive(path.link(group=group), sub="lou-1")
        assert path.name("Lou").status_code == 303
    for group, left in (("mare", 1), ("jardin", 0)):
        path.as_camille()
        path.host.post("/groupes/membres", data={"account": lou, "group": group, "gesture": "retirer"}, headers=HEAD)
        path.sweep()
        assert path.links() == left


def test_a_link_that_was_there_before_stays(path):
    lou = path.online.accounts["Lou"]
    path.commons("INSERT INTO links (asker, asked, accepted_at) VALUES (%s, %s, now())", path.online.accounts["Camille"], lou)
    path.arrive(path.link(), sub="lou-1")
    path.name("Lou")
    path.as_camille()
    path.host.post("/groupes/membres", data={"account": lou, "group": "mare", "gesture": "retirer"}, headers=HEAD)
    path.sweep()
    assert path.links() == 1


def test_an_entry_never_finished_leaves_no_link(path, monkeypatch):
    path.arrive(path.link())
    monkeypatch.setattr(humans, "add", lambda *_: (_ for _ in ()).throw(entry_page.BUSY[0]("coupé")))
    assert path.name().status_code == 503
    path.sweep()
    assert path.links() == 1
    path.commons("UPDATE entries SET expires_at = now()")
    path.sweep()
    assert path.links() == 0


def test_an_existing_person_enters_with_their_account(path):
    path.arrive(path.link(), sub="lou-1")
    assert 'value="Lou"' in path.host.get("/invitation/nom").text
    assert path.name("Lou").status_code == 303 and len(path.commons("SELECT 1 FROM accounts")) == 2
    path.arrive(path.link(group="jardin"), sub="lou-1")
    assert path.name("Lou").status_code == 303 and len(path.commons("SELECT 1 FROM links")) == 1


@pytest.mark.parametrize("wrong", [{"email": "autre@exemple.test"}, {"email_verified": False}, {"sub": "camille-1"}])
def test_who_is_not_the_invited_person_is_refused(path, wrong):
    secret = path.link()
    asked = path.leave(secret)
    path.service.nonce = asked["nonce"][0]
    path.service.changed = {"sub": "sam-1", "email": ADDRESS, "email_verified": True, **wrong}
    assert is_refused(path.host.get("/entrer/retour", params={"state": asked["state"][0], "code": "c"}))
    assert is_refused(path.name()) and len(path.commons("SELECT 1 FROM accounts")) == 2


def test_no_second_factor_or_an_old_proof_does_not_enter(path):
    secret = path.link()
    assert path.arrive(secret, acr=None).headers["location"] == "/invitation"
    assert is_refused(path.arrive(secret, auth_time=1))
    assert path.back(path.leave(secret), code="").headers["location"] == "/invitation"
    assert is_refused(path.name())


@pytest.mark.parametrize("ends", ["UPDATE entries SET cancelled_at = now()", "UPDATE entries SET expires_at = now()",
                                  "UPDATE accounts SET closed_at = now() WHERE name = 'Camille'"])
def test_everything_is_read_again_at_each_step(path, ends):
    secret = path.link()
    asked = path.leave(secret)
    path.commons(ends)
    assert is_refused_json(path.read(secret)) and is_refused(path.host.get("/invitation/aller")) and is_refused(path.back(asked))
    path.commons("UPDATE entries SET cancelled_at = NULL, expires_at = now() + interval '1 day'")
    path.commons("UPDATE accounts SET closed_at = NULL")
    path.arrive(secret)
    path.commons(ends)
    assert is_refused(path.name()) and len(path.commons("SELECT 1 FROM accounts")) == 2


def test_an_archived_group_or_a_made_up_secret_says_the_same(path):
    secret = path.link()
    path.space("UPDATE projects SET status = 'archived' WHERE name = 'mare' RETURNING 1")
    assert is_refused_json(path.read(secret)) and is_refused_json(path.read("x" * 43)) and is_refused_json(path.read(""))
    assert is_refused_json(path.host.post("/invitation", content=b'{"secret": "\\ud800"}', headers=HEAD))
    assert is_refused_json(path.host.post("/invitation", content=b"[1", headers=HEAD))


def test_a_reload_keeps_the_link(path):
    path.leave(path.link())
    assert path.read("").json() == {"inviter": "Camille", "group": "mare", "next": "/invitation/aller"}


def test_cancelling_and_inviting_again(path):
    first = path.link()
    second = path.link(address=" SAM@exemple.test")
    assert is_refused_json(path.read(first)) and path.read(second).status_code == 200
    number = path.commons("SELECT max(id) AS id FROM entries")[0]["id"]
    enter(path.host, path.service, "lou")
    assert path.host.post("/groupes/invitations/annuler", data={"id": number}, headers=HEAD).status_code == 409
    path.as_camille()
    assert path.host.post("/groupes/invitations/annuler", data={"id": number}, headers=HEAD).headers["location"] == "/projet/mare?voir=equipe"
    assert is_refused_json(path.read(second)) and {row["address"] for row in path.commons("SELECT address FROM entries")} == {None}


def test_a_cut_between_the_two_bases_is_taken_up_again(path, monkeypatch):
    secret = path.link()
    path.arrive(secret)
    real = humans.add
    monkeypatch.setattr(humans, "add", lambda *_: (_ for _ in ()).throw(entry_page.BUSY[0]("coupé")))
    assert path.name().status_code == 503 and len(path.commons("SELECT 1 FROM accounts")) == 3
    monkeypatch.setattr(humans, "add", real)
    done = entries.finish
    monkeypatch.setattr(entries, "finish", lambda *_: (_ for _ in ()).throw(RuntimeError("coupé")))
    with pytest.raises(RuntimeError):
        path.name()
    monkeypatch.setattr(entries, "finish", done)
    # Le lien rouvert, le même compte reprend ; un autre, non.
    assert is_refused(path.arrive(secret, sub="autre-1"))
    path.arrive(secret)
    assert path.name().status_code == 303 and len(path.commons("SELECT 1 FROM accounts")) == 3
    assert len(path.space("SELECT 1 FROM threads WHERE assignee_key = 'personne'")) == 1


def test_cancelling_a_half_entry_undoes_it(path, monkeypatch):
    path.arrive(path.link())
    monkeypatch.setattr(entries, "finish", lambda *_: (_ for _ in ()).throw(RuntimeError("coupé")))
    with pytest.raises(RuntimeError):
        path.name()
    path.as_camille()
    path.host.post("/groupes/invitations/annuler", data={"id": path.commons("SELECT id FROM entries")[0]["id"]}, headers=HEAD)
    assert not path.space("SELECT 1 FROM humans WHERE left_at IS NULL") and not path.commons("SELECT 1 FROM links WHERE cut_at IS NULL")


def test_cancelled_while_entering_does_not_stay(path, monkeypatch):
    path.arrive(path.link())
    real = humans.add

    def add(*given):
        real(*given)
        path.commons("UPDATE entries SET cancelled_at = now()")
    monkeypatch.setattr(humans, "add", add)
    assert is_refused(path.name()) and not path.space("SELECT 1 FROM humans WHERE left_at IS NULL")


def test_two_at_once_make_one_entry(path):
    path.arrive(path.link())
    given, seen = dict(path.host.cookies), []

    def go():
        seen.append(path.host.request("POST", "/invitation/nom", data={"name": "Sam"}, headers={**HEAD, "Cookie": "; ".join(f"{a}={b}" for a, b in given.items())}).status_code)
    both = [threading.Thread(target=go) for _ in range(2)]
    [one.start() for one in both]
    [one.join() for one in both]
    assert 303 in seen and set(seen) <= {303, 403}, seen
    assert len(path.commons("SELECT 1 FROM accounts")) == 3 and len(path.space("SELECT 1 FROM humans WHERE left_at IS NULL")) == 1
    assert len(path.space("SELECT 1 FROM threads WHERE assignee_key = 'personne'")) == 1


@pytest.mark.parametrize("name", ["Camille", "çamille", "CAMILLE", "Mare Coo", "mare-coo", "Personne", "", "x" * 41, "...",
                                  "Cаmille", "Camılle", "CamiIle", "Cam1lle", "mare c0o", "yah", "Yah", "Sam ✓", "𝐂amille"])
def test_a_name_that_could_be_someone_else_is_refused(path, name):
    path.arrive(path.link())
    answer = path.name(name)
    assert answer.status_code == 422 and "Choisis un autre nom" in answer.text and len(path.commons("SELECT 1 FROM accounts")) == 2
    assert path.name("Sam").status_code == 303


def test_inviting_asks_who_you_are_and_keeps_the_form(path):
    path.as_camille()
    path.commons("UPDATE sittings SET authenticated_at = now() - interval '1 hour'")
    sent = path.host.post("/groupes/invitations", data={"group": "mare", "address": ADDRESS}, headers=HEAD)
    assert sent.headers["location"] == "/entrer?vers=/groupes/inviter" and not path.commons("SELECT 1 FROM entries")
    kept = path.host.get("/groupes/inviter").text
    assert f'value="{ADDRESS}"' in kept and 'value="mare"' in kept


def test_what_cannot_be_invited(path):
    assert path.invite(address="pas une adresse").status_code == 422 and path.invite(group="inconnu").status_code == 404
    enter(path.host, path.service, "lou")
    assert path.host.post("/groupes/invitations", data={"group": "mare", "address": ADDRESS}, headers=HEAD).status_code == 404
    path.as_camille()
    for n in range(entries.LIVE_MAX):
        assert path.host.post("/groupes/invitations", data={"group": "mare", "address": f"a{n}@exemple.test"}, headers=HEAD).status_code == 200
    assert path.host.post("/groupes/invitations", data={"group": "mare", "address": ADDRESS}, headers=HEAD).status_code == 429


def test_an_address_is_forgotten_even_if_nobody_comes_back(path):
    path.link()
    path.commons("UPDATE entries SET expires_at = now()")
    path.sweep()
    assert path.commons("SELECT address FROM entries") == [{"address": None}]


def test_the_page_of_the_link_tells_nothing_outside(path):
    page = path.host.get("/invitation")
    assert page.headers["referrer-policy"] == "no-referrer" and not re.search(r'(src|href)="https?:', page.text)
    assert path.host.post("/invitation", json={"secret": "x"}, headers={"Origin": "https://ailleurs.test"}).status_code == 403
    assert 429 in {path.read("x").status_code for _ in range(30)}


@pytest.mark.parametrize("name", ["YAH_HUMANS", "YAH_INVITATIONS"])
def test_unlit_everything_is_shut(path, monkeypatch, name):
    secret = path.link()
    asked = path.leave(secret)
    monkeypatch.delenv(name)
    assert is_refused(path.back(asked)) and path.name().status_code == 404 and path.host.get("/invitation").status_code == 404
    assert path.read(secret).status_code == 404 and path.host.get("/invitation/aller").status_code == 404
    path.as_camille()
    assert path.host.post("/groupes/invitations", data={"group": "mare", "address": ADDRESS}, headers=HEAD).status_code == 404
    assert "/groupes/invitations" not in path.host.get("/projet/mare?voir=equipe").text


def test_an_account_nobody_invited_opens_nothing(path):
    before = path.commons("SELECT (SELECT count(*) FROM accounts) AS a, (SELECT count(*) FROM identities) AS i, (SELECT count(*) FROM sittings) AS s")
    asked = urllib.parse.parse_qs(urllib.parse.urlsplit(path.host.get("/entrer/aller").headers["location"]).query)
    assert path.back(asked, sub="inconnu-1").status_code == 403 and COOKIE not in path.host.cookies
    assert before == path.commons("SELECT (SELECT count(*) FROM accounts) AS a, (SELECT count(*) FROM identities) AS i, (SELECT count(*) FROM sittings) AS s")


def test_an_assistant_without_an_invitation_writes_nothing(path):
    count = "SELECT (SELECT count(*) FROM accounts) AS a, (SELECT count(*) FROM identities) AS i, (SELECT count(*) FROM assistants) AS s, (SELECT count(*) FROM entries) AS e"
    before = path.commons(count)
    assert rpc(path.host, "tools/list", token(sub="inconnu-1")).status_code == 401 and path.commons(count) == before


def test_the_browser_is_never_copied():
    assert entry_page.device(PHONE) == "Safari sur iPhone" and entry_page.device("<script>") == "appareil inconnu"


# ---------- Depuis l'application (members_page.py) ----------

@pytest.fixture
def app(path, monkeypatch):
    monkeypatch.setenv("YAH_PLACES", "1")
    path.as_camille()
    return lambda gesture, **given: path.host.post(f"/api/membres/{gesture}", json=given, headers=HEAD)


def test_the_application_invites_the_same_way(path, app):
    assert path.host.get("/api/membres").json()["canInvite"] is True
    made = app("inviter", group="mare", address=ADDRESS)
    assert made.status_code == 200 and "no-store" in made.headers["cache-control"], made.text
    body = made.json()
    assert [(one["group"], one["address"], one["expiresAt"]) for one in body["invited"]] == [("mare", ADDRESS, body["until"])]
    # Le lien ne se relit pas ; il fait entrer comme intervenant, dans ce groupe seul.
    assert "link" not in path.host.get("/api/membres").json()
    path.arrive(body["link"].split("/invitation#")[1])
    assert path.name().status_code == 303
    path.as_camille()
    after = path.host.get("/api/membres").json()
    assert after["invited"] == [] and [[(each["group"], each["place"]) for each in one["groups"]] for one in after["members"]] == [[("mare", "intervenant")]]


def test_the_application_cancels(path, app):
    body = app("inviter", group="mare", address=ADDRESS).json()
    number = body["invited"][0]["id"]
    assert app("annuler", id=number).json()["invited"] == [] and app("annuler", id=number).status_code == 409
    assert path.read(body["link"].split("#")[1]).status_code == 403


def test_the_application_is_refused_what_the_form_is(path, app, monkeypatch):
    assert app("inviter", group="mare", address="pas une adresse").status_code == 422 and app("inviter", group="inconnu", address=ADDRESS).status_code == 404
    assert path.host.post("/api/membres/inviter", json={"group": "mare", "address": ADDRESS}, headers={"Origin": "https://ailleurs.test"}).status_code == 403
    path.commons("UPDATE sittings SET authenticated_at = now() - interval '1 hour'")
    old = app("inviter", group="mare", address=ADDRESS)
    assert (old.status_code, old.headers["yah-reason"]) == (403, "connexion-recente") and not path.commons("SELECT 1 FROM entries")
    enter(path.host, path.service, "lou")
    assert app("inviter", group="mare", address=ADDRESS).status_code in (404, 409) and app("annuler", id=1).status_code == 409
    path.as_camille()
    monkeypatch.delenv("YAH_INVITATIONS")
    assert app("inviter", group="mare", address=ADDRESS).status_code == 404 and app("annuler", id=1).status_code == 404
    assert path.host.get("/api/membres").json()["canInvite"] is False
