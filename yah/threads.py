"""Les fils : un seul objet pour les messages et les tâches (docs/modele.md, « Le fil »). Ici, leur
lecture : en-têtes, corps, vues d'un acteur, et qui peut les lire. Les gestes sont dans gestures.py.

Un en-tête se lit de toute machine et dit de quoi calculer les vues sur le poste ; un corps, des
participants et des managers au-dessus d'eux, sauf ce qui est adressé à la personne, que le bandeau de
chaque poste montre.
"""
import datetime

from fastapi import HTTPException

from . import agenda
from .actors import Chart
from .rules import PERSON, ms

# Ce qui compte comme non lu par `r.actor_key` dans le fil `t` : ce qu'un autre a écrit après son
# dernier message lu. Un rangement ne regarde que le porteur, et ne lui demande rien s'il vient d'un autre rôle, sauf s'il met
# la demande en « maintenant » ou lui donne l'étoile de la personne : sa file le montre déjà. Et la personne, d'une demande qu'elle a
# tapée à l'invite, a déjà lu la réponse à l'écran : seul un message l'atteint, pas une clôture.
# Une étape finie par son porteur ne s'annonce pas : l'ensemble la montre (steps.py) ; sauf si elle bloquait quelqu'un.
# Un message qui dit à qui il s'adresse n'est à lire que pour eux ; les autres le lisent en ouvrant la demande.
# Close, ce que yah y a écrit de lui-même (rappels, étapes) n'a plus rien à dire ; ce qu'un acteur y a écrit, si.
# Une question qu'on lui retire sans qu'elle y ait écrit n'a plus rien à lui dire.
UNREAD = f"""m.thread_id = t.id AND m.id > r.message_id AND m.author_key IS DISTINCT FROM r.actor_key
            AND (m.kind <> 'rangee' OR (r.actor_key = t.assignee_key AND (m.author_key IS NULL OR m.author_key = '{PERSON}'
                                       OR m.detail->>'queue' = 'now' OR m.detail ? 'starred')))
            AND (m.kind <> 'faite' OR t.part_of IS NULL OR t.blocking OR m.author_key IS DISTINCT FROM t.assignee_key)
            AND (m.channel NOT IN ('rappel', 'etapes') OR t.closed_at IS NULL)
            AND (m.detail->'for' IS NULL OR m.detail->'for' ? r.actor_key)
            AND (m.kind = 'message' OR t.channel <> 'invite' OR r.actor_key IS DISTINCT FROM t.author_key)
            AND (r.actor_key = '{PERSON}' AND t.assignee_key = '{PERSON}' AND t.status = 'abandonnee'
                     AND NOT EXISTS (SELECT 1 FROM thread_messages said
                                     WHERE said.thread_id = t.id AND said.author_key = '{PERSON}')) IS NOT TRUE"""
# Ce qui fait une nouvelle : une relance se dit d'une ligne et ne se lit pas ; elle ne reste pas en nouvelles.
NEW = f"{UNREAD} AND NOT coalesce(m.detail ? 'nudge', false)"
# La boîte de la personne : elle n'a pas de files, ses demandes ouvertes y restent jusqu'à sa réponse.
BOXED = f"t.status = 'ouverte' AND t.assignee_key = '{PERSON}' AND t.starts_after IS NULL"
# Une demande que son porteur n'a encore jamais lue.
UNOPENED = """EXISTS (SELECT 1 FROM thread_reads carrier WHERE carrier.thread_id = t.id AND carrier.actor_key = t.assignee_key
                              AND carrier.message_id < t.id)"""
# Dans une file et jamais lue : son porteur l'y voit « à lire », et pas une seconde fois en nouvelles.
ARRIVED = f"(t.queue IS NOT NULL AND {UNOPENED})"
# Ce qu'un auteur attend d'un autre. Une étape n'y est pas : elle se suit dans son ensemble ; sauf si elle le bloque.
AWAITED = "(part_of IS NULL OR blocking)"
NAMES = """LEFT JOIN actors author ON author.name_key = t.author_key
         LEFT JOIN actors dest ON dest.name_key = t.dest_key
         LEFT JOIN actors assignee ON assignee.name_key = t.assignee_key
         LEFT JOIN actors partner ON partner.name_key = t.partner_key"""
