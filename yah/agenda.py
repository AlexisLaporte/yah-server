"""Quand une demande est à faire, et si elle presse. La seule règle : l'API, l'équipe et les pages rendent
ce qu'elle dit, et aucun client ne la recalcule.

Une demande ouverte est dans une colonne : à faire maintenant, datée (rangée en « plus tard », elle revient
d'elle-même), ou plus tard, sans date. Elle revient le jour de son premier rappel ; sans rappel,
NOTICE_DAYS jours avant son échéance (yah/recall.py la ramène, à partir de MORNING heures).
"""
from datetime import date, datetime, timedelta

from . import settings

MORNING = 8
NOTICE_DAYS = 3
COLUMNS = ("now", "dated", "later")


def clock() -> datetime:
    return datetime.now(settings.timezone())


def today() -> date:
    return clock().date()


def reached() -> date:
    """Le dernier jour dont l'heure des rappels est passée."""
    now = clock()
    return now.date() if now.hour >= MORNING else now.date() - timedelta(days=1)


def first_day() -> date:
    """Le premier jour où une demande peut encore revenir."""
    return reached() + timedelta(days=1)


def notice(due: date) -> date:
    return due - timedelta(days=NOTICE_DAYS)


def returns_on(row: dict) -> date | None:
    """Le jour où cette demande revient en tête de « maintenant » ; None si rien ne la fera revenir."""
    if row["status"] != "ouverte":
        return None
    if row["reminders"]:
        return row["reminders"][0]
    return notice(row["due"]) if row["queue"] == "later" and row["due"] else None


def column(row: dict) -> str | None:
    """Sa colonne ; None pour ce qui attend une personne extérieure. Pas encore rangée, elle est à faire."""
    if row["owner"] is not None:
        return None
    if row["queue"] != "later":
        return "now"
    return "dated" if returns_on(row) else "later"


def urgency(row: dict) -> str:
    """« high » : à faire d'abord (la personne y tient, elle bloque son auteur, son échéance est là, ou c'est
    une P1 à faire maintenant) ; « medium » : une P2 à faire maintenant ; « low » : le reste."""
    if row["status"] != "ouverte":
        return "low"
    is_now = column(row) == "now"
    if row["starred"] or row["blocking"] or is_due(row) or (is_now and row["priority"] == "P1"):
        return "high"
    return "medium" if is_now and row["priority"] == "P2" else "low"


def is_due(row: dict) -> bool:
    return row["due"] is not None and row["due"] <= today()


def weight(row: dict) -> tuple:
    """Pour trier les demandes d'un rôle, la plus pressante d'abord ; à égalité, l'ordre de sa file."""
    return (not row["starred"], not row["blocking"], not is_due(row), row["priority"] or "P3")
