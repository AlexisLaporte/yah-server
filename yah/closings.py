"""Fermer la session d'un rôle, demandé par le chef de son équipe.

Elle se ferme au repos, sans rien devant elle, et sa conversation reste à reprendre : une demande la rouvre. yah vise la session qu'il voit ouverte ; sa
machine seule prend la demande, une fois, dans les LIVE_MS, puis regarde de nouveau avant de fermer. Elle ne rend qu'un code de REFUSALS. Rien ne se ferme
sans ce geste, et rien ne se réessaie. Une ligne par rôle : la dernière demande.
"""
import logging
import time
from typing import Literal, get_args

from fastapi import HTTPException

from . import actors, delivery, openings
from .locks import lock
from .moves import Speaker
from .rules import ms

log = logging.getLogger("yah.closings")

LIVE_MS = 10 * 60_000
# Prise, la session est fermée dans ce délai ; ensuite, sa machine n'a rien dit.
CLOSING_MS = 2 * 60_000
# Une session où la personne vient d'écrire est la sienne.
TYPED_MS = 30 * 60_000
PER_HOUR = 30
# La première version de l'extension qui prend ces demandes.
SINCE_MOD = (0, 119, 0)

# Pourquoi la machine n'a pas fermé : elle travaille, elle attend une réponse de la personne, la personne y écrit, ce n'est plus cette session, ou une
# autre raison, au journal de la machine.
Refusal = Literal["working", "asking", "typing", "gone", "failed"]
REFUSALS = get_args(Refusal)
SAID = {"working": "elle travaille", "asking": "elle attend une réponse de la personne", "typing": "la personne y écrit", "gone": "elle n'est plus ouverte",
        "failed": "sa machine n'y est pas arrivée"}


def why_not(conn, role: dict, last: dict | None, now: int) -> str | None:
    """Ce qui empêche de la fermer maintenant ; None si rien."""
    name = role["name"]
    if last is None or not last["open"]:
        return f"« {name} » n'a pas de session ouverte"
    if last["state"] == "working" or last.get("awaits"):
        return f"« {name} » travaille"
    if last["state"] == "waiting" or last.get("startup"):
        return f"« {name} » attend une réponse de la personne"
    if now - (last.get("typedAt") or 0) < TYPED_MS:
        return f"la personne a écrit dans « {name} » il y a moins de {TYPED_MS // 60_000} minutes"
    left = conn.execute("SELECT count(*) AS n FROM threads WHERE status = 'ouverte' AND assignee_key = %s AND queue = 'now'", (role["name_key"],)).fetchone()["n"]
    if left:
        return f"« {name} » a encore {left} demande{'s' if left > 1 else ''} en « maintenant »"
    if last["mod"] is None or tuple(map(int, last["mod"].split("."))) < SINCE_MOD:
        return f"l'extension de « {last['machine']} » est trop ancienne pour fermer une session d'ici"
    return None


def state_of(row: dict, now: int) -> str | None:
    """Ce qu'en lit le chef, tant que la session est ouverte."""
    if row["refusal"]:
        return f"Fermeture refusée : {SAID[row['refusal']]}."
    if row["taken_at"]:
        return "Fermeture en cours." if now - ms(row["taken_at"]) < CLOSING_MS else "Fermeture sans suite : sa machine n'a rien dit."
    return "Fermeture demandée." if now - ms(row["asked_at"]) < LIVE_MS else "Fermeture sans suite : sa machine ne l'a pas prise."


def latest(conn, role_key: str, sids: set[str]) -> str | None:
    """La dernière demande de ce rôle, si elle vise une session encore ouverte."""
    row = conn.execute("SELECT * FROM closings WHERE role_key = %s AND sid = ANY(%s)", (role_key, list(sids))).fetchone()
    return row and state_of(row, int(time.time() * 1000))