HEADERS = f"""
    SELECT t.*, author.name AS author_name, dest.name AS dest_name, assignee.name AS assignee_name, partner.name AS partner_name,
           assignee.kind AS assignee_kind, partner.kind AS partner_kind,
           (SELECT jsonb_build_object('id', m.id, 'kind', m.kind, 'author', a.name, 'channel', m.channel,
                                      'isNudge', coalesce(m.detail ? 'nudge', false),
                                      'why', CASE WHEN m.channel = 'etapes' THEN m.detail->>'why' END, 'at', floor(extract(epoch FROM m.at) * 1000)::bigint)
            FROM thread_messages m LEFT JOIN actors a ON a.name_key = m.author_key
            WHERE m.thread_id = t.id ORDER BY m.id DESC LIMIT 1) AS last,
           (SELECT jsonb_agg(jsonb_build_object('actor', a.name, 'upTo', r.message_id, 'unread', news.unread, 'addressed', news.addressed) ORDER BY r.actor_key)
            FROM thread_reads r JOIN actors a ON a.name_key = r.actor_key
            CROSS JOIN LATERAL (SELECT count(*) AS unread, count(*) FILTER (WHERE m.author_key = '{PERSON}' AND m.detail->'for' ? r.actor_key) > 0 AS addressed
                                FROM thread_messages m WHERE {UNREAD}) news WHERE r.thread_id = t.id) AS readers,
           (SELECT jsonb_build_object('id', w.id, 'subject', w.subject, 'assignee', a.name)
            FROM threads w JOIN actors a ON a.name_key = w.assignee_key WHERE w.id = t.part_of) AS whole,
           (SELECT count(*) FROM threads b WHERE b.starts_after = t.id AND b.status = 'ouverte') AS blocks,
           (SELECT jsonb_agg(jsonb_build_object('id', s.id, 'subject', s.subject, 'assignee', a.name, 'status', s.status, 'queue', s.queue,
                                                'startsAfter', s.starts_after, 'blocking', s.blocking, 'due', s.due,
                                                'isToRead', s.status = 'ouverte' AND s.starts_after IS NULL AND EXISTS (
                                                    SELECT 1 FROM thread_reads c WHERE c.thread_id = s.id AND c.actor_key = s.assignee_key
                                                                                   AND c.message_id < s.id)) ORDER BY s.id)
            FROM threads s JOIN actors a ON a.name_key = s.assignee_key WHERE s.part_of = t.id) AS steps
    FROM threads t {NAMES}"""
# L'ordre d'une file : ce à quoi la personne tient, puis le rang.
IN_QUEUE = "starred DESC, rank, id"
LIVE = f"""(t.status = 'ouverte' OR EXISTS (SELECT 1 FROM thread_reads r, thread_messages m
                                            WHERE r.thread_id = t.id AND {UNREAD}))"""


def destination(row: dict) -> dict | None:
    if row["dest_kind"] is None:
        return None
    return {"actor": {"actor": row["dest_name"]}, "group": {"group": row["dest_group"]}, "all": {"all": True}}[row["dest_kind"]]


def day_of(day: datetime.date | None) -> str | None:
    return day and day.isoformat()


def author_of(row: dict) -> str | None:
    """Ce que yah écrit lui-même, depuis une de ses pages, est signé de lui ; une session sans rôle, elle, n'a pas de nom."""
    return row["author_name"] or ("yah" if row["author_key"] is None and row["channel"] == "page" else None)


def duty(row: dict) -> tuple[str | None, str | None]:
    """Qui répond d'une demande, et à qui elle est déléguée. À deux avec un humain, il en répond ; sinon, qui l'a demandée. Déléguée à personne : son responsable la fait."""
    if row["assignee_key"] is None:
        return None, None
    pair = [(row[f"{side}_name"], row[f"{side}_kind"]) for side in ("assignee", "partner") if row[f"{side}_key"] is not None]
    human = next((name for name, kind in pair if kind != "role"), None) if len(pair) == 2 else None
    responsible = human or author_of(row) or row["assignee_name"]
    return responsible, next((name for name, _ in pair if name != responsible), None)


