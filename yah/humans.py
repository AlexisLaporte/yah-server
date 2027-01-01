"""Les humains d'un groupe : une personne qui a son propre compte, que celle de cet espace fait entrer dans un de ses groupes. Ses pages :
groups_page.py, seule porte d'un compte vers l'espace d'un autre.

1. Elle y entre et en sort par un geste de la personne de l'espace, dans son compte ; une session n'a aucun geste sur les membres.
2. Elle voit le brief et l'en cours du groupe ; les demandes que portent ses rôles et ses humains : le titre, l'état et le porteur ; et ce qui y est écrit
   depuis son arrivée : la demande, son résultat, et ce que les rôles du groupe s'y disent, sauf avec la personne. Ce que la personne tape à l'invite d'une session n'y est jamais ;
   ce qu'elle demande à un rôle par ses pages, l'état et le porteur seuls : le titre en est sa première ligne. D'un rôle venu d'un autre groupe, rien d'avant sa venue ;
   d'une tâche qu'on lui passe, la demande et ce qui suit le passage ; d'une tâche venue d'un autre groupe et portée par un autre, l'état et le porteur seuls. Une session qui écrit là où elle lit en est prévenue (tools/call.py).
3. Elle porte des demandes, y répond et les clôt. Une session du groupe lui en confie, comme à un rôle.
4. Ce qu'elle demande à une session attend la personne de l'espace, qui seule la lui passe.
5. Son texte ne vaut jamais l'accord de la personne : yah le dit à la session qui le lit (tools/words.py).

Tout ce module se lit dans la base de l'espace ; le lien entre les comptes est vérifié avant (groups_page.py).
"""
import unicodedata

from fastapi import HTTPException

from . import actors, agenda, digest, gestures, names, settings, steps, turns
from .locks import CHART, lock
from .mask import masked
from .documents import Text
from .members import TABLES, WORKER, Member, guests_of, members, names_in
from .moves import Speaker
from .rules import ALREADY, PERSON, Refused, is_line, is_short, key
from .threads import select

TITLE_MAX = 120
NAME_MAX = 40
CLOSED_SHOWN, CLOSED_DAYS = 30, 30
# Ce qu'un humain peut avoir demandé et pas encore vu clore, et demander en un jour.
WAITING_MAX, DAY_MAX = 20, 40


def groups(conn) -> list[str]:
    return [row["name"] for row in conn.execute("SELECT name FROM projects WHERE status = 'active' ORDER BY name").fetchall()]


def add(conn, account: int, link: int, name: str, group: str, place: str = WORKER, who: Speaker | None = None) -> None:
    """La personne de l'espace (`who`) fait entrer ce compte dans ce groupe, à cette place, ou l'y change. Ce qui est déjà écrit lui reste fermé ; changer de place ne
    ferme ni n'ouvre rien à lire."""
    if place not in (TABLES if settings.has_places() else (WORKER,)):
        raise HTTPException(422, "place inconnue")
    lock(conn, CHART)
    gestures.begin(conn)
    if group not in groups(conn):
        raise HTTPException(404, f"groupe inconnu ou archivé : « {group} »")
    actor_key = seat(conn, account, name)
    now = next((one for one in members(conn) if one.actor_key == actor_key and one.group == group and one.link == link), None)
    if now and now.place == place:
        raise HTTPException(409, f"« {name} » est déjà dans « {group} »{'' if place == WORKER else ', et l’observe'}", ALREADY)
    if now and now.is_worker:
        release(conn, who, now, f"{now.name} observe désormais le groupe « {group} » : il n'y porte plus rien.")
    for table in TABLES.values():
        conn.execute(f"UPDATE {table} SET left_at = now() WHERE actor_key = %s AND group_name = %s AND left_at IS NULL", (actor_key, group))
    conn.execute(f"""INSERT INTO {TABLES[place]} (actor_key, group_name, account, link, since) VALUES (%s, %s, %s, %s, coalesce(%s, nextval('yah_seq')))
                     ON CONFLICT (actor_key, group_name) DO UPDATE SET link = excluded.link, since = excluded.since, added_at = now(), left_at = NULL""",
                 (actor_key, group, account, link, now and now.since))
    if now:
        conn.execute(f"UPDATE {TABLES[place]} SET added_at = %s WHERE actor_key = %s AND group_name = %s", (now.added_at, actor_key, group))


