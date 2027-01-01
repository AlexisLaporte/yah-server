"""Les formes admises : noms, identifiants, tailles.

Elles reprennent celles du mod collab (registry.ts, SHORT) et du relais (bin/relay) :
yah ne range rien qui n'ait la forme attendue, et le dit.
"""
import re
import unicodedata

from . import settings

MAX_TEXT_BYTES = 256 * 1024
# Les textes que lisent les sessions : un plafond en caractères par genre, bien sous MAX_TEXT_BYTES
# (un texte de groupe a déjà dépassé 70 000 caractères). Le brief réunit
# l'ancienne description et la fiche du groupe, et reprend le plafond de celle-ci.
MAX_CHARS = {"brief": 16000, "chantier": 8000, "role": 8000}
MAX_SESSIONS = 1000
SID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MACHINE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
# « _ » : le groupe réservé des rôles transverses, qui n'a que des fiches de rôle.
TRANSVERSE = "_"
GROUP = re.compile(r"^(?:_|[a-z0-9][a-z0-9_-]{0,62})$")
SHORT_EXTRA = set(" _.@-")
# La destinataire « personne » : celle à qui est ce yah. Aucun rôle ne porte ce nom (fiche, Yah-Role, nom de session).
PERSON = "personne"


def is_short(value: object) -> bool:
    """Court, sur une ligne, lettres, chiffres, espace et « _.@- » : rien qui imite un en-tête.

    Équivalent de /^[\\p{L}\\p{N} _.@-]{1,80}$/u (registry.ts).
    """
    if not isinstance(value, str) or not 1 <= len(value) <= 80:
        return False
    return all(c in SHORT_EXTRA or unicodedata.category(c)[0] in "LN" for c in value)


def is_line(value: object, most: int) -> bool:
    """Une ligne de 1 à `most` caractères, sans caractère de contrôle ni de format (Cc, Cf), ni séparateur de ligne
    ou de paragraphe (Zl, Zp) : rien qui, une fois affiché, en ouvre une seconde."""
    return isinstance(value, str) and 1 <= len(value) <= most \
        and not any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in value)


def key(name: str) -> str:
    """La clé d'un nom de rôle, comme key() de util.ts."""
    return unicodedata.normalize("NFC", name).lower()


# Avec un refus, ce que l'application doit en faire : mener à la connexion, ou dire que c'est déjà ainsi. La phrase, elle, est pour la personne.
REASON = "Yah-Reason"
RECENT, ALREADY = {REASON: "connexion-recente"}, {REASON: "deja"}


class Refused(ValueError):
    """Une donnée qui n'a pas la forme attendue : répondue 422 avec ce message."""


def check_text(text: str, what: str) -> None:
    if not text:
        raise Refused(f"{what} : vide")
    if len(text.encode()) > MAX_TEXT_BYTES:
        raise Refused(f"{what} : {MAX_TEXT_BYTES // 1024} Kio au plus")
    if "\x00" in text:
        raise Refused(f"{what} : caractère NUL refusé")


def ms(moment) -> int:
    """Une date en millisecondes depuis l'époque, comme partout dans le mod."""
    return int(moment.timestamp() * 1000)


WORKSPACE_HEADING = re.compile(r"^##[ \t]+Dossier de travail[ \t]*:[ \t]*(\S.*)$", re.MULTILINE)


def check_no_private_key(body: str, what: str) -> None:
    if "PRIVATE KEY-----" in body:
        raise Refused(f"{what} : contient une clé privée ; un secret ne se range pas dans yah")


# Le dossier de travail d'un groupe vit sous YAH_WORKSPACE_ROOT (le même arbre sur chaque machine) : jamais un
# dossier caché (.claude, .ssh…), jamais le domicile ni le système, où le mod écrit .claude/session.json.
WORKSPACE_SEGMENT = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}$")


def check_folder(path: str) -> None:
    """Le dossier de travail d'un groupe (Refused, 422, s'il n'a pas la forme admise)."""
    root = settings.workspace_root()
    segments = path.removeprefix(root).split("/")
    if not path.startswith(root) or not 1 <= len(segments) <= 6 \
            or not all(WORKSPACE_SEGMENT.fullmatch(one) for one in segments):
        raise Refused(f"dossier de travail « {path} » : chemin absolu sous {root}, six niveaux au plus, "
                      "segments en lettres, chiffres et « ._- », sans dossier caché ni « .. »")


def folder_in(body: str) -> str | None:
    """Le dossier que déclare un texte par un titre « ## Dossier de travail : <chemin> »."""
    declared = WORKSPACE_HEADING.findall(body)
    if len(declared) > 1:
        raise Refused("un seul titre « ## Dossier de travail : <chemin> »")
    return declared[0].rstrip() if declared else None