def ask(conn, who: Speaker, name: str) -> dict:
    """Le chef direct du rôle, seul : ni un manager plus haut, ni le chef d'une équipe où il intervient."""
    lock(conn, "fermetures")
    role = actors.role_of(conn, name)
    if who.key is None or role["manager_key"] != who.key:
        raise HTTPException(403, f"« {role['name']} » n'est pas dans ton équipe : son chef seul ferme sa session")
    if delivery.load(conn)["paused_at"] is not None:
        raise HTTPException(409, "les agents sont en pause")
    last, now = openings.last_of(conn).get(role["name_key"]), int(time.time() * 1000)
    if reason := why_not(conn, role, last, now):
        raise HTTPException(409, reason)
    before = conn.execute("SELECT * FROM closings WHERE role_key = %s", (role["name_key"],)).fetchone()
    if before and before["sid"] == last["sid"] and before["refusal"] is None and now - ms(before["taken_at"] or before["asked_at"]) < (CLOSING_MS if before["taken_at"] else LIVE_MS):
        raise HTTPException(409, f"la fermeture de « {role['name']} » est déjà demandée")
    if conn.execute("SELECT count(*) AS n FROM closings WHERE asked_at > now() - interval '1 hour'").fetchone()["n"] >= PER_HOUR:
        raise HTTPException(429, f"{PER_HOUR} fermetures par heure au plus")
    conn.execute("""INSERT INTO closings (role_key, machine, sid, asked_by) VALUES (%s, %s, %s, %s)
                    ON CONFLICT (role_key) DO UPDATE SET id = nextval('yah_seq'), machine = excluded.machine, sid = excluded.sid, asked_by = excluded.asked_by,
                        asked_at = now(), taken_at = NULL, refusal = NULL""", (role["name_key"], last["machine"], last["sid"], who.key))
    # La table ne garde que la dernière demande ; qui a fermé quoi se retrouve ici.
    log.warning("fermeture demandée par %r : %r sur %s, session %s", who.key, role["name_key"], last["machine"], last["sid"])
    return {"role": role["name"], "machine": last["machine"]}


def waiting(conn, machine: str) -> list[dict]:
    """Ce que cette machine a à fermer."""
    if delivery.load(conn)["paused_at"] is not None:
        return []
    return [{"id": row["id"], "role": row["name"], "sid": row["sid"], "at": ms(row["asked_at"])} for row in conn.execute(
        """SELECT c.id, a.name, c.sid, c.asked_at FROM closings c JOIN actors a ON a.name_key = c.role_key
           WHERE c.machine = %s AND c.taken_at IS NULL AND c.asked_at > now() - make_interval(secs => %s) ORDER BY c.id""", (machine, LIVE_MS / 1000)).fetchall()]


def take(conn, machine: str, number: int) -> dict:
    """Une fois, par cette machine, à temps, et si rien ne lui est arrivé depuis."""
    row = conn.execute(
        """UPDATE closings c SET taken_at = now() FROM actors a
           WHERE c.id = %s AND c.machine = %s AND c.taken_at IS NULL AND c.asked_at > now() - make_interval(secs => %s) AND a.name_key = c.role_key
                 AND NOT EXISTS (SELECT 1 FROM delivery WHERE paused_at IS NOT NULL)
                 AND NOT EXISTS (SELECT 1 FROM threads t WHERE t.status = 'ouverte' AND t.assignee_key = c.role_key AND t.queue = 'now')
           RETURNING c.id, a.name, c.sid""", (number, machine, LIVE_MS / 1000)).fetchone()
    if row is None:
        raise HTTPException(410, "rien à fermer à ce numéro : trop tard, déjà pris, du travail lui est arrivé, ou pas pour cette machine")
    log.warning("fermeture %d prise par %s : session %s", row["id"], machine, row["sid"])
    return {"id": row["id"], "role": row["name"], "sid": row["sid"]}


def refuse(conn, machine: str, number: int, code: Refusal) -> None:
    """Elle l'avait prise, et n'a pas fermé."""
    if conn.execute("""UPDATE closings SET refusal = %s WHERE id = %s AND machine = %s AND taken_at IS NOT NULL AND refusal IS NULL
                       AND taken_at > now() - make_interval(secs => %s) RETURNING id""", (code, number, machine, CLOSING_MS / 1000)).fetchone() is None:
        raise HTTPException(410, "aucune fermeture prise par cette machine à ce numéro")
    log.warning("fermeture %d non faite par %s : %s", number, machine, code)
