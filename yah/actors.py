"""Les acteurs : les rôles, leur groupe, leur manager, leur rang et leur statut (docs/modele.md).

L'organigramme se déduit du champ manager, le chef de l'équipe du rôle (teams.py) ; créer, déplacer, ranger, archiver ou rouvrir un rôle est
une seule écriture, sur sa version ; le renommer aussi (names.py : son identifiant, `name_key`, ne change pas). `actors` porte l'état en vigueur, `actor_history` chaque version
avec son auteur. Archiver ne supprime rien : le rôle et sa fiche se relisent et se rouvrent.
"""
from collections.abc import Iterable
from dataclasses import dataclass

from fastapi import HTTPException

from . import members, names, reservations, teams
from .auth import Author
from .documents import DOCUMENTS, Text, append, check_version
from .locks import CHART, lock
from .ranking import slot
from .routes.sessions import snapshots
from .rules import PERSON, TRANSVERSE, is_short, key, ms

COLUMNS = """a.*, m.name AS manager_name, t.name AS team_name, o.name AS leads, h.name AS helps_name, h.lead_key AS helps_key, h.is_craft AS helps_craft, l.name AS helps_lead, l.group_name AS helps_group,
             (SELECT array_agg(n.name ORDER BY n.rank) FROM actor_names n WHERE n.actor_key = a.name_key) AS names"""
CURRENT = f"SELECT {COLUMNS} FROM actors a LEFT JOIN actors m ON m.name_key = a.manager_key \
LEFT JOIN teams t ON t.lead_key = a.manager_key LEFT JOIN teams o ON o.lead_key = a.name_key LEFT JOIN teams h ON h.id = a.helps LEFT JOIN actors l ON l.name_key = h.lead_key"
# Dans un souhait : l'équipe d'intervention ne change pas.
KEEP = "="
LONG_NAME_MAX = 80


class Chart:
    """L'organigramme en vigueur : les rôles actifs, par clé, dans l'ordre des rangs."""

    def __init__(self, rows: Iterable[dict]):
        self.roles = {row["name_key"]: row for row in rows}
        self.under: dict[str, list[dict]] = {}
        self.keys = {key(name): row["name_key"] for row in self.roles.values() for name in (*names.former(row), row["name"])}
        # Clé du chef → ceux qui interviennent dans son équipe sans en être.
        self.helping: dict[str, list[dict]] = {}
        for row in self.roles.values():
            if row["manager_key"] is not None:
                self.under.setdefault(row["manager_key"], []).append(row)
            if row["helps_key"] is not None:
                self.helping.setdefault(row["helps_key"], []).append(row)

    def named(self, name: str) -> dict | None:
        """Le rôle actif que ce nom désigne, ou a désigné."""
        return self.roles.get(self.keys.get(key(name), ""))

    def of_group(self, group: str | None) -> list[dict]:
        return [row for row in self.roles.values() if row["group_name"] == group]

    def in_order(self, group: str | None) -> list[tuple[dict, int]]:
        """Les rôles d'un groupe, chacun sous son manager, avec sa profondeur dans le groupe."""
        members = {row["name_key"] for row in self.of_group(group)}
        found: list[tuple[dict, int]] = []

        def visit(row: dict, depth: int) -> None:
            found.append((row, depth))
            for one in self.under.get(row["name_key"], []):
                if one["name_key"] in members:
                    visit(one, depth + 1)
        for row in self.of_group(group):
            if row["manager_key"] not in members:
                visit(row, 0)
        return found

    def manages(self, role_key: str) -> bool:
        """Un manager : un rôle actif qui a des rôles actifs sous lui, ou qui n'a pas de manager."""
        row = self.roles.get(role_key)
        return row is not None and (role_key in self.under or row["manager_key"] is None)

    def managers_of(self, group: str) -> dict[str, str]:
        """Clé → nom des managers d'un groupe : ses rôles qui le sont, et les rôles d'un autre groupe
        qui ont un des siens sous eux."""
        members = self.of_group(group)
        found = {row["name_key"]: row["name"] for row in members if self.manages(row["name_key"])}
        bosses = {row["manager_key"] for row in members if row["manager_key"] is not None}
        return found | {one: self.roles[one]["name"] for one in bosses}

    def lead_of(self, group: str) -> str | None:
        """Le manager à qui va une demande adressée au groupe : le premier, par rang, de ses rôles de
        tête qui est manager, sinon le manager de sa première tête, hors du groupe. None s'il est vide."""
        members = self.of_group(group)
        inside = {row["name_key"] for row in members}
        heads = [row for row in members if row["manager_key"] not in inside]
        lead = next((row["name_key"] for row in heads if self.manages(row["name_key"])), None)
        return lead or (heads[0]["manager_key"] if heads else None)

    def is_above(self, manager_key: str, role_key: str) -> bool:
        """`manager_key` peut-il lire et ranger ce que porte ce rôle : est-il au-dessus de lui, ou de l'équipe de mission où il intervient ?
        Le chef d'une équipe de métier, non : elle réunit des rôles de missions qui ne se lisent pas entre elles."""
        if self.is_under(role_key, manager_key):
            return True
        row = self.roles.get(role_key)
        where = row and not row["helps_craft"] and row["helps_key"]
        if not where:
            return False
        return where == manager_key or self.is_under(where, manager_key)

    def is_under(self, role_key: str, manager_key: str) -> bool:
        """Dans l'organigramme seul, tous groupes confondus."""
        row = self.roles.get(role_key)
        while row is not None and row["manager_key"] is not None:
            if row["manager_key"] == manager_key:
                return True
            row = self.roles.get(row["manager_key"])
        return False

    def with_those_under(self, role_key: str) -> frozenset[str]:
        """Ce rôle, tous ceux qui sont sous lui, et ceux qui interviennent dans leurs équipes de mission."""
        return frozenset({role_key, *(one["name_key"] for one in self.helping.get(role_key, []) if not one["helps_craft"])}).union(
            *(self.with_those_under(one["name_key"]) for one in self.under.get(role_key, [])))

    def depth(self, role_key: str) -> int:
        """Le nombre de managers au-dessus de ce rôle, tous groupes confondus."""
        found, row = 0, self.roles.get(role_key)
        while row is not None and row["manager_key"] is not None:
            found, row = found + 1, self.roles.get(row["manager_key"])
        return found


