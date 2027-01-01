"""Ouvrir une session fermée depuis la page de son rôle.

La personne ne donne que le nom d'un rôle. yah retient la machine où il a tourné en dernier ; elle seule prend la demande, une fois, dans les LIVE_MS,
puis ouvre avec ce qu'elle sait déjà : dossier, compte et conversation viennent de son registre, jamais d'ici. Elle ne rend qu'un code de REFUSALS ; le
détail reste chez elle. Une ouverture ratée ne se réessaie pas : la personne redemande.
"""
import time
from typing import Literal, get_args

from fastapi import HTTPException

from . import actors, delivery, reservations
from .locks import lock
from .names import Names
from .routes.sessions import snapshots
from .rules import ms

LIVE_MS = 10 * 60_000
# Prise, une session paraît ouverte dans ce délai ; ensuite, elle n'a pas démarré.
STARTING_MS = 5 * 60_000
# Ce qu'en dit la page, avant de l'oublier.
SHOWN_MS = 60 * 60_000
PER_HOUR = 10
KEPT_DAYS = 90
# La première version de l'extension qui prend ces demandes.
SINCE_MOD = (0, 106, 0)

# Pourquoi la machine n'a pas ouvert : la conversation est déjà tenue, une session l'a quitté, trop de sessions, plus assez de mémoire, son compte
# Claude ne répond pas, son dossier ou sa conversation n'existe plus, ou une autre raison, au journal de la machine.
Refusal = Literal["held", "left", "sessions", "memory", "account", "folder", "conversation", "failed"]
REFUSALS = get_args(Refusal)
State = Literal["asked", "starting", "silent", "expired", "refused"]


def knows(mod: str | None) -> bool:
    return mod is not None and tuple(map(int, mod.split("."))) >= SINCE_MOD


def last_of(conn) -> dict[str, dict]:
    """Par rôle, sa dernière session et sa machine : une session ouverte d'abord, sinon la plus récemment fermée. Celle d'une autre machine qui se dit
    d'un rôle réservé n'en est pas une."""
    known, reserved = Names(conn), reservations.reserved_roles(conn)
    found: dict[str, dict] = {}
    for machine in snapshots(conn):
        for one in machine["sessions"]:
            if not one.get("role") or reservations.impostor(one, machine["machine"], reserved):
                continue
            seen = {**one, "machine": machine["machine"], "stale": machine["stale"], "mod": machine["mod"]}
            role_key, at = known.key(one["role"]), (one["open"], one.get("closedAt") or one["at"])
            if role_key not in found or at > (found[role_key]["open"], found[role_key].get("closedAt") or found[role_key]["at"]):
                found[role_key] = seen
    return found


def departures_of(conn) -> dict[str, int]:
    return {row["role_key"]: ms(row["at"]) for row in conn.execute("SELECT role_key, at FROM role_departures").fetchall()}


def why_not(role: dict, last: dict | None, left_at: int | None) -> str | None:
    """Ce qui empêche de demander son ouverture maintenant ; None si rien."""
    name = role["name"]
    if role["status"] != "active":
        return f"« {name} » est archivé"
    if last is None:
        return f"« {name} » n'a encore tourné sur aucune machine"
    if last["open"]:
        return f"« {name} » est déjà ouvert sur « {last['machine']} »"
    if last["stale"]:
        return f"« {last['machine']} » ne répond pas : elle est éteinte, ou aucune session n'y est ouverte"
    if last.get("startup"):
        return f"« {name} » attend une réponse à son écran, sur « {last['machine']} »"
    if not knows(last["mod"]):
        return f"l'extension de « {last['machine']} » est trop ancienne pour ouvrir une session d'ici"
    if left_at and left_at >= (last.get("closedAt") or last["at"]):
        return f"une session a quitté « {name} » : reprends ce rôle depuis un terminal"
    return None


def state_of(row: dict, now: int) -> State:
    if row["refusal"]:
        return "refused"
    if row["taken_at"]:
        return "starting" if now - ms(row["taken_at"]) < STARTING_MS else "silent"
    return "asked" if now - ms(row["asked_at"]) < LIVE_MS else "expired"