def seat(conn, account: int, name: str) -> str:
    """Le nom de ce compte ici : celui qu'il a déjà, ou `name`."""
    if not is_short(name) or key(name) == PERSON:
        raise Refused(f"« {name} » ne peut pas nommer quelqu'un dans un groupe : 80 caractères au plus, lettres, chiffres, espace et « _.@- »")
    held = known(conn, account)
    actor_key = held["actor_key"] if held else names.key_of(conn, name)
    there = actors.get(conn, actor_key)
    if held is None and there is not None:
        raise HTTPException(409, f"« {name} » est déjà le nom d'un rôle : renomme-le d'abord")
    if there is None:
        conn.execute("""INSERT INTO actors (name_key, name, kind, rank, status, version, author_machine, author_surface)
                        VALUES (%s, %s, 'human', 0, 'active', 1, 'yah', 'compte')""", (actor_key, name))
    elif there["status"] != "active":
        conn.execute("UPDATE actors SET status = 'active', version = version + 1, seq = nextval('yah_seq'), at = now() WHERE name_key = %s", (actor_key,))
    return actor_key


def known(conn, account: int) -> dict | None:
    """Le nom qu'a déjà ce compte ici, à quelque place que ce soit."""
    return conn.execute("""SELECT actor_key FROM humans WHERE account = %(account)s UNION SELECT actor_key FROM observers WHERE account = %(account)s
                           UNION SELECT actor_key FROM task_guests WHERE account = %(account)s""", {"account": account}).fetchone()


def release(conn, who: Speaker | None, one: Member, reason: str) -> None:
    """Ce qu'il portait là revient à qui l'avait demandé."""
    if who is None:
        raise RuntimeError("changer de place : dire qui le fait")
    turns.leave(conn, who, one.actor_key, reason, one.group)
    gestures.give_back(conn, who, [one.actor_key], reason, one.group)


def is_free(conn, name: str, owner: str, account: int | None) -> bool:
    """Ce nom peut-il désigner une personne neuve ici ? Ni celui de la personne de l'espace, ni celui d'un rôle ou d'un membre, même archivé ou renommé,
    à la casse et aux accents près. Qui a déjà un nom ici le garde."""
    if account and known(conn, account):
        return True
    if not is_line(name, NAME_MAX) or not folded(name) or not all(is_plain(c) for c in unicodedata.normalize("NFC", name)):
        return False
    taken = [row["name"] for row in conn.execute("SELECT name FROM actors UNION SELECT name_key FROM actor_names").fetchall()]
    return folded(name) not in {folded(one) for one in (*taken, owner, PERSON, "yah")}


# Des lettres latines qui passent pour une autre, sans être cette lettre accentuée.
ODD = set("ıĸŀĿŉſ")
# Ce qui se confond à l'écran, une fois la casse et les accents ôtés.
ALIKE = str.maketrans("i1|0łøđħŧ", "lllolodht")


def is_plain(c: str) -> bool:
    """Une lettre latine, accentuée ou non, un chiffre ordinaire, une espace ou un trait d'union."""
    return c in " -" or c in "0123456789" or c not in ODD and unicodedata.category(c) in ("Lu", "Ll") and (c < "\u0180" or "\u1e00" <= c <= "\u1eff") and unicodedata.name(c).startswith("LATIN")