def chart(conn) -> Chart:
    return Chart(conn.execute(
        f"{CURRENT} WHERE a.kind = 'role' AND a.status = 'active' ORDER BY a.rank, a.name_key").fetchall())


def named(conn, name: str) -> dict | None:
    """L'acteur que ce nom désigne, ou a désigné."""
    return get(conn, names.key_of(conn, name))


def get(conn, name_key: str) -> dict | None:
    return conn.execute(f"{CURRENT} WHERE a.name_key = %s", (name_key,)).fetchone()


def role_of(conn, name: str) -> dict:
    """Le rôle de ce nom, actif ou archivé ; 404 s'il n'existe pas."""
    check_name(name)
    row = named(conn, name)
    if row is None or row["kind"] != "role":
        raise HTTPException(404, f"rôle inconnu : « {name} »")
    return row


def check_name(name: str) -> None:
    if not is_short(name):
        raise HTTPException(404, "nom de rôle invalide : 80 caractères au plus, lettres, chiffres, espace et « _.@- »")


def home_of(row: dict) -> str:
    """Le groupe où sont rangés les textes d'un rôle (« _ » pour un rôle transverse)."""
    return row["group_name"] or TRANSVERSE


def card_text(row: dict) -> Text:
    return Text(home_of(row), "role", row["name"], row["name_key"])


def card_of(conn, row: dict) -> dict | None:
    """La fiche d'un rôle ; archivé, la dernière qu'il avait."""
    if row["status"] == "active":
        return card_text(row).live(conn)
    return conn.execute(f"""SELECT * FROM {DOCUMENTS} WHERE kind = 'role' AND name_key = %s AND NOT deleted
                           ORDER BY version DESC LIMIT 1""", (row["name_key"],)).fetchone()


def author_public(row: dict) -> dict:
    return {"machine": row["author_machine"], "role": row["author_role"], "session": row["author_session"],
            "surface": row["author_surface"]}


