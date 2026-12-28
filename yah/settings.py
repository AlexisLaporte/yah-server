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
