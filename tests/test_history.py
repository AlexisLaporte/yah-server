"""L'historique : l'ordre et les pages, les filtres, la recherche par mots, ce qu'une session y trouve, et la page de la personne."""
import re

import psycopg
import pytest

from conftest import quoted, seat
from test_manage import get
from test_threads import INVITE, call, crew, on, start  # noqa: F401 (crew : une fixture)

from yah.history import PLAIN, plain


def done(machine, to, role="yah cto", result="fait", status="faite", **fields):
    number = start(machine, to, role, **fields)["id"]
    answer = on(machine, number, "/close", to, status=status, result=result)
    assert answer.status_code == 200, answer.text
    return number


def history(machine, role="chief alpha", **wanted):
    query = "&".join(f"{name}={quoted(str(value))}" for name, value in wanted.items())
    answer = call(machine, "GET", f"/history?{query}", role)
    assert answer.status_code == 200, answer.text
    return answer.json()


def ids(found):
    return [one["id"] for one in found["threads"]]


@pytest.fixture
def past(crew):  # noqa: F811
    """Dans l'ordre : close entre rôles, info, à soi, tapée par la personne, question à la personne, abandonnée ailleurs, ouverte."""
    laptop = crew["portable"]
    seat(laptop, "vitrine", "vitrine cto")
    made = {"roles": done(laptop, "yah client", subject="Copier la base de données", text="Avant le retrait des tables", result="Copie prouvée")}
    made["info"] = start(laptop, "yah client", kind="info", subject="Relève terminée", text="Rien à signaler sur les factures")["id"]
    made["self"] = done(laptop, "yah cto", subject="Écrire l'aide", text=None)
    made["typed"] = start(laptop, "yah cto", headers=INVITE, subject="Continue", text="Continue")["id"]
    assert on(laptop, made["typed"], "/close", status="faite", result="Fini").status_code == 200
    made["asked"] = start(laptop, "personne", subject="On publie ?", options=["Oui", "Non"])["id"]
    with_band = call(laptop, "POST", f"/threads/{made['asked']}/messages", headers={"Yah-Channel": "bandeau"}, text="Oui, demain", choice=0, upTo=made["asked"])
    assert with_band.status_code == 201, with_band.text
    made["dropped"] = done(laptop, "vitrine cto", "chief alpha", subject="Refaire la vitrine", status="abandonnee", result="Inutile")
    made["open"] = start(laptop, "yah client", subject="Encore ouverte")["id"]
    return laptop, made


def test_what_is_over_comes_newest_first_by_pages(past):
    laptop, made = past
    whole = history(laptop)
    assert ids(whole) == [made[name] for name in ("dropped", "asked", "typed", "self", "info", "roles")] and whole["next"] is None
    said = {one["id"]: one["result"] for one in whole["threads"]}
    assert said[made["roles"]] == "Copie prouvée" and said[made["info"]] == "Rien à signaler sur les factures"
    assert said[made["asked"]] == "Oui, demain"
    pages, before = [], None
    while True:
        one = history(laptop, limit=2, **({"before": before} if before else {}))
        pages.append(ids(one))
        if (before := one["next"]) is None:
            break
    assert [len(one) for one in pages] == [2, 2, 2] and sum(pages, []) == ids(whole)
    # Rouverte, une demande sort de l'historique.
    assert call(laptop, "POST", f"/threads/{made['roles']}/reopen", text="encore").status_code == 200
    assert made["roles"] not in ids(history(laptop))


def test_filters(past):
    laptop, made = past
    for wanted, names in (({"family": "roles"}, ("dropped", "info", "roles")), ({"family": "self"}, ("self",)),
                          ({"family": "person"}, ("asked", "typed")), ({"group": "vitrine"}, ("dropped",)),
                          ({"status": "faite", "family": "roles"}, ("roles",)), ({"actor": "Yah Client"}, ("info", "roles")),
                          ({"actor": "personne", "group": "harness"}, ("asked", "typed"))):
        assert ids(history(laptop, **wanted)) == [made[name] for name in names], wanted
    at = next(one["closedAt"] for one in history(laptop)["threads"] if one["id"] == made["typed"])
    assert ids(history(laptop, until=at)) == [made[name] for name in ("self", "info", "roles")]
    assert ids(history(laptop, since=at, family="person")) == [made["asked"], made["typed"]]
    for bad in ("family=x", "status=ouverte", "before=x", "limit=101", f"q={'a' * 201}"):
        assert call(laptop, "GET", f"/history?{bad}").status_code == 422, bad


def test_words_are_found_in_the_subject_the_messages_and_the_names(past):
    laptop, made = past
    for q, names in (("base", ("roles",)), ("BASES donnees", ("roles",)), ("facture", ("info",)), ("retrait copie", ("roles",)),
                     ("releve", ("info",)), ("écrire l'aide", ("self",)), ("le de", ()), ("absente", ()), ("ouverte", ()),
                     ("vitrine", ("dropped",)), ("client base", ("roles",)), (f"n° {str(made['self'])[-3:]}", ("self",))):
        found = ids(history(laptop, q=q))
        # Un nombre court peut se trouver à la fin d'un autre numéro.
        assert (made["self"] in found if q.startswith("n°") else found == [made[name] for name in names]), (q, found)