def public(row: dict, manages: bool, card: int | None) -> dict:
    return {"kind": row["kind"], "name": row["name"], "longName": row["long_name"], "formerNames": names.former(row), "group": row["group_name"], "manager": row["manager_name"],
            "team": row["team_name"], "leads": row["leads"],
            "helps": row["helps_name"] and {"team": row["helps_name"], "lead": row["helps_lead"], "group": row["helps_group"], "craft": row["helps_craft"]},
            "rank": row["rank"], "status": row["status"], "manages": manages, "version": row["version"],
            "card": card, "seq": row["seq"], "author": author_public(row), "at": ms(row["at"])}


def shown(conn, row: dict) -> dict:
    card = card_of(conn, row)
    return public(row, chart(conn).manages(row["name_key"]), card and card["version"])


def changed(conn, since: int, status: str | None) -> list[dict]:
    """Les acteurs changés depuis `since`, par groupe puis par rang."""
    rows = conn.execute(
        f"""{CURRENT} WHERE a.seq > %s AND a.kind <> 'human' AND (%s::text IS NULL OR a.status = %s)
            ORDER BY a.group_name NULLS LAST, a.rank, a.name_key""", (since, status, status)).fetchall()
    cards = {row["name_key"]: row["version"] for row in conn.execute(
        """SELECT name_key, max(version) AS version FROM documents
           WHERE kind = 'role' AND NOT deleted GROUP BY name_key""").fetchall()}
    active = chart(conn)
    return [public(row, active.manages(row["name_key"]), cards.get(row["name_key"])) for row in rows]


def history(conn, name: str) -> list[dict]:
    row = role_of(conn, name)
    rows = conn.execute(
        """SELECT h.*, m.name AS manager_name FROM actor_history h LEFT JOIN actors m ON m.name_key = h.manager_key
           WHERE h.name_key = %s ORDER BY h.version DESC""", (row["name_key"],)).fetchall()
    return [{"version": one["version"], "name": one["label"], "group": one["group_name"], "manager": one["manager_name"], "rank": one["rank"],
             "status": one["status"], "author": author_public(one), "at": ms(one["at"])} for one in rows]


# La première version du mod qui suit un rôle renommé.
FOLLOWS_NAMES = (0, 91, 0)


@dataclass(frozen=True)
class Wish:
    """Ce que l'appelant demande pour un rôle. `after` : le rôle qui le précède dans son groupe, None
    pour la première place ; il ne compte que si `is_placed`. `name` : son nouveau nom, None s'il le garde. `helps` : l'équipe où il
    intervient, None pour aucune."""
    group: str | None
    manager: str | None
    status: str
    after: str | None = None
    is_placed: bool = False
    name: str | None = None
    helps: str | None = KEEP
    # La personne l'a voulu elle-même : il en faut autant pour entrer dans un groupe où quelqu'un d'autre lit (humans.py).
    is_agreed: bool = False


def write(conn, name: str, wish: Wish, author: Author, expected: int) -> dict:
    """Crée ou change un rôle, avec ce qui en découle : sa fiche le suit, et son manager a une équipe."""
    row = put(conn, name, wish, author, expected)
    teams.fill(conn)
    return get(conn, row["name_key"])


