"""Quand une demande est à faire, et si elle presse. La seule règle : l'API, l'équipe et les pages rendent
ce qu'elle dit, et aucun client ne la recalcule.

Une demande ouverte est dans une colonne : à faire maintenant, datée (rangée en « plus tard », elle revient
d'elle-même), ou plus tard, sans date. Elle revient le jour de son premier rappel ; sans rappel,
quelques jours avant son échéance (yah/recall.py la ramène, à partir d'une certaine heure). Ces jours, cette heure et les
couleurs sont des réglages de la personne (yah/preferences.py).
"""
from datetime import date, datetime, timedelta

from . import settings
from .preferences import current

COLUMNS = ("now", "dated", "later")


def clock() -> datetime:
    return datetime.now(settings.timezone())


def today() -> date:
    return clock().date()


def reached() -> date:
    """Le dernier jour dont l'heure des rappels est passée."""
    now = clock()
    return now.date() if now.hour >= current().morning else now.date() - timedelta(days=1)


def first_day() -> date:
    """Le premier jour où une demande peut encore revenir."""
    return reached() + timedelta(days=1)


def notice(due: date) -> date:
    return due - timedelta(days=current().noticeDays)


def returns_on(row: dict) -> date | None:
    """Le jour où cette demande revient en tête de « maintenant » ; None si rien ne la fera revenir."""
    if row["status"] != "ouverte" or (row["starts_after"] is not None and row["part_of"] is not None):
        # Une étape qui en attend une autre ne revient qu'avec elle (steps.py).
        return None
    if row["reminders"]:
        return row["reminders"][0]
    return notice(row["due"]) if row["queue"] == "later" and row["due"] else None


def column(row: dict) -> str | None:
    """Sa colonne ; None pour ce qui attend une personne extérieure. Chez la personne, sans file, elle est à faire, ou datée si elle a son jour."""
    if row["owner"] is not None:
        return None
    if row["queue"] is None and row["reminders"]:
        return "dated"
    if row["queue"] != "later":
        return "now"
    return "dated" if returns_on(row) else "later"


def is_reached(row: dict) -> bool:
    """Son jour est venu : un rappel l'a ramenée depuis qu'on l'a datée (`recalled_on`) ; sinon le jour de son premier
    rappel, ou sans rappel, le jour où son échéance approche (`notice`). Sans date, rien ne la fait attendre."""
    if row["recalled_on"] is not None:
        return True
    if row["reminders"]:
        return row["reminders"][0] <= today()
    return row["due"] is None or notice(row["due"]) <= today()


def urgency(row: dict) -> str:
    """« high » : à faire d'abord ; « medium » : ensuite ; « low » : le reste. La personne choisit ce qui est toujours « high »
    (elle y tient, elle bloque son auteur, son échéance est là), et la couleur d'une P1 et d'une P2 à faire maintenant."""
    if row["status"] != "ouverte":
        return "low"
    rules = current()
    if (rules.redStarred and row["starred"]) or (rules.redBlocking and row["blocking"]) or (rules.redDue and is_due(row)):
        return "high"
    if column(row) != "now" or not is_reached(row) or row["priority"] not in ("P1", "P2"):
        return "low"
    is_dated = bool(row["due"] or row["reminders"] or row["recalled_on"])
    if row["priority"] == "P1":
        return rules.p1Reached if is_dated else rules.p1Undated
    return rules.p2Reached if is_dated else rules.p2Undated


def is_due(row: dict) -> bool:
    return row["due"] is not None and row["due"] <= today()


def weight(row: dict) -> tuple:
    """Pour trier les demandes d'un rôle, la plus pressante d'abord ; à égalité, l'ordre de sa file."""
    return (not row["starred"], not row["blocking"], not is_due(row), row["priority"] or "P3")
