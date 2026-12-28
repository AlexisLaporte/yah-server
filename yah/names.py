"""Les noms d'un rôle. Un rôle a un identifiant fixe, `actors.name_key`, tiré de son premier nom : ses fils, sa fiche, son
historique et ceux qui sont sous lui y tiennent. Son nom, `actors.name`, change ; un ancien nom mène toujours à lui.

`actor_names` ne connaît que les rôles renommés : tous leurs noms, le premier et l'actuel compris. Ailleurs, l'identifiant est
la clé du nom.
"""
import re

from .rules import key


def key_of(conn, name: str) -> str:
    """L'identifiant du rôle que ce nom désigne, ou a désigné ; la clé du nom si yah ne le connaît pas."""
    row = conn.execute("SELECT actor_key FROM actor_names WHERE name_key = %s", (key(name),)).fetchone()
    return row["actor_key"] if row else key(name)


class Names:
    """Tous les noms des rôles renommés, lus une fois, pour en traduire beaucoup."""

    def __init__(self, conn):
        self.known = {row["name_key"]: row for row in conn.execute(
            "SELECT n.name_key, n.actor_key, a.name FROM actor_names n JOIN actors a ON a.name_key = n.actor_key").fetchall()}

    def key(self, name: str) -> str:
        row = self.known.get(key(name))
        return row["actor_key"] if row else key(name)

    def current(self, name: str) -> str:
        row = self.known.get(key(name))
        return row["name"] if row else name


def former(row: dict) -> list[str]:
    """Les anciens noms d'un rôle lu par actors.CURRENT, du plus ancien au plus récent."""
    return [one for one in row["names"] or [] if key(one) != key(row["name"])]


def add(conn, actor_key: str, name: str) -> None:
    conn.execute("INSERT INTO actor_names (name_key, actor_key, name) VALUES (%s, %s, %s) ON CONFLICT (name_key) DO NOTHING",
                 (key(name), actor_key, name))


def retitled(body: str, old: str, new: str) -> str:
    """La fiche dont le titre, sa première ligne, est l'ancien nom seul : il devient le nouveau. Le reste ne change pas."""
    title, newline, rest = body.partition("\n")
    return f"# {new}{newline}{rest}" if title.startswith("# ") and key(title[2:].strip()) == key(old) else body


def citing(conn, row: dict) -> list[dict]:
    """Les textes en vigueur qui citent encore un ancien nom de ce rôle : la fiche d'un rôle actif, le brief ou l'en cours d'un
    projet actif. yah ne les réécrit pas (hors le titre de la fiche : retitled). [{group, kind, name, cited}]"""
    old = former(row)
    if not old:
        return []
    # Un nom actuel qui contient l'ancien (« atelier » devenu « atelier cto ») n'en est pas une citation.
    one_of = "|".join(re.escape(key(one)) for one in sorted([row["name"], *old], key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w-])(?:{one_of})(?![\w-])")
    rows = conn.execute(
        """SELECT last.group_name, last.kind, coalesce(a.name, last.name) AS name, last.body
           FROM (SELECT DISTINCT ON (group_name, kind, name_key) * FROM documents
                 ORDER BY group_name, kind, name_key, version DESC) last
                LEFT JOIN actors a ON last.kind = 'role' AND a.name_key = last.name_key
                LEFT JOIN projects p ON last.kind <> 'role' AND p.name = last.group_name
           WHERE NOT last.deleted AND coalesce(a.status, p.status) = 'active'
           ORDER BY last.group_name, last.kind, last.name_key""").fetchall()
    found = []
    for one in rows:
        cited = {hit for hit in pattern.findall(key(one["body"])) if hit != key(row["name"])}
        if cited:
            found.append({"group": one["group_name"], "kind": one["kind"], "name": one["name"],
                          "cited": [name for name in old if key(name) in cited]})
    return found