def put(conn, name: str, wish: Wish, author: Author, expected: int) -> dict:
    for one in (name, wish.name or name):
        check_name(one)
        if key(one) == PERSON:
            raise HTTPException(409, f"« {PERSON} » est l'adresse de la personne dans le courrier : pas un nom de rôle")
    lock(conn, CHART)
    role_key = names.key_of(conn, name)
    lock(conn, f"role/{role_key}")
    before = get(conn, role_key)
    if before is not None and before["kind"] != "role":
        raise HTTPException(409, f"« {before['name']} » est quelqu'un, pas un rôle")
    for group in {wish.group, before and before["group_name"]} - {None}:
        reservations.check_group(conn, group, author.machine)
    if expected == 0 and before is not None and key(before["name"]) != key(name):
        raise HTTPException(409, f"« {name} » est un ancien nom du rôle « {before['name']} », qui le garde : choisis un autre nom")
    check_version(expected, before["version"] if before else 0)
    if before is not None and before["group_name"] != wish.group and not wish.is_agreed and not before["is_private"] and (there := members.names_in(conn, wish.group)):
        raise HTTPException(409, f"dans « {wish.group} », {', '.join(there)} lira ce que ce rôle écrit : l'y faire entrer demande l'accord de la personne, par l'outil role (move) ou sa page")
    active = chart(conn)
    if wish.status == "archived":
        check_archive(conn, active, before, wish)
        manager_key, rank, helps = before["manager_key"], before["rank"], None
    else:
        check_home(conn, wish.group)
        manager_key = check_manager(active, role_key, name, wish.manager)
        rank = place(conn, active, role_key, before, wish)
        helps = check_helps(conn, active, role_key, before, wish, manager_key, author.machine)
    called = before["name"] if before else name
    is_renamed = wish.name is not None and wish.name != called
    if is_renamed:
        check_rename(conn, before, wish)
    save(conn, role_key, wish.name if is_renamed else called, wish.group, manager_key, helps, rank, wish.status, author)
    follow(conn, before, get(conn, role_key), author)
    if is_renamed:
        rename(conn, before, get(conn, role_key), author)
    after = chart(conn)
    turned = [one for one in active.roles.keys() | after.roles.keys() if active.manages(one) != after.manages(one)]
    touch(conn, turned)
    return get(conn, role_key)


def entitle(conn, role_key: str, long_name: str | None) -> dict:
    """Son nom long, pour l'affichage, ou aucun : le dernier choix gagne, sans version de plus."""
    wanted = " ".join((long_name or "").split()) or None
    if wanted is not None and (len(wanted) > LONG_NAME_MAX or not wanted.isprintable()):
        raise HTTPException(422, f"nom long : {LONG_NAME_MAX} caractères au plus, sur une ligne")
    lock(conn, CHART)
    conn.execute("UPDATE actors SET long_name = %s, seq = nextval('yah_seq') WHERE name_key = %s AND long_name IS DISTINCT FROM %s", (wanted, role_key, wanted))
    return get(conn, role_key)


def hide(conn, role_key: str, is_private: bool) -> dict:
    """Privé, ou de nouveau lu par les autres personnes de son groupe : elles ne lisent alors que la suite."""
    lock(conn, CHART)
    conn.execute("""UPDATE actors SET is_private = %(wanted)s, shown_at = CASE WHEN %(wanted)s THEN shown_at ELSE now() END, seq = nextval('yah_seq')
                    WHERE name_key = %(role)s AND is_private <> %(wanted)s""", {"wanted": is_private, "role": role_key})
    return get(conn, role_key)


def check_rename(conn, before: dict | None, wish: Wish) -> None:
    if before is None or before["status"] != "active" or wish.status != "active":
        raise HTTPException(422, "name : seulement pour renommer un rôle actif, qui le reste")
    held = named(conn, wish.name)
    if held is not None and held["name_key"] != before["name_key"]:
        how = "s'appelle" if key(held["name"]) == key(wish.name) else "s'est appelé"
        raise HTTPException(409, f"« {wish.name} » est pris : le rôle « {held['name']} » {how} ainsi, et garde ce nom")
    check_mods(conn)


def check_mods(conn) -> None:
    """Une session dont le mod ne lit pas `formerNames` tiendrait encore l'ancien nom : pas de renommage tant qu'il en est une ouverte.
    Une session sans rôle n'en tient aucun, et n'empêche rien."""
    late = [f"« {one['role']} » ({snap['machine']})" for snap in snapshots(conn) for one in snap["sessions"]
            if one["open"] and one.get("role") and version_of(one.get("mod")) < FOLLOWS_NAMES]
    if late:
        most = ", ".join(late[:5]) + (f" et {len(late) - 5} autres" if len(late) > 5 else "")
        raise HTTPException(409, f"des sessions ouvertes ont une extension trop ancienne pour suivre un nouveau nom : {most} ; "
                                 "elles la rechargent seules, réessaie ensuite")


