"""Un appel d'outil : qui parle, ce qu'il a touché, et la lecture de ses paramètres.

Une raison de refuser (Refusal) est écrite pour la session qui appelle : ce qui n'allait pas, et quoi faire.
"""
import datetime
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cached_property

from fastapi import HTTPException

from .. import actors, gestures, humans, threads
from ..auth import Author
from ..rules import Refused, is_line
from .words import SUBJECT_MAX, clip, named

ABOUT = re.compile(r"[a-z0-9][a-z0-9.-]{0,39}")
REF = re.compile(r"https://\S{1,492}")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
PRIORITIES = ("P1", "P2", "P3")
MAX_REMINDERS = 10


class Refusal(Exception):
    """Ce que l'outil refuse, dit à la session."""


class Question(Exception):
    """Un geste que la personne confirme d'abord, là où elle parle à la session ; `options` : oui d'abord."""

    def __init__(self, title: str, text: str, options: list[str]):
        super().__init__(text)
        self.title, self.text, self.options = title, text, options


def need(is_ok: object, text: str) -> None:
    if not is_ok:
        raise Refusal(text)


def reason(error: HTTPException | Refused) -> str:
    if isinstance(error, Refused):
        return str(error)
    detail = error.detail
    if not isinstance(detail, dict):
        return str(detail)
    if detail["code"] == "about_open":
        return f"{detail['message']} (n° {detail['id']}) : écris dans son fil (outil send, reply_to), au lieu d'en ouvrir une autre"
    return detail["message"]


@dataclass
class Call:
    """L'appel, dans sa transaction. `is_confirmed` : la personne a dit oui à la `question` ; `is_agent` : un agent sans l'extension ;
    `propose` : préparer une demande à une autre personne (commons/links.py), seulement dans le service en ligne, comme
    `share` : agir dans les projets partagés (commons/shared.py). Ce qu'il laisse : `touched`, les
    en-têtes des fils changés ou lus ; `arrived`, ceux des demandes arrivées chez quelqu'un ; `families`, les repères à
    relire (marks.py) ; `then`, ce que l'extension fait ensuite sur sa machine."""
    conn: object
    author: Author
    now: int
    is_confirmed: bool = False
    is_agent: bool = False
    propose: Callable[..., str] | None = None
    share: Callable[[Callable], str] | None = None
    question: Question | None = None
    touched: dict[int, dict] = field(default_factory=dict)
    arrived: list[dict] = field(default_factory=list)
    families: set[str] = field(default_factory=set)
    then: dict = field(default_factory=dict)
    # Les humains d'un groupe qui lisent ce que cet appel a écrit.
    read_by: set[str] = field(default_factory=set)

    @property
    def role(self) -> str:
        """Le rôle de la session, tel que yah l'écrit."""
        return self.me["name"]

    @property
    def me_key(self) -> str:
        return self.me["name_key"]

    @cached_property
    def me(self) -> dict:
        try:
            return actors.get(self.conn, gestures.role_of(self.conn, self.author))
        except HTTPException as error:
            raise Refusal(f"Refusé : {reason(error)}.") from error

    @cached_property
    def speaker(self) -> gestures.Speaker:
        return gestures.Speaker(self.me_key, "session", self.author.machine, self.author.session)

    @cached_property
    def chart(self) -> actors.Chart:
        return actors.chart(self.conn)

    def confirm(self, title: str, text: str, options: list[str]) -> None:
        """Ce geste demande le oui de la personne. Il se fait quand même jusqu'au bout, puis la question l'annule : elle
        n'est ainsi posée que pour un geste que yah accepterait."""
        if not self.is_confirmed:
            self.question = Question(title, text, options)

    def hold(self) -> None:
        """Avant de lire ce qu'on va changer : aucune autre écriture ne passe jusqu'à la fin de l'appel."""
        gestures.begin(self.conn)

    def gesture(self, what: str, work: Callable[[gestures.Speaker], dict], arrives: bool = False) -> dict:
        """Un geste sur un fil ; rend son en-tête. `arrives` : la demande arrive chez quelqu'un, peut-être la personne."""
        before = humans.last_word(self.conn)
        with told(what):
            one = threads.header(work(self.speaker))
        self.touched[one["id"]] = one
        self.families.add("threads")
        self.read_by |= set(humans.readers(self.conn, one, before))
        if arrives:
            self.arrived.append(one)
        return one

    # ---------- Désigner un fil, un rôle ----------

    def number(self, raw: object, name: str = "id", role_key: str | None = None) -> int:
        """Le numéro d'un fil. Un à trois chiffres désignent la demande ouverte du rôle qui finit ainsi (« termine
        718 ») ; plusieurs, refusé en les nommant ; aucune, le numéro tel quel."""
        digits = whole(raw)
        need(digits and digits < 10 ** 18, f"{name} : le numéro d'un fil.")
        if digits > 999:
            return digits
        mine = role_key or self.me_key
        found = threads.select(self.conn, """t.status = 'ouverte' AND (t.assignee_key = %s OR t.author_key = %s)
                                             AND t.id %% 1000 = %s""", (mine, mine, digits), "t.id")
        need(len(found) < 2, f"{name} {digits} : {len(found)} demandes ouvertes finissent ainsi : "
                             f"{', '.join(named(row) for row in found)} ; donne le numéro entier.")
        return found[0]["id"] if found else digits

    def thread(self, number: int) -> dict:
        """Le fil de ce numéro, ou celui d'un de ses messages, si ce rôle peut le lire."""
        rows = threads.select(self.conn, "t.id = (SELECT thread_id FROM thread_messages WHERE id = %s)", (number,))
        need(rows and threads.readable(self.conn, self.chart, rows, self.me_key, self.is_agent),
             f"n° {number} : yah ne montre pas ce fil à « {self.role} » ; vérifie le numéro (outil task, action list).")
        return rows[0]

    def report(self, name: str, what: str) -> dict:
        """Un rôle sous celui de la session, directement ou non : elle lit ou range ses demandes en manager."""
        wanted = name.strip()
        row = self.chart.named(wanted)
        need(row, f"{what} : « {wanted} » n'est pas un rôle actif (outil role, search, pour le trouver).")
        need(self.chart.is_above(self.me_key, row["name_key"]),
             f"{what} : « {row['name']} » n'est pas sous « {self.role} » dans l'organigramme.")
        return row


