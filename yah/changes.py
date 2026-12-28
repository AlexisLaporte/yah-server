"""Les derniers changements d'un projet et de ses rôles, en mots, d'après leur historique."""

RECENT = 8


def of_project(conn, group: str | None) -> list[dict]:
    """[{text, who, at}], du plus récent au plus ancien ; un simple rangement n'y est pas."""
    rows = conn.execute(
        """SELECT * FROM (
               SELECT h.*, coalesce(h.label, a.name) AS called, m.name AS manager_name, lag(h.label) OVER w AS old_name, lag(h.version) OVER w AS old_version,
                      lag(h.group_name) OVER w AS old_group, lag(h.manager_key) OVER w AS old_manager,
                      lag(h.status) OVER w AS old_status
               FROM actor_history h JOIN actors a ON a.name_key = h.name_key
                    LEFT JOIN actors m ON m.name_key = h.manager_key
               WINDOW w AS (PARTITION BY h.name_key ORDER BY h.version)) changed
           WHERE (group_name IS NOT DISTINCT FROM %(group)s OR (old_version IS NOT NULL AND old_group IS NOT DISTINCT FROM %(group)s))
             AND author_surface IS DISTINCT FROM 'conversion'
           ORDER BY at DESC, version DESC, called LIMIT 50""", {"group": group}).fetchall()
    found = [{"text": text, "who": who(row), "at": row["at"]} for row in rows if (text := said(row, group))]
    past = conn.execute(
        """SELECT * FROM (SELECT h.*, lag(status) OVER (ORDER BY version) AS old_status, lag(folder) OVER (ORDER BY version) AS old_folder
                          FROM project_history h WHERE name = %s) changed
           WHERE author_surface IS DISTINCT FROM 'conversion' ORDER BY version DESC LIMIT 20""", (group,)).fetchall()
    found += [{"text": text, "who": who(row), "at": row["at"]} for row in past if (text := said_of_project(row))]
    return sorted(found, key=lambda one: one["at"], reverse=True)[:RECENT]


def who(row: dict) -> str:
    return row["author_role"] or f"{row['author_surface'] or row['author_machine']}"


def said(row: dict, group: str | None) -> str:
    name = row["called"]
    if row["old_version"] is None:
        return f"{name} créé"
    if row["old_name"] is not None and row["old_name"] != name:
        return f"{row['old_name']} renommé {name}"
    if row["status"] != row["old_status"]:
        return f"{name} archivé" if row["status"] == "archived" else f"{name} rouvert"
    if row["group_name"] != row["old_group"]:
        return f"{name} arrive de {row['old_group'] or 'hors projet'}" if row["group_name"] == group \
            else f"{name} part vers {row['group_name'] or 'les rôles transverses'}"
    if row["manager_key"] != row["old_manager"]:
        return f"{name} passe sous {row['manager_name']}" if row["manager_key"] else f"{name} n'a plus de manager"
    return ""


def said_of_project(row: dict) -> str:
    if row["old_status"] is None:
        return "Projet créé"
    if row["status"] != row["old_status"]:
        return "Projet archivé" if row["status"] == "archived" else "Projet rouvert"
    if row["folder"] != row["old_folder"]:
        return f"Dossier de travail : {row['folder'] or 'aucun'}"
    return ""
