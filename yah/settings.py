"""Les réglages propres à une installation, lus dans l'environnement. Aucun n'a de valeur par défaut :
un yah mal réglé ne démarre pas, et dit tout ce qui manque.

YAH_ORIGIN          l'adresse publique, sans barre finale (https://yah.exemple.org) : seule origine admise des formulaires
YAH_WORKSPACE_ROOT  le dossier où vivent les projets, le même sur chaque machine (/data/, /home/moi/projets/)
YAH_TIMEZONE        le fuseau des dates affichées (Europe/Paris)

Un espace (space.py) peut avoir son propre dossier et son propre fuseau : les siens passent devant.
"""
import os
from functools import cache
from zoneinfo import ZoneInfo

from .space import here

NAMES = ("YAH_ORIGIN", "YAH_WORKSPACE_ROOT", "YAH_TIMEZONE")


def check() -> None:
    """Au démarrage : tout est là et lisible, sinon RuntimeError."""
    missing = [name for name in NAMES if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"réglages manquants : {', '.join(missing)} (yah/settings.py les décrit)")
    origin(), workspace_root(), timezone()


def has_humans() -> bool:
    """YAH_HUMANS=1 : une personne en fait entrer une autre dans un groupe (groups_page.py), et une demande se porte à deux (turns.py). Éteint sinon."""
    return os.environ.get("YAH_HUMANS") == "1"


def has_invitations() -> bool:
    """YAH_INVITATIONS=1, en plus de YAH_HUMANS : inviter dans un groupe par un lien (entry_page.py). Éteint sinon."""
    return has_humans() and os.environ.get("YAH_INVITATIONS") == "1"


def has_delegates() -> bool:
    """YAH_DELEGATES=1 : une tâche a un responsable et un délégué (turns.py) : le tour se rend aussi à un rôle, le délégué clôt lui-même, et la personne confie, découpe et
    porte une étape. Éteint sinon."""
    return os.environ.get("YAH_DELEGATES") == "1"


def has_screens() -> bool:
    """YAH_SCREENS=1 : les tâches et les groupes se lisent dans l'application (site/), et les anciennes pages y mènent. Éteint sinon."""
    return os.environ.get("YAH_SCREENS") == "1"


def has_programmes() -> bool:
    """YAH_PROGRAMMES=1 : le programme d'un rôle peut lui ouvrir une demande, donc rouvrir sa session (scripts/reveiller.py). Éteint sinon."""
    return os.environ.get("YAH_PROGRAMMES") == "1"


def has_screens_end() -> bool:
    """YAH_SCREENS_END=1, en plus de YAH_SCREENS_SUITE : l'activité, la recherche et les dernières pages se lisent dans l'application. Éteint sinon."""
    return has_screens_suite() and os.environ.get("YAH_SCREENS_END") == "1"


def has_screens_side() -> bool:
    """YAH_SCREENS_SIDE=1, en plus de YAH_SCREENS_END : menu de côté, liste et panneau. Éteint sinon."""
    return has_screens_end() and os.environ.get("YAH_SCREENS_SIDE") == "1"


def has_screens_graph() -> bool:
    """YAH_SCREENS_GRAPH=1, en plus de YAH_SCREENS_SIDE : le graphe des agents. Éteint sinon."""
    return has_screens_side() and os.environ.get("YAH_SCREENS_GRAPH") == "1"


def has_screens_suite() -> bool:
    """YAH_SCREENS_SUITE=1, en plus de YAH_SCREENS : le second lot de la refonte (la fiche d'un agent et le reste). Éteint sinon."""
    return has_screens() and os.environ.get("YAH_SCREENS_SUITE") == "1"


def has_places() -> bool:
    """YAH_PLACES=1, en plus de YAH_HUMANS : une personne observe un groupe, elle le lit sans y écrire (members.py). Éteint, ses observateurs n'y voient plus rien."""
    return has_humans() and os.environ.get("YAH_PLACES") == "1"


@cache
def origin() -> str:
    value = os.environ["YAH_ORIGIN"]
    scheme, _, host = value.partition("://")
    is_local = host.partition(":")[0] in ("localhost", "127.0.0.1")
    if not (scheme == "https" or scheme == "http" and is_local) or not host or "/" in host:
        raise RuntimeError(f"YAH_ORIGIN : https://<nom>, sans chemin ni barre finale (http pour localhost seulement), pas {value!r}")
    return value


def workspace_root() -> str:
    return here().workspace_root or checked_root(os.environ["YAH_WORKSPACE_ROOT"])


def checked_root(value: str) -> str:
    if not value.startswith("/") or value.strip("/") == "":
        raise RuntimeError(f"YAH_WORKSPACE_ROOT : un dossier absolu, autre que la racine, pas {value!r}")
    return value.rstrip("/") + "/"


def timezone() -> ZoneInfo:
    return here().timezone or installed_timezone()


@cache
def installed_timezone() -> ZoneInfo:
    try:
        return ZoneInfo(os.environ["YAH_TIMEZONE"])
    except (KeyError, ValueError) as error:
        raise RuntimeError(f"YAH_TIMEZONE : un fuseau comme Europe/Paris ({error})")
