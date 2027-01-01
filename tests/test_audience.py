"""Qui lit chaque route du service en ligne (docs/organisations.md, « Le filtre »). Dans un espace, rien n'est à une autre personne que la sienne, et
test_todos.py::test_a_member_opens_nothing_else le vérifie route par route. Elle passe par les pages du service, nommées ici : une route neuve qui n'a pas dit qui la lit fait échouer cet essai."""
import pytest
from conftest import ORIGIN
from test_between import two  # noqa: F401
from test_host import calm, host, online, service  # noqa: F401
from test_humans import lit  # noqa: F401

from yah.host import GATE

AUDIENCE = {
    "sans compte": """GET /health · GET /login · GET /entrer · GET /entrer/aller · GET /entrer/retour · POST /sortir · GET /icon-192.png · GET /icon-512.png · GET /apple-touch-icon.png
        GET /.well-known/oauth-protected-resource · GET /.well-known/oauth-protected-resource/mcp""",
    # Le lien reçu, et ce qu'il faut pour entrer : rien du groupe avant la preuve de qui arrive (entry_page.py).
    "qui tient une invitation": "GET /invitation · GET /invitation.js · POST /invitation · GET /invitation/aller · GET /invitation/nom · POST /invitation/nom",
    "soi seul": """GET /api/organisations · GET /app/assets/{name} · GET /compte · POST /compte/assistant · POST /compte/courriel · POST /compte/sortir-partout
        GET /api/compte · POST /api/compte/assistant · POST /api/compte/courriel · POST /api/compte/sortir-partout""",
    # L'assistant d'une personne, dans son espace à elle.
    "son assistant": "GET /mcp · POST /mcp",
    "les personnes liées": """GET /personnes · POST /personnes/inviter · POST /personnes/rejoindre · POST /personnes/ouvrir · POST /personnes/couper · POST /personnes/demander
        POST /personnes/geste""",
    "les personnes d'un projet": "GET /projets · POST /projets/creer · POST /projets/membres · POST /projets/ajouter · POST /projets/geste",
    "les personnes d'un groupe": """GET /groupes · GET /groupes/chez · GET /groupes/tache · GET /api/groupes · POST /groupes/demander · POST /groupes/geste
        GET /api/chez/groupe · GET /api/chez/tache · POST /api/chez/demander · POST /api/chez/geste""",
    "qui répond de l'organisation": """GET /api/membres · POST /api/membres/place · POST /api/membres/retirer · POST /api/membres/ouvrir · POST /api/membres/fermer
        POST /api/membres/inviter · POST /api/membres/annuler""",
    "qui répond du groupe": "POST /groupes/membres · POST /groupes/taches · GET /groupes/inviter · POST /groupes/invitations · POST /groupes/invitations/annuler",
}
SAID = {who: {one.strip() for line in routes.splitlines() for one in line.split("·") if one.strip()} for who, routes in AUDIENCE.items()}


def of(app) -> set[str]:
    found = set()
    for one in getattr(app, "routes", ()):
        inner = getattr(one, "original_router", None)
        found |= of(inner) if inner is not None else {f"{method} {one.path}" for method in (getattr(one, "methods", None) or ["TOUT"])}
    return found


def test_every_route_says_who_reads_it(host):  # noqa: F811
    app = host.app
    while not hasattr(app, "gate"):
        app = app.app
    known = of(app.gate)
    assert sum(map(len, SAID.values())) == len(set().union(*SAID.values())) and known == set().union(*SAID.values())
    assert {route.split()[1] for route in known} == GATE


@pytest.mark.parametrize("who", [one for one in SAID if one not in ("sans compte", "qui tient une invitation")])
def test_nothing_of_it_opens_without_an_account(host, lit, monkeypatch, who):  # noqa: F811
    monkeypatch.setenv("YAH_INVITATIONS", "1")
    host.cookies.clear()
    for route in sorted(SAID[who]):
        calm(host)
        method, path = route.split()
        answer = host.request(method, path, headers={"Origin": ORIGIN}, follow_redirects=False)
        # GET /mcp n'existe pour personne : yah n'y pousse rien.
        assert answer.status_code == (405 if route == "GET /mcp" else 401) or answer.status_code == 303 and answer.headers["location"].startswith("/entrer"), (route, answer.status_code)