def version_of(mod: str | None) -> tuple[int, ...]:
    return tuple(int(part) for part in mod.split(".")) if mod else ()


def rename(conn, before: dict, after: dict, author: Author) -> None:
    """Tout tient déjà à son identifiant. Reste à garder ses noms, et à donner un nouveau repère à ce que les machines ont
    copié sous l'ancien : sa fiche, ses fils, les rôles sous lui, les listes de sessions."""
    role_key = after["name_key"]
    for name in (before["name"], after["name"]):
        names.add(conn, role_key, name)
    card = card_of(conn, after)
    if card is not None:
        body = names.retitled(card["body"], before["name"], after["name"])
        if home_of(before) == home_of(after) or body != card["body"]:
            append(conn, card_text(after), body, author)
    conn.execute("UPDATE actors SET seq = nextval('yah_seq') WHERE manager_key = %s", (role_key,))
    conn.execute("UPDATE session_snapshots SET seq = nextval('yah_seq')")
    lock(conn, "threads")
    conn.execute("""UPDATE threads t SET seq = nextval('yah_seq')
                    WHERE t.assignee_key = %(role)s OR t.author_key = %(role)s OR t.dest_key = %(role)s
                       OR EXISTS (SELECT 1 FROM thread_reads r WHERE r.thread_id = t.id AND r.actor_key = %(role)s)""",
                 {"role": role_key})


def check_archive(conn, active: Chart, before: dict | None, wish: Wish) -> None:
    if before is None:
        raise HTTPException(422, "un rôle se crée actif")
    if wish.is_placed or wish.group != before["group_name"] \
            or (wish.manager and names.key_of(conn, wish.manager)) != before["manager_key"]:
        raise HTTPException(422, "archiver ne déplace pas : redonner le groupe et le manager du rôle, sans « after »")
    if under := active.under.get(before["name_key"]):
        those = ", ".join(row["name"] for row in under)
        raise HTTPException(409, f"« {before['name']} » a des rôles actifs sous lui ({those}) : leur donner d'abord "
                                 "un autre manager")
    if helping := active.helping.get(before["name_key"]):
        those = ", ".join(row["name"] for row in helping)
        raise HTTPException(409, f"des rôles interviennent dans l'équipe de « {before['name']} » ({those}) : les en retirer d'abord")
    if opened := open_sessions(conn).get(before["name_key"]):
        where = ", ".join(sorted({one["machine"] for one in opened}))
        raise HTTPException(409, f"« {before['name']} » a une session active sur {where} : la fermer d'abord")


def open_sessions(conn) -> dict[str, list[dict]]:
    """Clé de rôle → ses sessions ouvertes, avec leur machine ; sans celles qui se disent d'un rôle réservé
    à une autre machine."""
    reserved, known = reservations.reserved_roles(conn), names.Names(conn)
    found: dict[str, list[dict]] = {}
    for snap in snapshots(conn):
        for one in snap["sessions"]:
            if one["open"] and one.get("role") and not reservations.impostor(one, snap["machine"], reserved):
                found.setdefault(known.key(one["role"]), []).append({**one, "machine": snap["machine"]})
    return found


def check_home(conn, group: str | None) -> None:
    if group is not None and not conn.execute(
            "SELECT 1 FROM projects WHERE name = %s AND status = 'active'", (group,)).fetchone():
        raise HTTPException(422, f"groupe inconnu ou archivé : « {group} » (null pour un rôle transverse)")


def check_manager(active: Chart, role_key: str, name: str, manager: str | None) -> str | None:
    if manager is None:
        return None
    manager_key = active.keys.get(key(manager), key(manager))
    if manager_key not in active.roles and manager_key != role_key:
        raise HTTPException(422, f"manager inconnu ou archivé : « {manager} »")
    if manager_key == role_key or active.is_under(manager_key, role_key):
        raise HTTPException(422, f"cycle de managers : « {manager} » est « {name} » ou l'un des rôles sous lui")
    return manager_key