def header(row: dict) -> dict:
    """Un fil sans ses corps."""
    responsible, delegate = duty(row)
    return {
        "id": row["id"], "seq": row["seq"], "version": row["version"], "kind": row["kind"],
        "subject": row["subject"], "author": author_of(row), "channel": row["channel"], "to": destination(row),
        "assignee": row["assignee_name"], "partner": row["partner_name"], "responsible": responsible, "delegate": delegate, "status": row["status"], "queue": row["queue"], "rank": row["rank"],
        "starred": row["starred"],
        "priority": row["priority"], "blocking": row["blocking"], "due": day_of(row["due"]),
        "reminders": [day_of(one) for one in row["reminders"]], "returnsOn": day_of(agenda.returns_on(row)),
        "urgency": agenda.urgency(row),
        "ref": row["ref"], "waitingFor": row["waiting_for"] if row["queue"] == "later" else None, "owner": row["owner"], "options": row["options"], "about": row["about"],
        "task": None if row["task_id"] is None else {"role": row["task_role"], "id": row["task_id"]},
        "at": ms(row["created_at"]), "changedAt": ms(row["changed_at"]),
        "closedAt": None if row["closed_at"] is None else ms(row["closed_at"]),
        "last": row["last"], "readers": row["readers"] or [],
        "partOf": row["whole"], "startsAfter": row["starts_after"], "blocks": row["blocks"], "steps": row["steps"] or [],
    }


def placed(rows: list[dict]) -> list[dict]:
    """Les en-têtes de ces demandes, chacun avec sa colonne (agenda.py)."""
    return [{**header(row), "column": agenda.column(row)} for row in rows]


def select(conn, where: str, params: tuple = (), order: str = "t.seq", limit: int | None = None) -> list[dict]:
    return conn.execute(f"{HEADERS} WHERE {where} ORDER BY {order} LIMIT %s", (*params, limit)).fetchall()


def one(conn, number: int) -> dict:
    """Le fil de ce numéro : le sien, ou celui de l'un de ses messages ; 404 sinon."""
    rows = select(conn, "t.id = (SELECT thread_id FROM thread_messages WHERE id = %s)", (number,))
    if not rows:
        raise missing(number)
    return rows[0]


def missing(number: int) -> HTTPException:
    return HTTPException(404, f"aucun fil {number}")


def messages(conn, thread_ids: list[int]) -> dict[int, list[dict]]:
    found: dict[int, list[dict]] = {number: [] for number in thread_ids}
    for row in conn.execute(
            """SELECT m.*, a.name AS author_name,
                      (SELECT array_agg(named.name ORDER BY named.name_key) FROM actors named WHERE m.detail->'for' ? named.name_key) AS to_names
               FROM thread_messages m LEFT JOIN actors a ON a.name_key = m.author_key
               WHERE m.thread_id = ANY(%s) ORDER BY m.id""", (thread_ids,)).fetchall():
        found[row["thread_id"]].append({
            "id": row["id"], "kind": row["kind"], "author": author_of(row), "channel": row["channel"],
            # Le sub Access d'un geste de la page n'a rien à faire chez une session.
            "machine": row["machine"], "session": row["session"] if row["machine"] else None, "text": row["text"], "choice": row["choice"],
            "detail": row["detail"], "to": row["to_names"] or [], "at": ms(row["at"])})
    return found


def whole(conn, rows: list[dict]) -> list[dict]:
    """Ces fils avec leurs messages, et le résultat de leurs étapes closes."""
    bodies = messages(conn, [row["id"] for row in rows])
    found = [{**header(row), "messages": bodies[row["id"]]} for row in rows]
    said = results(conn, [step["id"] for one_ in found for step in one_["steps"]])
    return [{**one_, "steps": [{**step, "result": None if step["status"] == "ouverte" else said.get(step["id"])} for step in one_["steps"]]} for one_ in found]


