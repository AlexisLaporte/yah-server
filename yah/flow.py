"""Ce qui circule entre les agents, pour leur graphe : combien de tâches chacun porte et a finies, et combien de messages vont de l'un à l'autre.
Des nombres et des noms seulement, jamais un sujet ni un texte."""
from yah.rules import PERSON
from yah.site import Shown


class Load(Shown):
    """Un agent : ses tâches ouvertes aujourd'hui, et celles qu'il a finies dans la période."""
    name: str
    open: int
    done: int


class Exchange(Shown):
    """Des messages de l'un à l'autre, dans ce sens. None : la personne."""
    sender: str | None
    to: str | None
    messages: int


class Flow(Shown):
    days: int
    loads: list[Load]
    exchanges: list[Exchange]


# Ce qu'elle a tapé à l'invite d'une session n'est pas une tâche (site.carried_by).
LOADS = """SELECT a.name, count(*) FILTER (WHERE t.status = 'ouverte') AS open,
                  count(*) FILTER (WHERE t.status = 'faite' AND t.closed_at > now() - make_interval(days => %(days)s)) AS done
           FROM threads t JOIN actors a ON a.name_key = t.assignee_key
           WHERE t.kind = 'demande' AND t.channel <> 'invite' AND a.kind = 'role' AND a.status = 'active' GROUP BY a.name ORDER BY a.name"""

# Un message va à qui porte la demande ; le sien, à qui l'a écrite, ou à qui la porte avec lui. Une info va à son destinataire ; envoyée à un
# groupe ou à tous, elle n'est un échange avec personne. Ce que yah range ou note seul n'est pas un message.
EXCHANGES = """
    WITH said AS (SELECT m.author_key AS sender, ends.receiver
                  FROM thread_messages m JOIN threads t ON t.id = m.thread_id
                  CROSS JOIN LATERAL (SELECT coalesce(t.assignee_key, CASE WHEN t.dest_kind = 'actor' THEN t.dest_key END) AS holder) h
                  CROSS JOIN LATERAL (SELECT CASE WHEN m.author_key IS DISTINCT FROM h.holder THEN h.holder
                                                  WHEN t.author_key <> h.holder THEN t.author_key ELSE t.partner_key END AS receiver) ends
                  WHERE m.at > now() - make_interval(days => %(days)s) AND m.kind <> 'rangee' AND t.channel <> 'invite')
    SELECT s.name AS sender, s.name_key AS sender_key, r.name AS receiver, r.name_key AS receiver_key, count(*) AS n
    FROM said JOIN actors s ON s.name_key = said.sender JOIN actors r ON r.name_key = said.receiver
    WHERE s.name_key <> r.name_key AND s.status = 'active' AND r.status = 'active'
          AND (s.kind = 'role' OR s.name_key = %(person)s) AND (r.kind = 'role' OR r.name_key = %(person)s)
    GROUP BY 1, 2, 3, 4 ORDER BY n DESC, 1, 3"""


def flow(conn, days: int) -> Flow:
    asked = {"days": days, "person": PERSON}
    return Flow(days=days, loads=[Load(**row) for row in conn.execute(LOADS, asked).fetchall()], exchanges=[
        Exchange(sender=None if row["sender_key"] == PERSON else row["sender"], to=None if row["receiver_key"] == PERSON else row["receiver"],
                 messages=row["n"]) for row in conn.execute(EXCHANGES, asked).fetchall()])