def check_helps(conn, active: Chart, role_key: str, before: dict | None, wish: Wish, manager_key: str | None, machine: str) -> int | None:
    """L'équipe où il intervient : une autre que la sienne et que celle qu'il dirige."""
    if wish.helps == KEEP:
        # Entré dans l'équipe où il intervenait, il n'y intervient plus : il en est.
        return before and before["helps"] if before is None or before["helps_key"] != manager_key else None
    if wish.helps is None:
        return None
    team = teams.named(conn, wish.helps)
    if team["group_name"] and (before is None or before["helps"] != team["id"]):
        reservations.check_group(conn, team["group_name"], machine)
    if team["lead_key"] == manager_key:
        raise HTTPException(422, f"« {team['name']} » est déjà son équipe")
    if team["lead_key"] == role_key or active.is_under(team["lead_key"], role_key):
        raise HTTPException(422, f"« {team['name']} » est sous lui : il n'a pas à y intervenir")
    return team["id"]


def place(conn, active: Chart, role_key: str, before: dict | None, wish: Wish) -> int:
    """Le rang du rôle dans son groupe : sa place si rien n'est demandé, la fin s'il y arrive, sinon
    après `after`. Renumérote les autres rôles du groupe quand il n'y a plus d'écart."""
    others = [row for row in active.of_group(wish.group) if row["name_key"] != role_key]
    if not wish.is_placed:
        if role_key in active.roles and before["group_name"] == wish.group:
            return before["rank"]
        at = len(others)
    elif wish.after is None:
        at = 0
    else:
        before_it = active.named(wish.after)
        at = next((i for i, row in enumerate(others, 1) if row is before_it), None)
        if at is None:
            raise HTTPException(422, f"after : « {wish.after} » n'est pas un autre rôle actif du même groupe")
    rank, moved = slot([row["rank"] for row in others], at)
    for row, new in zip(others, moved or []):
        conn.execute("UPDATE actors SET rank = %s, seq = nextval('yah_seq') WHERE name_key = %s", (new, row["name_key"]))
    return rank


def save(conn, role_key: str, name: str, group: str | None, manager_key: str | None, helps: int | None, rank: int, status: str,
         author: Author) -> None:
    """L'état en vigueur et sa ligne d'historique."""
    conn.execute(
        """INSERT INTO actors (name_key, name, group_name, manager_key, helps, rank, status, version,
                               author_machine, author_role, author_session, author_surface)
           VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s, %s, %s, %s)
           ON CONFLICT (name_key) DO UPDATE SET name = excluded.name, group_name = excluded.group_name, manager_key = excluded.manager_key,
               helps = excluded.helps,
               rank = excluded.rank, status = excluded.status, version = actors.version + 1,
               seq = nextval('yah_seq'), at = now(), author_machine = excluded.author_machine,
               author_role = excluded.author_role, author_session = excluded.author_session,
               author_surface = excluded.author_surface""",
        (role_key, name, group, manager_key, helps, rank, status, author.machine, author.role, author.session, author.surface))
    conn.execute(
        """INSERT INTO actor_history (name_key, label, version, group_name, manager_key, helps, rank, status,
                                      author_machine, author_role, author_session, author_surface)
           SELECT name_key, name, version, group_name, manager_key, helps, rank, status,
                  author_machine, author_role, author_session, author_surface FROM actors WHERE name_key = %s""",
        (role_key,))


def follow(conn, before: dict | None, after: dict, author: Author) -> None:
    """La fiche suit le rôle : d'un groupe à l'autre, hors de vue s'il est archivé (une version supprimée),
    rétablie s'il est rouvert."""
    old = home_of(before) if before and before["status"] == "active" else None
    new = home_of(after) if after["status"] == "active" else None
    if before is None or old == new:
        return
    card = card_of(conn, before)
    if card is not None:
        if old is not None:
            append(conn, Text(old, "role", after["name"], after["name_key"]), None, author)
        if new is not None:
            append(conn, card_text(after), card["body"], author)


def touch(conn, role_keys: list[str]) -> None:
    """Ce que GET /actors montre de ces rôles a changé (manages, fiche), sans écriture sur eux : un
    nouveau repère, la même version."""
    conn.execute("UPDATE actors SET seq = nextval('yah_seq') WHERE name_key = ANY(%s)", (role_keys,))