def folded(name: str) -> str:
    """Les lettres et chiffres seuls, sans casse ni accent : deux noms qu'on confondrait."""
    return "".join(c for c in unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", name).casefold()) if unicodedata.category(c)[0] in "LN").translate(ALIKE)


def remove(conn, account: int, group: str, who: Speaker) -> None:
    """Il en sort ; ce qu'il portait là revient à qui l'avait demandé."""
    lock(conn, CHART)
    gestures.begin(conn)
    closed = [conn.execute(f"UPDATE {table} SET left_at = now() WHERE account = %s AND group_name = %s AND left_at IS NULL RETURNING actor_key", (account, group)).fetchone()
              for table in TABLES.values()]
    row = next(filter(None, closed), None)
    if row is None:
        raise HTTPException(404, f"cette personne n'est pas dans « {group} »")
    name = actors.get(conn, row["actor_key"])["name"]
    turns.leave(conn, who, row["actor_key"], f"{name} n'est plus dans le groupe « {group} ».", group)
    gestures.give_back(conn, who, [row["actor_key"]], f"{name} n'est plus dans le groupe « {group} ».", group)
    rest(conn, row["actor_key"])


def rest(conn, actor_key: str) -> None:
    """Sans plus aucun groupe ni tâche ici, son nom est rangé."""
    if not conn.execute("""SELECT 1 FROM humans WHERE actor_key = %(key)s AND left_at IS NULL
                           UNION SELECT 1 FROM observers WHERE actor_key = %(key)s AND left_at IS NULL
                           UNION SELECT 1 FROM task_guests WHERE actor_key = %(key)s AND left_at IS NULL""", {"key": actor_key}).fetchone():
        conn.execute("UPDATE actors SET status = 'archived', version = version + 1, seq = nextval('yah_seq'), at = now() WHERE name_key = %s", (actor_key,))


# ---------- Ce qu'il voit ----------

def tasks(conn, me: Member) -> list[dict]:
    """Les demandes du groupe, les siennes d'abord ; ou celle qui lui est ouverte seule."""
    (where, values, crew), known = scope(conn, me), everyone(conn)
    rows = select(conn, f"""{where} AND (t.status = 'ouverte' OR t.id IN (
                                SELECT c.id FROM threads c WHERE c.closed_at > now() - make_interval(days => {CLOSED_DAYS}) AND c.closed_at > %s))""",
                  (*values, me.added_at), "t.status = 'ouverte' DESC, t.closed_at DESC, t.id DESC")
    closed = [row for row in rows if row["status"] != "ouverte"][:CLOSED_SHOWN]
    shown = [row for row in rows if row["status"] == "ouverte"] + closed
    said = texts(conn, me, [row["id"] for row in shown])
    foreign = from_elsewhere(conn, me.group, [row["id"] for row in shown]) if me.task is None else {}
    return sorted((public(known, me, row, said.get(row["id"], []), foreign.get(row["id"]), crew) for row in shown), key=lambda one: (one["status"] != "ouverte", not one["isMine"]))


# Une demande du groupe : un de ses rôles la porte, ou un humain à qui elle a été confiée là ; et ce que ce membre a demandé.
SEEN = """t.kind = 'demande' AND t.channel <> 'invite' AND (EXISTS (SELECT 1 FROM unnest(%s::text[], %s::timestamptz[]) AS held (role, since)
          WHERE held.role = t.assignee_key AND (held.since IS NULL OR t.created_at >= held.since)) OR (t.human_group = %s AND (%s IN (t.author_key, t.partner_key)
          OR EXISTS (SELECT 1 FROM actors h WHERE h.name_key = t.assignee_key AND h.kind = 'human'))))"""


def crew_of(chart: actors.Chart, group: str) -> list[dict]:
    """Les rôles d'un groupe, tels qu'une autre personne les connaît : un rôle privé n'en est pas."""
    return [row for row, _ in chart.in_order(group) if not row["is_private"]]


def scope(conn, me: Member) -> tuple[str, tuple, dict]:
    """Les demandes qu'il voit : la condition, ses valeurs ; et les rôles du groupe, depuis quand."""
    if me.task is not None:
        return "t.kind = 'demande' AND t.channel <> 'invite' AND t.id = %s", (me.task,), {}
    roles = [row["name_key"] for row in crew_of(actors.chart(conn), me.group)]
    came = arrivals(conn, roles, me.group)
    crew = {one: came.get(one) for one in roles}
    return SEEN, (roles, [*crew.values()], me.group, me.actor_key), crew


def everyone(conn) -> dict[str, dict]:
    """Tous ceux qui ont un nom ici, en service ou non : de quoi dire, ou taire, qui a écrit."""
    return {row["name_key"]: row for row in conn.execute("SELECT name_key, name, kind, group_name, is_private, status FROM actors").fetchall()}


def arrivals(conn, roles: list[str], group: str) -> dict:
    """Quand sont venus dans ce groupe ceux de ces rôles qui ont été ailleurs, la dernière fois ; ou quand ils ont cessé d'être privés, si c'est après."""
    return {row["name_key"]: row["at"] for row in conn.execute(
        """SELECT name_key, max(at) AS at FROM (SELECT name_key, shown_at AS at FROM actors WHERE name_key = ANY(%s) AND shown_at IS NOT NULL UNION ALL
           (SELECT h.name_key, min(h.at) AS at FROM actor_history h
           JOIN (SELECT name_key, max(version) AS version FROM actor_history WHERE name_key = ANY(%s) AND group_name IS DISTINCT FROM %s GROUP BY name_key) away
             ON away.name_key = h.name_key AND h.version > away.version GROUP BY h.name_key)) came GROUP BY name_key""", (roles, roles, group)).fetchall()}


def texts(conn, me: Member, ids: list[int]) -> dict[int, list[dict]]:
    """Ce qui est écrit dans ces demandes depuis son arrivée, et rien d'avant, sauf la demande elle-même si elle lui est ouverte seule ; rien de ce qu'écrit un rôle privé, ou
    qu'il a écrit quand il l'était ; ni, devant une seule tâche, les phrases de yah sur qui la suit ; avec le premier et le dernier passage de chacune,
    et qui la portait alors (`carrier`, vide si elle n'a jamais été passée)."""
    found: dict[int, list[dict]] = {}
    known = names.Names(conn)
    for row in conn.execute("""SELECT m.id, m.thread_id, m.kind, m.author_key, m.text, m.at, coalesce((m.detail->>'turn')::boolean, false) AS is_turn, p.first_pass, p.last_pass, p.shared_from,
                                      coalesce((SELECT b.detail->>'to' FROM thread_messages b WHERE b.thread_id = m.thread_id AND b.kind = 'passee' AND b.id <= m.id ORDER BY b.id DESC LIMIT 1),
                                               (SELECT b.detail->>'from' FROM thread_messages b WHERE b.thread_id = m.thread_id AND b.kind = 'passee' ORDER BY b.id LIMIT 1)) AS carrier
                               FROM thread_messages m LEFT JOIN actors w ON w.name_key = m.author_key
                               LEFT JOIN LATERAL (SELECT min(id) FILTER (WHERE kind = 'passee') AS first_pass, max(id) FILTER (WHERE kind = 'passee') AS last_pass,
                                                         max(id) FILTER (WHERE detail->>'opens' = %s) AS shared_from
                                                  FROM thread_messages
                                                  WHERE thread_id = m.thread_id AND (kind = 'passee' OR id = m.thread_id)) p ON true
                               WHERE m.thread_id = ANY(%s) AND (m.id >= %s OR m.id = %s) AND m.text IS NOT NULL AND m.kind <> 'rangee' AND m.channel <> 'invite'
                                 AND NOT coalesce(w.is_private, false) AND (w.shown_at IS NULL OR m.at >= w.shown_at)
                                 AND (%s::bigint IS NULL OR NOT coalesce(m.detail ? 'crew', false)) ORDER BY m.id""", (me.actor_key, ids, me.since, me.task, me.task)).fetchall():
        found.setdefault(row["thread_id"], []).append({**row, "carrier": known.key(row["carrier"]) if row["carrier"] else None})
    return found


def from_elsewhere(conn, group: str, ids: list[int]) -> dict[int, str]:
    """Celles de ces demandes qui viennent d'un autre groupe, ou d'un rôle privé, et ce qui s'en dit à la place du titre : leur auteur, ou un de ceux qui les ont
    portées, n'était pas de celui-ci quand elles ont été écrites. Fermé par défaut : un nom que yah ne connaît plus n'en est pas."""
    every = conn.execute("SELECT name_key, is_private FROM actors WHERE kind = 'role' AND group_name = %s", (group,)).fetchall()
    hidden = {row["name_key"] for row in every if row["is_private"]}
    roles = [row["name_key"] for row in every if not row["is_private"]]
    came, known = arrivals(conn, roles, group), names.Names(conn)
    found = {}
    for row in conn.execute("""SELECT t.id, t.created_at, t.author_key, t.assignee_key, t.human_group,
                                      (SELECT array_agg(m.detail ->> 'from') FROM thread_messages m WHERE m.thread_id = t.id AND m.kind = 'passee') AS carriers
                               FROM threads t WHERE t.id = ANY(%s)""", (ids,)).fetchall():
        involved = {row["author_key"], row["assignee_key"], *(known.key(name) if name else "" for name in row["carriers"] or [])} - {None, PERSON}
        for one in involved:
            if one in roles:
                is_ours = one not in came or row["created_at"] >= came[one]
            else:
                is_ours = row["human_group"] == group and gestures.is_human(conn, one)
            if not is_ours:
                found[row["id"]] = HIDDEN if involved & hidden else ELSEWHERE
    return found


def news(conn, me: Member, after: int, upto: int, owner: str, path: str) -> list[digest.Line]:
    """Ce que lui dit un récapitulatif (post.py) : les demandes qu'il porte, seul ou à son tour, et les réponses à celles qu'il a faites, si sa page les montre.
    Rien de ce qui précède son dernier mot ; rien non plus à qui observe : il lit quand il veut."""
    if not me.is_worker:
        return []
    (where, values, _), known = scope(conn, me), everyone(conn)
    rows = select(conn, f"""{where} AND (t.assignee_key = %s AND t.status = 'ouverte' OR t.author_key = %s AND t.assignee_key <> %s)
                            AND EXISTS (SELECT 1 FROM thread_messages m WHERE m.thread_id = t.id AND m.id > %s AND m.id <= %s)""",
                  (*values, me.actor_key, me.actor_key, me.actor_key, after, upto), "t.id")
    said, found = texts(conn, me, [row["id"] for row in rows]), []
    for row in rows:
        is_mine, those = row["assignee_key"] == me.actor_key, said.get(row["id"], [])
        answered = max((one["id"] for one in those if one["author_key"] == me.actor_key), default=0)
        # Une demande sans texte n'a que son titre : son ouverture n'est pas dans `those`.
        is_passed = any(one["first_pass"] for one in those)
        opening = {"id": row["id"], "kind": "message", "author_key": row["author_key"], "is_turn": False}
        shown = [one for one in those if one["id"] != row["id"] and (is_shown(me, row, one) if is_mine or one["kind"] not in gestures.CLOSED else row["status"] == one["kind"])]
        fresh = [one for one in (*([opening] if is_mine and row["id"] >= me.since and not is_passed else []), *shown)
                 if max(after, answered) < one["id"] <= upto and one["author_key"] not in (None, me.actor_key)]
        if not fresh:
            continue
        one = fresh[0] if fresh[0]["id"] == row["id"] else next((each for each in reversed(fresh) if each["kind"] == "passee"), fresh[-1])
        who = name_of(known, me, one["author_key"])
        found.append(digest.Line(digest.titled(row["subject"]), digest.said_of(one["id"] == row["id"], one["kind"], {"turn": one["is_turn"]}, is_mine),
                                 owner if who == PERSON else who, path, is_mine, f"{me.group}, chez {owner}" if me.task is None else f"chez {owner}"))
    return found


def is_shared(me: Member, row: dict) -> bool:
    """Il la porte à deux avec un agent (turns.py), que ce soit son tour ou non."""
    return row["partner_key"] is not None and me.actor_key in (row["assignee_key"], row["partner_key"])


def is_shown(me: Member, row: dict, one: dict) -> bool:
    """Ce message d'une demande est-il pour lui ? Les siens ; d'une tâche qu'il porte, ce qui suit son passage chez lui, et à deux, ce qui suit le jour où ils la partagent ; d'une qu'il a demandée, ce qui
    précède son premier passage à un autre, puis les mots de la personne quand elle lui revient."""
    if one["author_key"] == me.actor_key or me.task is not None:
        return True
    if is_shared(me, row):
        return one["shared_from"] is not None and one["id"] >= one["shared_from"]
    if row["assignee_key"] == me.actor_key:
        return one["last_pass"] is None or one["id"] >= one["last_pass"]
    if row["author_key"] != me.actor_key:
        return False
    return one["first_pass"] is None or one["id"] < one["first_pass"] or (
        row["assignee_key"] == PERSON and one["author_key"] == PERSON and one["id"] > one["last_pass"])


def is_exchange(me: Member, row: dict, one: dict, crew: dict) -> bool:
    """Ce que les rôles du groupe (`crew`, et depuis quand) s'écrivent dans une de ses demandes. Seulement tant qu'un rôle du groupe la porte :
    ce qu'un rôle dit à un humain, la personne ou un autre invité, est entre eux deux. De même s'il répond à celui qui a écrit la demande : lui seul le lit."""
    if row["author_key"] not in crew and row["author_key"] != me.actor_key:
        return False
    if one["author_key"] not in crew or (row["assignee_key"] if one["carrier"] is None else one["carrier"]) not in crew:
        return False
    came = crew[one["author_key"]]
    return came is None or one["at"] >= came


def group_texts(conn, me: Member) -> dict[str, str]:
    """Le brief et l'en cours du groupe, tels qu'ils sont aujourd'hui."""
    found = {kind: Text(me.group, kind).live(conn) for kind in ("brief", "chantier")}
    return {kind: masked(row["body"]) for kind, row in found.items() if row}


ELSEWHERE = "Une demande d'un autre groupe"
HIDDEN = "Une demande d'un rôle privé"
TYPED = "Une demande de la personne"


def public(known: dict[str, dict], me: Member, row: dict, said: list[dict], foreign: str | None, crew: dict) -> dict:
    """Ce qu'il lit d'une demande ; un secret de forme connue y est masqué. `foreign` : ce qui se dit d'elle si elle vient d'ailleurs."""
    is_mine, is_asked = row["assignee_key"] == me.actor_key, row["author_key"] == me.actor_key
    is_for_me = is_mine or is_asked or is_shared(me, row) or me.task is not None
    is_typed = row["author_key"] == PERSON and not is_for_me
    is_closed_to_me = is_typed or foreign is not None and not is_for_me
    if is_closed_to_me:
        said = []
    first = next((one for one in said if one["id"] == row["id"]), None)
    last = next((one for one in reversed(said) if one["kind"] in gestures.CLOSED), None) if row["status"] != "ouverte" else None
    if last is not None and last["author_key"] == PERSON and not is_for_me:
        # Ses mots à elle, en closant la tâche d'un rôle.
        said, last = [one for one in said if one is not last], None
    title = TYPED if is_typed else foreign if is_closed_to_me else masked(row["subject"])
    return {"id": row["id"], "version": row["version"], "title": title, "isTyped": is_typed, "isElsewhere": is_closed_to_me and not is_typed, "isPrivate": is_closed_to_me and foreign == HIDDEN, "status": row["status"], "column": agenda.column(row) if row["status"] == "ouverte" else None,
            "priority": row["priority"], "due": row["due"], "carrier": name_of(known, me, row["assignee_key"]),
            "isAgent": (known.get(row["assignee_key"]) or {}).get("kind") == "role" and known[row["assignee_key"]]["status"] == "active",
            "author": name_of(known, me, row["author_key"]), "isMine": is_mine, "isAsked": is_asked, "isShared": is_shared(me, row),
            "partner": row["partner_key"] and name_of(known, me, row["partner_key"]),
            "options": [masked(one) for one in row["options"] or []] if is_mine and is_shared(me, row) else [],
            # Écrite avant son arrivée ; sinon, une demande sans texte n'a que son titre.
            "isBefore": row["id"] < me.since and me.task is None, "isAlone": me.task is not None, "text": first and masked(first["text"]), "result": last and masked(last["text"]),
            "messages": [{"id": one["id"], "author": name_of(known, me, one["author_key"]), "text": masked(one["text"]), "at": one["at"]}
                         for one in said if one is not first and one is not last and (is_shown(me, row, one) or foreign is None and is_exchange(me, row, one, crew))]}


def name_of(known: dict[str, dict], me: Member, actor_key: str | None) -> str:
    """Le nom d'un acteur du groupe. Un rôle d'ailleurs n'est pas nommé : les autres groupes ne le regardent pas. Devant une seule tâche, personne ne l'est, sauf la
    personne de l'espace : le nom d'un agent dirait le groupe."""
    if actor_key is None:
        return "yah"
    if actor_key == me.actor_key:
        return "toi"
    if actor_key == PERSON:
        return PERSON
    row = known.get(actor_key)
    if row is None:
        return "quelqu'un du groupe"
    if me.task is not None:
        return "une autre personne" if row["kind"] == "human" else "un agent"
    if row["kind"] == "human":
        return row["name"]
    if row["group_name"] != me.group:
        return "une session d'un autre groupe"
    return "un rôle privé" if row["is_private"] else row["name"]


def carriers(conn, me: Member) -> list[str]:
    """À qui il peut demander quelque chose : les rôles du groupe, et la personne de l'espace."""
    return [row["name"] for row in crew_of(actors.chart(conn), me.group)]


# ---------- Ce qu'il fait ----------

def speaker(me: Member) -> Speaker:
    return Speaker(me.actor_key, "membre", None, f"compte {me.account}")


def visible(conn, me: Member, number: int) -> dict:
    """La demande, s'il la voit ; sinon la réponse d'un numéro inconnu."""
    where, values, _ = scope(conn, me)
    rows = select(conn, f"t.id = %s AND {where}", (number, *values))
    if not rows:
        raise HTTPException(404, "aucune tâche à ce numéro dans ce groupe")
    return rows[0]


def check_worker(me: Member) -> None:
    if not me.is_worker:
        raise HTTPException(403, "tu observes ce groupe : tu le lis, sans y écrire ni y recevoir de tâche")


def ask(conn, me: Member, title: str, text: str | None, to: str | None) -> dict:
    """Une demande à la personne de l'espace. `to` : la session du groupe qu'il voudrait ; la personne la lui passe, ou non."""
    check_worker(me)
    if me.task is not None:
        raise HTTPException(403, "une seule tâche t'est ouverte ici : tu y écris, sans en demander d'autre")
    gestures.begin(conn)
    if not is_line(title, TITLE_MAX):
        raise Refused(f"le titre tient en une ligne de {TITLE_MAX} caractères")
    if to is not None and key(to) not in {key(name) for name in carriers(conn, me)}:
        raise HTTPException(404, "aucune session de ce nom dans ce groupe")
    count = conn.execute("""SELECT count(*) FILTER (WHERE status = 'ouverte') AS waiting, count(*) FILTER (WHERE created_at > now() - interval '1 day') AS today
                            FROM threads WHERE author_key = %s""", (me.actor_key,)).fetchone()
    if count["waiting"] >= WAITING_MAX or count["today"] >= DAY_MAX:
        raise HTTPException(429, f"{WAITING_MAX} demandes en attente au plus, et {DAY_MAX} par jour")
    body = "\n\n".join(filter(None, [text, f"Pour « {to} », dans le groupe « {me.group} »." if to else f"Dans le groupe « {me.group} »."]))
    return gestures.open_thread(conn, speaker(me), gestures.Opening("demande", title, body, actor=PERSON, human_group=me.group))


def answer(conn, me: Member, number: int, text: str) -> dict:
    """Un mot dans une demande qu'il porte (à deux, il rend le tour à l'agent), ou qu'il a faite et que la personne porte encore."""
    check_worker(me)
    gestures.begin(conn)
    row = visible(conn, me, number)
    if me.task is not None and conn.execute("SELECT count(*) AS n FROM thread_messages WHERE author_key = %s AND at > now() - interval '1 day'", (me.actor_key,)).fetchone()["n"] >= DAY_MAX:
        raise HTTPException(429, f"{DAY_MAX} messages par jour au plus")
    if row["partner_key"] is not None and row["assignee_key"] == me.actor_key:
        return turns.give_back(conn, speaker(me), row, text)
    if me.task is None and not is_shared(me, row) and row["assignee_key"] != me.actor_key and not (row["author_key"] == me.actor_key and row["assignee_key"] == PERSON):
        raise HTTPException(403, "tu écris dans une tâche que tu portes ; pour le reste, demande")
    return gestures.write(conn, speaker(me), number, text, None)


def close(conn, me: Member, number: int, status: str, text: str, expected: int) -> dict:
    """Clore ce qu'il porte, ou retirer ce qu'il a demandé."""
    check_worker(me)
    gestures.begin(conn)
    row = visible(conn, me, number)
    if status not in gestures.CLOSED:
        raise HTTPException(422, "geste inconnu")
    if row["assignee_key"] != me.actor_key and not is_shared(me, row) and not (row["author_key"] == me.actor_key and status == "abandonnee"):
        raise HTTPException(403, "tu clos une tâche que tu portes, ou tu retires une que tu as demandée")
    # Dit sans les nommer : une étape peut être chez un autre groupe.
    if steps.of(conn, number):
        raise HTTPException(409, "des étapes de cette tâche sont encore ouvertes" if me.task is None else "un agent y travaille encore : elle ne se clôt pas maintenant")
    if row["version"] != expected:
        raise HTTPException(409, "cette tâche a changé depuis que tu l'as lue : relis-la")
    return gestures.close(conn, speaker(me), number, status, text, expected)


# ---------- Ce que les sessions en savent ----------

def last_word(conn) -> int:
    return conn.execute("SELECT coalesce(max(id), 0) AS id FROM thread_messages").fetchone()["id"]


def readers(conn, one: dict, before: int) -> list[str]:
    """Les humains qui lisent ce qu'une session vient d'écrire (après le message `before`) dans cette demande, son en-tête : ceux du groupe de son porteur, ou de
    celui où elle est confiée."""
    if one["kind"] != "demande" or one["last"] is None or one["last"]["id"] <= before or one["last"]["kind"] == "rangee":
        return []
    row = conn.execute("""SELECT t.author_key, t.assignee_key, t.human_group, a.group_name, a.kind, t.partner_key, w.name AS asker FROM threads t LEFT JOIN actors a ON a.name_key = t.assignee_key
                          LEFT JOIN actors w ON w.name_key = t.author_key AND w.kind = 'human' AND w.status = 'active'
                          WHERE t.id = %s AND t.channel <> 'invite'""", (one["id"],)).fetchone()
    # Ce qu'écrit un rôle privé ne se lit de personne d'autre (texts).
    if row is None or conn.execute("SELECT 1 FROM thread_messages m JOIN actors w ON w.name_key = m.author_key WHERE m.id = %s AND w.is_private", (one["last"]["id"],)).fetchone():
        return []
    alone = {human.name for human in guests_of(conn, one["id"])}
    if row["author_key"] == PERSON:
        # Ce qu'elle a demandé ne se lit que de qui le porte, et de ceux à qui elle l'a ouvert.
        return sorted(alone | {human.name for human in members(conn) if human.actor_key in (row["assignee_key"], row["partner_key"])})
    found = {group: names_in(conn, group) for group in {row["human_group"], row["group_name"]} - {None}}
    # Il lit le résultat de ce qu'il a demandé, où que la demande soit passée.
    asker = {row["asker"]} if row["asker"] and one["last"]["kind"] in gestures.CLOSED else set()
    return sorted(alone | asker | {name for group, there in found.items() if there and (row["kind"] == "human" or row["partner_key"] and group == row["human_group"] or not from_elsewhere(conn, group, [one["id"]])) for name in there})


# ---------- Lui confier une demande ----------

def group_for(conn, chart: actors.Chart, who: Speaker, human: dict) -> str:
    """Le groupe où `who` confie une demande à cet humain : celui de la session, un groupe sous elle, ou tout groupe pour la personne."""
    inside = [one for one in members(conn) if one.actor_key == human["name_key"]]
    there = [one.group for one in inside if one.is_worker]
    if inside and not there:
        raise HTTPException(403, f"« {human['name']} » observe ce groupe : aucune tâche ne s'y confie à qui observe")
    if not who.is_person:
        own = chart.roles.get(who.key)
        if own and own["is_private"]:
            raise HTTPException(403, f"ton rôle est privé : « {human['name']} » ne le connaît pas ; un rôle du groupe lui confie la tâche")
        there = [one for one in there if own and own["group_name"] == one] or [
            one for one in there if any(chart.is_under(row["name_key"], who.key) for row in chart.of_group(one))]
    if len(there) != 1:
        raise HTTPException(403 if not there else 409, f"« {human['name']} » n'est pas dans ton groupe" if not there else
                            f"« {human['name']} » est dans plusieurs de tes groupes ({', '.join(there)}) : une session de l'un d'eux la lui confie")
    return there[0]


def hand(conn, who: Speaker, group: str, human: str, subject: str, text: str, agent: str | None = None) -> dict:
    """La personne, sur la page d'un de ses groupes, confie une tâche à un humain de ce groupe ; avec `agent`, un rôle du même groupe, ils la portent à deux :
    l'agent commence, l'humain la lit dès l'ouverture et lui seul la clôt (turns.py). Aucune session n'a ce geste."""
    if not settings.has_humans():
        raise HTTPException(404, "confier une tâche à un humain n'est pas ouvert ici")
    if not who.is_person or who.channel != "page":
        raise HTTPException(403, "seule la personne, sur sa page, confie ainsi une tâche")
    if not is_line(subject, TITLE_MAX):
        raise Refused(f"le titre tient en une ligne de {TITLE_MAX} caractères au plus, sans caractère invisible")
    gestures.begin(conn)
    row = actors.named(conn, human)
    receiver = row and row["name_key"]
    if receiver != PERSON and not any(one.actor_key == receiver and one.group == group and one.is_worker for one in members(conn)):
        raise Refused(f"« {human} » n'est pas une personne de « {group} »")
    if agent is None:
        if receiver == PERSON:
            raise Refused("choisis aussi un agent : une tâche pour toi seul s'ajoute dans « Pour moi »")
        return gestures.open_thread(conn, who, gestures.Opening("demande", subject, text, actor=row["name"], human_group=group))
    role = actors.role_of(conn, agent)
    if role["group_name"] != group:
        raise Refused(f"« {role['name']} » n'est pas dans « {group} »")
    if role["is_private"] and receiver != PERSON:
        raise Refused(f"« {role['name']} » est privé : « {row['name']} » ne le connaît pas")
    return gestures.open_thread(conn, who, gestures.Opening("demande", subject, text, actor=role["name"], partner=receiver, human_group=None if receiver == PERSON else group))


def check_meeting(conn, row: dict, receiver: str) -> None:
    """Un rôle privé et un humain ne se rencontrent dans aucune tâche : l'un lirait ce que l'autre y a mis. `row` : la demande, qui va à `receiver`."""
    came = actors.get(conn, receiver)
    if came["kind"] == "human":
        known = names.Names(conn)
        passed = conn.execute("SELECT detail->>'from' AS a, detail->>'to' AS b FROM thread_messages WHERE thread_id = %s AND kind = 'passee'", (row["id"],)).fetchall()
        those = {row["author_key"], row["assignee_key"], row["partner_key"], *(known.key(name) for one in passed for name in (one["a"], one["b"]) if name)} - {None}
        if conn.execute("SELECT 1 FROM actors WHERE name_key = ANY(%s) AND is_private", ([*those],)).fetchone():
            raise HTTPException(403, f"cette tâche vient d'un rôle privé, ou est passée par lui : « {came['name']} » lirait ce qu'il y a mis ; ouvre-lui une tâche neuve, avec tes propres mots")
    elif came["is_private"]:
        those = [one for one in (row["author_key"], row["assignee_key"], row["partner_key"]) if one]
        there = [one["name"] for one in conn.execute("SELECT name FROM actors WHERE name_key = ANY(%s) AND kind = 'human' ORDER BY name", (those,)).fetchall()]
        if there := there or [one.name for one in guests_of(conn, row["id"])]:
            raise HTTPException(403, f"« {came['name']} » est privé, et « {there[0]} » suit cette tâche : passe-la à un rôle du groupe")


def check_hidden(conn, role_key: str) -> None:
    """Un rôle qui partage une tâche ouverte avec un humain, ou lui en porte une, ne devient pas privé : elle resterait sous ses yeux, sans qui la porte."""
    rows = conn.execute("""SELECT t.id FROM threads t WHERE t.status = 'ouverte' AND t.kind = 'demande' AND %(role)s IN (t.author_key, t.assignee_key, t.partner_key)
                           AND (EXISTS (SELECT 1 FROM actors h WHERE h.kind = 'human' AND h.name_key IN (t.author_key, t.assignee_key, t.partner_key))
                                OR EXISTS (SELECT 1 FROM task_guests g WHERE g.thread_id = t.id AND g.left_at IS NULL)) ORDER BY t.id""", {"role": role_key}).fetchall()
    if rows:
        raise HTTPException(409, f"des tâches ouvertes le lient à une autre personne ({', '.join(f'n° {row["id"]}' for row in rows[:5])}) : close-les ou passe-les d'abord")
