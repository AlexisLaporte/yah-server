"""La relance : une session ouverte et au repos, avec du travail en « maintenant », en est avertie par un message de yah dans
chaque demande arrêtée, tous à la fois : son poste n'ouvre qu'un tour pour l'ensemble.

Chaque tour coûte à la personne : une fois par demande et par jour, PER_PASS rôles par passage de l'horloge, PER_DAY tours par
jour. Elle coupe tout d'une case sur ses réglages (preferences.py). La relance n'autorise rien : elle ne demande que de reprendre.
"""
import time

from . import delivery
from .moves import Speaker, begin, say
from .preferences import current
from .rules import key
from .team import team

REST_MS = 15 * 60_000
PER_PASS = 3
PER_DAY = 54
# La première version de l'extension qui l'annonce sans rouvrir une session fermée.
SINCE_MOD = (0, 103, 0)
YAH = Speaker(None, "rappel", None, None)
TEXT = ("Ta session est au repos, et cette demande est en « maintenant » : reprends-la, clos-la, ou écris ce qu'elle attend (outil task, "
        "update, when). Cette relance ne donne aucun accord : s'il en faut un de la personne, pose-lui la question (outil ask).")
# Ce qui est vraiment à l'arrêt : ni tapé à l'invite, ni découpé en étapes que d'autres font, ni chez un rôle qu'une demande
# bloquante retient ailleurs, ni relancé depuis un jour.
STOPPED = """
    SELECT t.id, t.assignee_key FROM threads t
    WHERE t.status = 'ouverte' AND t.queue = 'now' AND t.channel <> 'invite' AND t.assignee_key = ANY(%s)
          AND NOT EXISTS (SELECT 1 FROM threads s WHERE s.part_of = t.id AND s.status = 'ouverte' AND s.assignee_key <> t.assignee_key)
          AND NOT EXISTS (SELECT 1 FROM threads b WHERE b.author_key = t.assignee_key AND b.assignee_key <> t.assignee_key
                                                        AND b.status = 'ouverte' AND b.blocking)
          AND NOT EXISTS (SELECT 1 FROM thread_messages m WHERE m.thread_id = t.id AND m.detail ? 'nudge' AND m.at > now() - interval '1 day')
    ORDER BY t.id"""


def knows(mod: str | None) -> bool:
    return mod is not None and tuple(map(int, mod.split("."))) >= SINCE_MOD


def resting(conn) -> list[str]:
    """Les rôles ouverts et au repos depuis assez longtemps, le plus ancien d'abord. Au travail, à une question, ou une question
    posée à la personne : non. Sur une machine muette, on ne sait pas."""
    found, at = team(conn), int(time.time() * 1000)
    able = {one["machine"] for one in found["machines"] if not one["stale"] and knows(one["mod"])}
    roles = [role for group in found["groups"] for role in group["roles"]
             if role["state"] == "idle" and at - role["since"] >= REST_MS and all(one["machine"] in able for one in role["open"])]
    return [key(role["role"]) for role in sorted(roles, key=lambda role: role["since"])]


def spent(conn) -> int:
    """Les tours ouverts ainsi depuis un jour : les messages d'un même passage chez un même rôle n'en font qu'un."""
    return conn.execute("""SELECT count(DISTINCT (t.assignee_key, m.at)) AS n FROM thread_messages m JOIN threads t ON t.id = m.thread_id
                           WHERE m.detail ? 'nudge' AND m.at > now() - interval '1 day'""").fetchone()["n"]


def nudge(conn) -> int:
    """Un passage ; rend le nombre de demandes relancées."""
    if not current().nudges or delivery.load(conn)["paused_at"] is not None:
        return 0
    roles = resting(conn)
    if not roles:
        return 0
    with conn.transaction():
        begin(conn)
        stopped: dict[str, list[int]] = {}
        for row in conn.execute(STOPPED, (roles,)).fetchall():
            stopped.setdefault(row["assignee_key"], []).append(row["id"])
        most = min(PER_PASS, PER_DAY - spent(conn)) if stopped else 0
        chosen = [number for role in [one for one in roles if one in stopped][:max(most, 0)] for number in stopped[role]]
        for number in chosen:
            say(conn, number, YAH, "rangee", TEXT, detail={"nudge": True})
        # Un nouveau repère, sans nouvelle version ni nouvelle date : la demande, elle, n'a pas changé.
        conn.execute("UPDATE threads SET seq = nextval('yah_seq') WHERE id = ANY(%s)", (chosen,))
    return len(chosen)
