"""Les groupes (projets) : leur statut et leur dossier de travail (docs/modele.md). Leurs deux textes,
le brief et l'en cours, sont des documents (texts.py). `projects` porte l'état en vigueur,
`project_history` chaque version avec son auteur."""
from fastapi import HTTPException

from . import actors, reservations
from .auth import Author
from .documents import check_version
from .locks import CHART, lock
from .routes.versions import check_group
from .rules import TRANSVERSE, check_folder, ms

# Les couleurs du nom d'un groupe : aucune ne dit un état (docs/lexique.md).
COLORS = ("rouge", "orange", "olive", "vert", "turquoise", "bleu", "violet", "rose", "sable")
COLUMNS = """p.*, (SELECT max(version) FROM documents WHERE group_name = p.name AND kind = 'brief') AS brief,
             (SELECT max(version) FROM documents WHERE group_name = p.name AND kind = 'chantier' AND NOT deleted) AS current"""


def get(conn, name: str) -> dict | None:
    return conn.execute(f"SELECT {COLUMNS} FROM projects p WHERE p.name = %s", (name,)).fetchone()


def project_of(conn, name: str) -> dict:
    check_group(name)
    row = get(conn, name)
    if row is None:
        raise HTTPException(404, f"groupe inconnu : « {name} »")
    return row


def public(row: dict) -> dict:
    return {"name": row["name"], "status": row["status"], "folder": row["folder"], "color": row["color"], "version": row["version"],
            "brief": row["brief"], "current": row["current"], "seq": row["seq"],
            "author": actors.author_public(row), "at": ms(row["at"])}


def changed(conn, since: int) -> list[dict]:
    rows = conn.execute(f"SELECT {COLUMNS} FROM projects p WHERE p.seq > %s ORDER BY p.name", (since,)).fetchall()
    return [public(row) for row in rows]


def history(conn, name: str) -> list[dict]:
    project_of(conn, name)
    rows = conn.execute("SELECT * FROM project_history WHERE name = %s ORDER BY version DESC", (name,)).fetchall()
    return [{"version": row["version"], "status": row["status"], "folder": row["folder"],
             "author": actors.author_public(row), "at": ms(row["at"])} for row in rows]


def check_is_manager(chart: actors.Chart, group: str, author: Author) -> None:
    """Un manager du groupe ; la personne (pages de yah, Access) l'est de tous."""
    if author.machine == reservations.BROWSER:
        return
    managers = chart.managers_of(group)
    role = None if author.role is None else chart.named(author.role)
    if role is None or role["name_key"] not in managers:
        who = f"le rôle « {author.role} »" if author.role else "une session sans rôle"
        names = ", ".join(sorted(managers.values())) or "aucun"
        raise HTTPException(403, f"{who} n'est pas manager du groupe « {group} » (managers : {names})")


def write(conn, name: str, status: str, folder: str | None, author: Author, expected: int) -> dict:
    """Crée, archive ou rouvre un groupe, ou change son dossier de travail : le mod écrit dans ce
    dossier, seul un manager du groupe le change une fois le groupe créé."""
    check_group(name)
    if name == TRANSVERSE:
        raise HTTPException(409, f"« {TRANSVERSE} » range les rôles transverses : ce n'est pas un groupe")
    if folder is not None:
        check_folder(folder)
    lock(conn, CHART)
    reservations.check_group(conn, name, author.machine)
    before = get(conn, name)
    check_version(expected, before["version"] if before else 0)
    chart = actors.chart(conn)
    if before is None and status == "archived":
        raise HTTPException(422, "un groupe se crée actif")
    if before is not None and folder != before["folder"]:
        check_is_manager(chart, name, author)
    if status == "archived" and (roles := chart.of_group(name)):
        raise HTTPException(409, f"le groupe « {name} » a des rôles actifs ({', '.join(row['name'] for row in roles)}) : "
                                 "les archiver ou les déplacer d'abord")
    save(conn, name, status, folder, author)
    return get(conn, name)


def save(conn, name: str, status: str, folder: str | None, author: Author) -> None:
    conn.execute(
        """INSERT INTO projects (name, status, folder, version, author_machine, author_role, author_session, author_surface)
           VALUES (%s, %s, %s, 1, %s, %s, %s, %s)
           ON CONFLICT (name) DO UPDATE SET status = excluded.status, folder = excluded.folder,
               version = projects.version + 1, seq = nextval('yah_seq'), at = now(),
               author_machine = excluded.author_machine, author_role = excluded.author_role,
               author_session = excluded.author_session, author_surface = excluded.author_surface""",
        (name, status, folder, author.machine, author.role, author.session, author.surface))
    conn.execute(
        """INSERT INTO project_history (name, version, status, folder,
                                        author_machine, author_role, author_session, author_surface)
           SELECT name, version, status, folder, author_machine, author_role, author_session, author_surface
           FROM projects WHERE name = %s""", (name,))


def paint(conn, name: str, color: str | None, author: Author) -> dict:
    """La couleur de son nom, la même partout où il se montre. Un goût, pas un état : ni version, ni historique, le dernier choix gagne."""
    check_group(name)
    if name == TRANSVERSE:
        raise HTTPException(409, f"« {TRANSVERSE} » range les rôles transverses : ce n'est pas un groupe")
    if color is not None and color not in COLORS:
        raise HTTPException(422, f"couleur inconnue : « {color} » ({', '.join(COLORS)}, ou null)")
    lock(conn, CHART)
    reservations.check_group(conn, name, author.machine)
    project_of(conn, name)
    conn.execute("UPDATE projects SET color = %s, seq = nextval('yah_seq') WHERE name = %s", (color, name))
    return get(conn, name)


def touch(conn, name: str) -> None:
    """Un texte du groupe a une nouvelle version, que GET /projects montre."""
    conn.execute("UPDATE projects SET seq = nextval('yah_seq') WHERE name = %s", (name,))