def latest(conn) -> dict[str, dict]:
    """La dernière demande de chaque rôle, tant que la page en parle."""
    now = int(time.time() * 1000)
    return {row["role_key"]: {**row, "state": state_of(row, now)} for row in conn.execute(
        """SELECT DISTINCT ON (role_key) * FROM openings WHERE asked_at > now() - make_interval(secs => %s) ORDER BY role_key, id DESC""",
        (SHOWN_MS / 1000,)).fetchall()}


def ask(conn, name: str, by: str) -> dict:
    lock(conn, "ouvertures")
    role = actors.role_of(conn, name)
    if delivery.load(conn)["paused_at"] is not None:
        raise HTTPException(409, "tes agents sont en pause")
    last = last_of(conn).get(role["name_key"])
    if reason := why_not(role, last, departures_of(conn).get(role["name_key"])):
        raise HTTPException(409, reason)
    if (before := latest(conn).get(role["name_key"])) and before["state"] in ("asked", "starting"):
        raise HTTPException(409, f"l'ouverture de « {role['name']} » est déjà demandée")
    if conn.execute("SELECT count(*) AS n FROM openings WHERE asked_at > now() - interval '1 hour'").fetchone()["n"] >= PER_HOUR:
        raise HTTPException(429, f"{PER_HOUR} ouvertures par heure au plus")
    return conn.execute("INSERT INTO openings (role_key, machine, asked_by) VALUES (%s, %s, %s) RETURNING *", (role["name_key"], last["machine"], by)).fetchone()


def forget(conn) -> None:
    """Efface les vieilles demandes. L'horloge seule le fait (recall.py), une fois par jour."""
    conn.execute("DELETE FROM openings WHERE asked_at < now() - make_interval(days => %s)", (KEPT_DAYS,))


def waiting(conn, machine: str) -> list[dict]:
    """Ce que cette machine a à ouvrir, sous le nom actuel de chaque rôle."""
    if delivery.load(conn)["paused_at"] is not None:
        return []
    return [{"id": row["id"], "role": row["name"], "at": ms(row["asked_at"])} for row in conn.execute(
        """SELECT o.id, a.name, o.asked_at FROM openings o JOIN actors a ON a.name_key = o.role_key
           WHERE o.machine = %s AND o.taken_at IS NULL AND o.asked_at > now() - make_interval(secs => %s) AND a.status = 'active' ORDER BY o.id""",
        (machine, LIVE_MS / 1000)).fetchall()]


def take(conn, machine: str, number: int) -> dict:
    """Une fois, par cette machine, à temps ; toute autre prise a la même réponse."""
    row = conn.execute(
        """UPDATE openings o SET taken_at = now(), seq = nextval('yah_seq') FROM actors a
           WHERE o.id = %s AND o.machine = %s AND o.taken_at IS NULL AND o.asked_at > now() - make_interval(secs => %s) AND a.name_key = o.role_key AND a.status = 'active'
                 AND NOT EXISTS (SELECT 1 FROM delivery WHERE paused_at IS NOT NULL)
           RETURNING o.id, a.name""", (number, machine, LIVE_MS / 1000)).fetchone()
    if row is None:
        raise HTTPException(410, "rien à ouvrir à ce numéro : trop tard, déjà pris, ou pas pour cette machine")
    reservations.check_role(conn, row["name"], machine)
    return {"id": row["id"], "role": row["name"]}


def refuse(conn, machine: str, number: int, code: Refusal) -> None:
    """Elle l'avait prise, et n'a pas ouvert."""
    if conn.execute("""UPDATE openings SET refusal = %s, seq = nextval('yah_seq')
                       WHERE id = %s AND machine = %s AND taken_at IS NOT NULL AND refusal IS NULL AND taken_at > now() - make_interval(secs => %s) RETURNING id""",
                    (code, number, machine, STARTING_MS / 1000)).fetchone() is None:
        raise HTTPException(410, "aucune ouverture prise par cette machine à ce numéro")