def test_a_session_finds_what_its_role_or_those_under_it_took_part_in(past):
    laptop, made = past
    assert ids(history(laptop, "yah client")) == [made["info"], made["roles"]]
    assert ids(history(laptop, "yah cto")) == [made[name] for name in ("asked", "typed", "self", "info", "roles")]
    assert ids(history(laptop, "vitrine cto")) == [made["dropped"]]
    # Les questions des autres à la personne se lisent par leur numéro, sans se laisser chercher.
    assert ids(history(laptop, "chief beta")) == [] and ids(history(laptop, "chief beta", q="publie")) == []
    assert call(laptop, "GET", "/history", None).json() == {"threads": [], "next": None}
    assert laptop.call("GET", "/history").status_code == 400


def test_a_long_result_is_cut(crew):  # noqa: F811
    laptop = crew["portable"]
    done(laptop, "yah client", result="mot " * 300)
    (one,) = history(laptop)["threads"]
    assert len(one["result"]) <= 401 and one["result"].endswith("mot…")


def test_words_are_folded_as_the_database_does(database):
    with psycopg.connect(database) as conn:
        letters = "".join(chr(code) for code in PLAIN)
        for letter in letters.replace("/", "").replace("_", ""):
            a, b = conn.execute("SELECT search_words(%s)::text, search_words(%s)::text", (f"zz{letter}zz", plain(f"zz{letter}zz"))).fetchone()
            assert a == b != "", letter


def test_the_page_shows_everything_to_the_person(past, app_client):
    laptop, made = past
    whole = get(app_client, "/historique")
    assert [int(one) for one in re.findall(r'href="/(?:demande|boite)/(\d+)"', whole)] == [made[name] for name in ("dropped", "asked", "typed", "self", "info", "roles")]
    assert "&lt;span" not in whole
    page = get(app_client, "/historique?voir=roles")
    assert 'aria-current="page">Activité' in page and "Aujourd&#x27;hui" in page
    assert [int(one) for one in re.findall(r'href="/(?:demande|boite)/(\d+)"', page)] == [made[name] for name in ("dropped", "info", "roles")]
    assert "<b>vitrine cto</b> a renoncé à « Refaire la vitrine »" in page and "vitrine · demandé par chief alpha · en " in page
    assert "<b>yah cto</b> a écrit à yah client « Relève terminée »" in page and "<b>yah client</b> a fini « Copier la base de données »" in page
    pills = re.findall(r'class="pill"[^>]*>([^<]+) <span[^>]*>(\d+)<', page)
    assert pills == [("Tout", "6"), ("Entre agents", "3"), ("Avec toi", "2"), ("Tâches d&#x27;un agent", "1")]
    assert 'href="/historique?voir=roles&amp;projet=vitrine"' in page
    mine = get(app_client, "/historique?voir=toi")
    assert "<b>yah cto</b> a fini « Continue »" in mine and "demandé par toi" in mine and "<b>Tu</b> as répondu à yah cto « On publie ? »" in mine and "Copier la base" not in mine
    found = get(app_client, "/historique?voir=toi&q=signaler")
    assert "Rien ne correspond" in found
    found = get(app_client, "/historique?voir=roles&q=signaler")
    assert "1 trouvée pour « signaler »" in found and "<mark>signaler</mark>" in found and 'name="voir" value="roles"' in found
    start(laptop, "personne", kind="info", subject="C'est prêt")
    assert "<b>yah cto</b> t&#x27;a écrit « C&#x27;est prêt »" in get(app_client, "/historique?voir=toi")
    # Le mot n'est que dans l'échange : la ligne montre l'endroit.
    assert "<span>Avant le <mark>retrait</mark> des tables</span>" in get(app_client, "/historique?q=retrait")
    assert "Rien ne correspond" in get(app_client, "/historique?q=absente")
    role = get(app_client, "/historique?voir=tout&role=vitrine%20cto")
    assert "Refaire la vitrine" in role and "Copier la base" not in role and "tous les agents" in role
    assert "Refaire la vitrine" in get(app_client, "/historique?voir=x&etat=x&avant=x")
    assert "&lt;b&gt;" in get(app_client, "/historique?q=<b>") and "<b>&" not in get(app_client, "/historique?q=<b>")


def test_the_page_goes_back_in_time(past, app_client, monkeypatch):
    from yah.routes import history as route
    monkeypatch.setattr(route, "SHOWN", 2)
    first = get(app_client, "/historique?voir=tout")
    older = re.search(r'href="([^"]+)">Plus ancien', first).group(1).replace("&amp;", "&")
    second = get(app_client, older)
    assert "Refaire la vitrine" in first and "Refaire la vitrine" not in second and "Continue" in second
    assert "Revenir au plus récent" in second and "Revenir" not in first
