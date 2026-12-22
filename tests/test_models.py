"""Les modèles de rôle : lus par les machines et par la personne, reliés à aucune fiche."""
import re

from conftest import seat
from test_equipe import as_person
from yah.models import model_for, models


def test_models_are_proposed_to_sessions_and_to_the_person(app_client, machines):
    vps = machines["serveur"]
    found = vps.call("GET", "/models").json()["models"]
    assert [one["name"] for one in found] == ["coo", "cto", "infra", "ship", "ui"]
    assert all(one["body"].startswith(f"# {one['name']}\n") and one["line"] and len(one["body"]) <= 2000 for one in found)
    assert app_client.get("/models").status_code == 401 and app_client.get("/modeles").status_code == 401
    page = app_client.get("/modeles", headers=as_person()).text
    assert all(f'id="{one["name"]}"' in page for one in found)
    # Une fiche pas encore écrite renvoie au modèle de son poste.
    seat(vps, "vitrine", "vitrine ship")
    assert 'href="/modeles#ship"' in app_client.get("/role/vitrine%20ship", headers=as_person()).text
    assert model_for("vitrine seo") is None and model_for("Vitrine SHIP")["name"] == "ship"


def test_models_name_no_one():
    """Ils sont écrits pour n'importe quel projet : ni adresse, ni nom de la personne, ni date."""
    for one in models():
        assert not re.search(r"https?://|@|\d{2}/\d{2}", one["body"]), one["name"]