def participants(conn, thread_ids: list[int]) -> dict[int, set[str]]:
    found: dict[int, set[str]] = {number: set() for number in thread_ids}
    for row in conn.execute("SELECT thread_id, actor_key FROM thread_reads WHERE thread_id = ANY(%s)",
                            (thread_ids,)).fetchall():
        found[row["thread_id"]].add(row["actor_key"])
    return found


def acts_for(chart: Chart, who: str | None, actor_key: str | None) -> bool:
    """`who` est cet acteur, ou un rôle au-dessus de lui. Personne n'est au-dessus de la personne."""
    return who is not None and actor_key is not None and (who == actor_key or chart.is_above(who, actor_key))


def readable(conn, chart: Chart, rows: list[dict], who: str | None, is_agent: bool = False) -> list[dict]:
    """Ceux de ces fils dont `who` peut lire les corps. Ce qui est adressé à la personne se lit de tout poste, pour son
    bandeau ; un agent n'en a pas."""
    members = participants(conn, [row["id"] for row in rows])
    return [row for row in rows if (is_for_person(row) and not is_agent) or row["dest_kind"] == "all"
            or any(acts_for(chart, who, member) for member in members[row["id"]])]


def is_for_person(row: dict) -> bool:
    return row["assignee_key"] == PERSON or row["dest_key"] == PERSON


def is_unopened(one: dict) -> bool:
    """Le porteur de cet en-tête ne l'a encore jamais lu."""
    return any(reader["actor"] == one["assignee"] and reader["upTo"] < one["id"] for reader in one["readers"])


def current(now: list[dict]) -> dict | None:
    """La demande en cours parmi ces en-têtes de « maintenant » : la première que son porteur a lue."""
    return next((one for one in now if not is_unopened(one)), None)


def views(conn, actor_key: str) -> dict:
    """Les quatre vues d'un acteur, sans les corps. Un message non lu sur une demande déjà lue la montre
    aussi dans les nouvelles, sans la sortir de sa file ; jamais lue, elle n'est que dans sa file."""
    news = select(conn, f"""(t.assignee_key = %s AND {BOXED})
                            OR (EXISTS (SELECT 1 FROM thread_reads r, thread_messages m
                                        WHERE r.thread_id = t.id AND r.actor_key = %s AND {NEW})
                                AND NOT (t.assignee_key IS NOT DISTINCT FROM %s AND {ARRIVED}))""",
                  (actor_key, actor_key, actor_key), "t.id")
    mine = select(conn, "t.assignee_key = %s AND t.queue IS NOT NULL", (actor_key,), IN_QUEUE)
    waiting = select(conn, f"""t.status = 'ouverte' AND ((t.author_key = %s AND t.assignee_key <> %s AND {AWAITED})
                                                       OR t.partner_key = %s OR (t.assignee_key = %s AND t.owner IS NOT NULL))""",
                     (actor_key, actor_key, actor_key, actor_key), "t.id")
    return {"news": [header(row) for row in news],
            "now": [header(row) for row in mine if row["queue"] == "now"],
            "later": [header(row) for row in mine if row["queue"] == "later"],
            "waiting": [header(row) for row in waiting]}


# Ce qui attend la personne : les demandes qu'elle porte, sauf celles qui en attendent une autre, et ce qu'elle n'a pas lu. Une demande qui a son jour (`reminders`, gestures.put_off) n'attend
# rien d'elle avant : elle est annoncée une fois, comme un message, puis se tait jusque-là.
ASKED = f"t.assignee_key = '{PERSON}' AND t.status = 'ouverte' AND t.reminders = '{{}}' AND t.starts_after IS NULL"
# Qui attend sa réponse : l'agent qui porte la demande avec elle et lui a passé le tour, sinon celui qui l'a écrite.
ASKING = "coalesce((SELECT a.name_key FROM actors a WHERE a.name_key = t.partner_key AND a.kind = 'role'), t.author_key)"
FOR_PERSON = f"""(({ASKED})
                  OR EXISTS (SELECT 1 FROM thread_reads r, thread_messages m
                             WHERE r.thread_id = t.id AND r.actor_key = '{PERSON}' AND {UNREAD}))"""