@contextmanager
def told(what: str) -> Iterator[None]:
    """Un refus de yah, redit à la session ; `what` ouvre la phrase."""
    try:
        yield
    except (HTTPException, Refused) as error:
        raise Refusal(f"{what} : {reason(error)}.") from error


# ---------- Les paramètres ----------

def only(given: dict, action: str, *allowed: str) -> None:
    """Seulement ces paramètres pour cette action."""
    extra = [name for name in given if name != "action" and name not in allowed]
    takes = f" (elle prend {', '.join(allowed)})" if allowed else ""
    need(not extra, f"{', '.join(extra)} : pas pour l'action {action}{takes}.")


def whole(raw: object) -> int | None:
    """Un entier positif, même écrit en texte ou « 3.0 » ; None sinon."""
    said = str(raw).strip().removesuffix(".0")
    return int(said) if not isinstance(raw, bool) and re.fullmatch(r"[0-9]{1,18}", said) else None


def action_of(given: dict, actions: tuple[str, ...], default: str) -> str:
    found = given.get("action", default)
    need(found in actions, f"Action inconnue « {clip(str(found), 40)} » : {', '.join(actions)}.")
    return found


def choice(given: dict, name: str, values: tuple[str, ...], default: str | None = None) -> str:
    value = given.get(name, default)
    need(value in values, f"{name} : {', '.join(values)}.")
    return value


def text(given: dict, name: str, missing: str) -> str:
    value = given.get(name)
    need(isinstance(value, str) and value.strip(), missing)
    return value


def subject(given: dict) -> str:
    found = clip(str(given.get("subject") or ""), 10_000)
    need(found, "Il faut subject : le sujet, en une ligne, lisible sans le message.")
    need(len(found) <= SUBJECT_MAX, f"subject : {SUBJECT_MAX} caractères au plus (il en a {len(found)}).")
    return found


def flag(given: dict, name: str) -> bool:
    value = given.get(name, False)
    need(isinstance(value, bool), f"{name} : true ou false.")
    return value


def day(raw: object, name: str) -> datetime.date:
    try:
        need(isinstance(raw, str) and DAY.fullmatch(raw), f"{name} : une date AAAA-MM-JJ.")
        return datetime.date.fromisoformat(raw)
    except ValueError:
        raise Refusal(f"{name} : « {raw} » n'est pas une date.")


def fields(given: dict, *names: str) -> dict:
    """Ces champs d'une demande, parmi ceux qui sont donnés ; vide, un champ est retiré (None)."""
    return {name: PARSERS[name](given[name]) for name in names if name in given}


def _priority(raw: object) -> str | None:
    need(raw in (*PRIORITIES, "", None), "priority : P1, P2, P3, ou vide pour la retirer.")
    return raw or None


def _reminders(raw: object) -> list[datetime.date]:
    need(isinstance(raw, list) and len(raw) <= MAX_REMINDERS, f"reminders : une liste de {MAX_REMINDERS} jours AAAA-MM-JJ au plus ([] les retire).")
    return [day(one, "reminders") for one in raw]


def _ref(raw: object) -> str | None:
    need(raw in ("", None) or isinstance(raw, str) and REF.fullmatch(raw),
         "ref : une URL https (une issue GitHub, une page de documentation), ou vide pour la retirer.")
    return raw or None


def _owner(raw: object) -> str | None:
    found = str(raw or "").strip()
    need(not found or is_line(found, 80), "owner : 80 caractères au plus, sur une ligne ; vide le retire.")
    return found or None


def _waiting_for(raw: object) -> str:
    found = str(raw or "").strip()
    need(len(found) >= 10 and is_line(found, 200), "waiting_for : ce qu'elle attend, en une ligne de 10 à 200 caractères.")
    return found


def step_fields(call: Call, given: dict) -> dict:
    """part_of et starts_after, parmi ceux qui sont donnés ; 0 retire (None)."""
    return {name: None if whole(given[name]) == 0 else call.number(given[name], name) for name in ("part_of", "starts_after") if name in given}


def _about(raw: object) -> str:
    need(isinstance(raw, str) and ABOUT.fullmatch(raw),
         "about : une clé courte et stable du sujet (minuscules, chiffres, « . » et « - », 40 au plus).")
    return raw


PARSERS: dict[str, Callable[[object], object]] = {
    "priority": _priority, "due": lambda raw: None if raw in ("", None) else day(raw, "due"), "reminders": _reminders,
    "ref": _ref, "waiting_for": _waiting_for, "owner": _owner, "about": _about,
}
