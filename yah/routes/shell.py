"""La page de l'application (site/, construite dans static/app), que les routes servent à la place d'une page du serveur."""
from importlib.resources import files

from .. import settings

APP = files("yah") / "static" / "app"


def shell() -> str:
    """La page de l'application ; allumés, les nouveaux écrans s'y annoncent (site/src/lib/place.ts)."""
    page = (APP / "index.html").read_text()
    said = " ".join(["new", *(["suite"] if settings.has_screens_suite() else []), *(["end"] if settings.has_screens_end() else []), *(["side"] if settings.has_screens_side() else []), *(["graph"] if settings.has_screens_graph() else [])])
    return page.replace('<html lang="fr">', f'<html lang="fr" data-screens="{said}">', 1) if settings.has_screens() else page