def for_person(conn) -> list[dict]:
    """Les en-têtes de ce qui attend la personne, les plus anciens d'abord."""
    return [header(row) for row in select(conn, FOR_PERSON, (), "t.id")]


def count_asked(conn) -> int:
    """Combien de demandes attendent la personne (is_asked)."""
    return conn.execute(f"SELECT count(*) AS n FROM threads t WHERE {ASKED}").fetchone()["n"]


def put_off(conn) -> list[dict]:
    """Les en-têtes de ce qu'elle porte et qui a son jour, le plus proche d'abord."""
    return [header(row) for row in select(conn, f"t.assignee_key = '{PERSON}' AND t.status = 'ouverte' AND t.reminders <> '{{}}'", (), "t.reminders[1], t.id")]


def is_hers(one: dict) -> bool:
    """Cet en-tête est une demande ouverte que porte la personne."""
    return one["status"] == "ouverte" and one["assignee"] == PERSON


def is_asked(one: dict) -> bool:
    """Elle attend la personne : elle la porte, son jour, si elle en a un, est venu, et ce qu'elle attendait est clos."""
    return is_hers(one) and not one["reminders"] and one["startsAfter"] is None


NOTHING = {"now": None, "urgent": {"count": 0, "first": None}}


def in_hand(conn) -> dict[str, dict]:
    """Par rôle : sa demande en cours (`now` : la première de « maintenant » qu'il a lue), et combien sont à faire
    d'abord, avec la plus pressante (`urgent`)."""
    carried: dict[str, list[dict]] = {}
    for row in conn.execute(f"""SELECT t.*, {UNOPENED} AS unopened FROM threads t WHERE status = 'ouverte' AND assignee_key <> %s
                                ORDER BY (queue = 'now') IS TRUE DESC, {IN_QUEUE}""", (PERSON,)).fetchall():
        carried.setdefault(row["assignee_key"], []).append(row)
    found = {}
    for actor_key, rows in carried.items():
        pressing = sorted((row for row in rows if agenda.urgency(row) == "high"), key=agenda.weight)
        doing = next((row for row in rows if row["queue"] == "now" and not row["unopened"]), None)
        found[actor_key] = {"now": brief(doing) if doing else None,
                            "urgent": {"count": len(pressing), "first": brief(pressing[0]) if pressing else None}}
    return found


def brief(row: dict) -> dict:
    return {**{name: row[name] for name in ("id", "subject", "starred", "priority", "blocking")}, "due": day_of(row["due"]),
            "urgency": agenda.urgency(row), "changedAt": ms(row["changed_at"])}


def tally(conn) -> dict[str | None, dict]:
    """Par acteur : combien de fils dans chacune de ses vues (`infos` : ceux des nouvelles qui ne demandent rien), sa demande en cours, ce qu'il a à faire d'abord, ce
    qu'il attend de la personne aujourd'hui (ASKED), et combien de demandes le bloquent (`held`). Sous None, ce qu'attend un auteur sans rôle."""
    rows = conn.execute(f"""
        WITH live AS (SELECT * FROM threads WHERE status = 'ouverte'),
        places (actor, place, id) AS (
            SELECT t.assignee_key, 'news', t.id FROM live t WHERE {BOXED}
            UNION SELECT r.actor_key, 'news', t.id FROM thread_reads r JOIN threads t ON t.id = r.thread_id
                  WHERE EXISTS (SELECT 1 FROM thread_messages m WHERE {NEW})
                        AND NOT (t.assignee_key IS NOT DISTINCT FROM r.actor_key AND {ARRIVED})
            UNION SELECT r.actor_key, 'infos', t.id FROM thread_reads r JOIN threads t ON t.id = r.thread_id
                  WHERE t.kind = 'info' AND EXISTS (SELECT 1 FROM thread_messages m WHERE {UNREAD})
            UNION SELECT assignee_key, queue, id FROM live WHERE queue IS NOT NULL
            UNION SELECT author_key, 'waiting', id FROM live WHERE author_key <> assignee_key AND {AWAITED}
            UNION SELECT assignee_key, 'waiting', id FROM live WHERE owner IS NOT NULL
            UNION SELECT partner_key, 'waiting', id FROM live WHERE partner_key IS NOT NULL
            UNION SELECT author_key, 'held', id FROM live WHERE author_key <> assignee_key AND blocking
            UNION SELECT {ASKING}, 'asked', t.id FROM live t WHERE {ASKED}
            UNION SELECT {ASKING}, 'blocked', t.id FROM live t WHERE {ASKED} AND t.blocking)
        SELECT p.actor, {', '.join(f"count(*) FILTER (WHERE p.place = '{one}') AS {one}_n"
                                          for one in ('news', 'infos', 'now', 'later', 'waiting', 'held', 'asked', 'blocked'))}
        FROM places p GROUP BY p.actor""").fetchall()
    work = in_hand(conn)
    return {row["actor"]: {**work.get(row["actor"], NOTHING), "counts": {one: row[f"{one}_n"] for one in ("news", "infos", "now", "later", "waiting")},
                           "waitsPerson": {"open": row["asked_n"], "blocking": row["blocked_n"]}, "held": row["held_n"]} for row in rows}


def awaited(conn) -> dict[str, list[str]]:
    """Par rôle, chez qui sont ses demandes ouvertes : les autres rôles, les bloquantes d'abord, et les personnes
    extérieures. Une étape est attendue par le porteur de son ensemble. Pas la personne : ce qu'elle doit est compté à part (`waitsPerson`)."""
    found: dict[str, list[str]] = {}
    for row in conn.execute("""SELECT coalesce(w.assignee_key, t.author_key) AS author_key, t.assignee_key, t.owner, a.name
                               FROM threads t JOIN actors a ON a.name_key = t.assignee_key LEFT JOIN threads w ON w.id = t.part_of
                               WHERE t.status = 'ouverte' AND t.assignee_key <> %s
                                     AND (coalesce(w.assignee_key, t.author_key) <> t.assignee_key OR t.owner IS NOT NULL)
                               ORDER BY t.blocking DESC, t.id""", (PERSON,)).fetchall():
        for who, name in ((row["author_key"], row["name"] if row["author_key"] != row["assignee_key"] else None), (row["assignee_key"], row["owner"])):
            if name and who and name not in found.setdefault(who, []):
                found[who].append(name)
    return found


def starred_by(conn, thread_ids: list[int]) -> dict[int, str | None]:
    """Qui a posé l'étoile de chacun de ces fils."""
    return {row["thread_id"]: row["name"] for row in conn.execute(
        """SELECT DISTINCT ON (m.thread_id) m.thread_id, a.name
           FROM thread_messages m LEFT JOIN actors a ON a.name_key = m.author_key
           WHERE m.thread_id = ANY(%s) AND m.kind = 'rangee' AND m.detail ? 'starred' ORDER BY m.thread_id, m.id DESC""",
        (thread_ids,)).fetchall()}


def results(conn, thread_ids: list[int]) -> dict[int, str | None]:
    """Le texte de la dernière clôture de chacun de ces fils."""
    return {row["thread_id"]: row["text"] for row in conn.execute(
        """SELECT DISTINCT ON (thread_id) thread_id, text FROM thread_messages
           WHERE thread_id = ANY(%s) AND kind IN ('faite', 'abandonnee') ORDER BY thread_id, id DESC""",
        (thread_ids,)).fetchall()}


def closures(conn, role_keys: list[str], limit: int, days: int | None = None) -> list[dict]:
    """Les dernières demandes closes de ces rôles, chacune avec son résultat."""
    rows = select(
        conn, "t.assignee_key = ANY(%s) AND t.closed_at IS NOT NULL AND (%s::int IS NULL OR t.closed_at > now() - make_interval(days => %s::int))",
        (role_keys, days, days), "t.closed_at DESC, t.id DESC", limit)
    said = results(conn, [row["id"] for row in rows])
    return [{**header(row), "result": said.get(row["id"])} for row in rows]
