"""Les droits du rôle applicatif.

Le service tourne sous un rôle qui ne fait que du DML, jamais sous le propriétaire des
tables, qui ne sert qu'aux migrations. `GRANTS` dit tout ce que le service a le droit de
faire. `apply` le ré-accorde à chaque passage de `yah migrate`, sous le propriétaire : tout
est d'abord retiré au rôle (tables, séquences, droits par défaut), y compris ce qu'un geste
de l'hébergeur lui aurait donné ou retiré, puis la table est accordée. Une table du schéma
absente de `GRANTS` fait lever : chaque nouvelle table y déclare ses droits. `check` compare
les droits réels à la table, pour la sonde /health et les tests. Aucun droit par défaut.
"""
from psycopg.rows import dict_row

ALL = None
AUTHOR = ("author_machine", "author_role", "author_session", "author_surface")

# Par table : privilège → None (toute la table) ou les colonnes. Les clés étrangères se vérifient sous le propriétaire.
Rights = dict[str, dict[str, tuple[str, ...] | None]]
GRANTS: Rights = {
    # Le service lit les empreintes des jetons durables ; seule l'administration (sous le propriétaire) les écrit. Lui n'ajoute
    # qu'une machine sans jeton, dont la personne vient d'approuver la clé.
    "machines": {"SELECT": ALL, "INSERT": ("name",)},
    "machine_enrolments": {"SELECT": ALL, "INSERT": ("machine", "public_key", "code_sha256", "address", "expires_at"), "DELETE": ALL},
    "machine_keys": {"SELECT": ALL, "INSERT": ("machine", "public_key", "approved_by"), "UPDATE": ("last_at", "pinned", "revoked_at")},
    "machine_tokens": {"SELECT": ALL, "INSERT": ("token_sha256", "key_id", "expires_at"), "UPDATE": ("expires_at",), "DELETE": ALL},
    "machine_assertions": {"SELECT": ALL, "INSERT": ("key_id", "jti", "expires_at"), "DELETE": ALL},
    "machine_networks": {"SELECT": ALL, "INSERT": ("key_id", "network"), "UPDATE": ("last_at",)},
    "machine_alerts": {"SELECT": ALL, "INSERT": ("key_id", "kind", "network"), "UPDATE": ("closed_at",)},
    # En ajout seul : ni version réécrite, ni effacement ; le numéro et l'heure ne se choisissent pas.
    "documents": {"SELECT": ALL, "INSERT": (
        "group_name", "kind", "name", "name_key", "version", "body", "deleted",
        "author_machine", "author_role", "author_session",
    )},
    # Les groupes réservés à une machine : seule l'administration (sous le propriétaire) les écrit.
    "group_reservations": {"SELECT": ALL},
    "role_departures": {"SELECT": ALL, "INSERT": ("role_key", "machine", "sid"), "UPDATE": ("machine", "sid", "at")},
    "session_snapshots": {"SELECT": ALL, "INSERT": ("machine", "sessions", "mod", "live"),
                          "UPDATE": ("sessions", "mod", "live", "seq", "published_at")},
    # Ce que la personne demande d'ouvrir (openings.py), 90 jours ; le numéro et l'heure ne se choisissent pas.
    "openings": {"SELECT": ALL, "INSERT": ("role_key", "machine", "asked_by"), "UPDATE": ("seq", "taken_at", "refusal"), "DELETE": ALL},
    # Ce que le chef d'une équipe demande de fermer (closings.py) : la dernière demande de chaque rôle.
    "closings": {"SELECT": ALL, "INSERT": ("role_key", "machine", "sid", "asked_by"),
                 "UPDATE": ("id", "machine", "sid", "asked_by", "asked_at", "taken_at", "refusal")},
    # La pause : une seule ligne, jamais créée ni effacée par le service.
    "delivery": {"SELECT": ALL, "UPDATE": ("paused_at", "paused_by")},
    # L'identifiant de l'organisation : tiré par la migration, lu seulement.
    "identity": {"SELECT": ALL},
    # Les réglages de la personne, en ajout seul.
    "preferences": {"SELECT": ALL, "INSERT": ("version", "rules", *AUTHOR)},
    # Les choses à faire entre personnes ; rien ne s'efface.
    "todos": {"SELECT": ALL, "INSERT": ("title", "author", "assignee", "due", "status", "by_assistant"),
              "UPDATE": ("assignee", "due", "status", "thread_id", "closed_at")},
    "todo_messages": {"SELECT": ALL, "INSERT": ("todo_id", "author", "kind", "text", "by_assistant")},
    "todo_reads": {"SELECT": ALL, "INSERT": ("todo_id", "person", "message_id"), "UPDATE": ("message_id",)},
    # Les réponses déjà rendues aux écritures rejouables, 7 jours.
    "idempotency_keys": {"SELECT": ALL, "INSERT": ("machine", "key", "request_hash", "response"), "DELETE": ALL},
    # Les connexions ouvertes par mot de passe : ouvertes, et retirées à la déconnexion.
    "logins": {"SELECT": ALL, "INSERT": ("token_sha256", "password_key", "expires_at"), "DELETE": ALL},
    # Les appareils inscrits aux notifications : la personne les inscrit et les retire, yah note l'issue des envois.
    "push_subscriptions": {"SELECT": ALL, "DELETE": ALL, "INSERT": ("endpoint", "p256dh", "auth", "person", "label"),
                           "UPDATE": ("p256dh", "auth", "person", "label", "last_sent_at", "last_error")},
    # Les groupes et les acteurs : l'état en vigueur, jamais effacé, et l'historique en ajout seul.
    # Un rôle garde son identifiant et son genre ; le service ne crée pas de personne.
    "projects": {"SELECT": ALL, "INSERT": ("name", "status", "folder", "version", *AUTHOR),
                 "UPDATE": ("status", "folder", "color", "version", "seq", "at", *AUTHOR)},
    "project_history": {"SELECT": ALL, "INSERT": ("name", "version", "status", "folder", *AUTHOR)},
    "actors": {"SELECT": ALL, "INSERT": ("name_key", "name", "kind", "group_name", "manager_key", "helps", "rank", "status", "version",
                                         *AUTHOR),
               "UPDATE": ("name", "long_name", "is_private", "shown_at", "group_name", "manager_key", "helps", "rank", "status", "version", "seq", "at", *AUTHOR)},
    # Qui, d'un autre compte, est dans quel groupe (humans.py).
    "humans": {"SELECT": ALL, "INSERT": ("actor_key", "group_name", "account", "link", "since"), "UPDATE": ("link", "since", "added_at", "left_at")},
    "observers": {"SELECT": ALL, "INSERT": ("actor_key", "group_name", "account", "link", "since"), "UPDATE": ("link", "since", "added_at", "left_at")},
    "task_guests": {"SELECT": ALL, "INSERT": ("thread_id", "actor_key", "account", "link", "since"), "UPDATE": ("link", "since", "added_at", "left_at")},
    # Les noms d'un rôle renommé, en ajout seul : un ancien nom mène toujours à lui.
    "actor_names": {"SELECT": ALL, "INSERT": ("name_key", "actor_key", "name")},
    "teams": {"SELECT": ALL, "INSERT": ("name", "lead_key", "is_craft"), "UPDATE": ("name", "lead_key"), "DELETE": ALL},
    "actor_history": {"SELECT": ALL, "INSERT": ("name_key", "label", "version", "group_name", "manager_key", "helps", "rank", "status",
                                                *AUTHOR)},
    # Les fils : l'auteur, le destinataire et le sujet ne changent pas ; les messages sont en ajout seul.
    "threads": {"SELECT": ALL, "INSERT": (
        "id", "kind", "author_key", "channel", "dest_kind", "dest_key", "dest_group", "assignee_key", "subject", "status",
        "queue", "rank", "priority", "blocking", "due", "reminders", "ref", "owner", "options", "about", "part_of", "starts_after", "waiting_for",
        "human_group", "at_once",
    ), "UPDATE": (
        "seq", "version", "assignee_key", "status", "queue", "rank", "starred", "priority", "blocking", "due", "reminders",
        "ref", "owner", "changed_at", "closed_at", "part_of", "starts_after", "waiting_for", "recalled_on", "human_group", "partner_key", "options",
    )},
    "thread_messages": {"SELECT": ALL, "INSERT": (
        "id", "thread_id", "kind", "author_key", "channel", "machine", "session", "text", "choice", "detail")},
    "thread_reads": {"SELECT": ALL, "INSERT": ("thread_id", "actor_key", "message_id"), "UPDATE": ("message_id", "at")},
    # Le service vérifie au démarrage que les migrations sont passées.
    "schema_migrations": {"SELECT": ALL},
}
SEQUENCES: dict[str, tuple[str, ...]] = {"yah_seq": ("USAGE",)}

RELKINDS = "('r', 'p', 'v', 'm')"

# Les droits réels du rôle, lus dans les ACL (pas dans information_schema, qui ne montre que
# les droits donnés ou reçus par le rôle courant).
ACTUAL = """
    SELECT c.relname AS name, a.privilege_type AS privilege, NULL::text AS column_name
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace, aclexplode(c.relacl) a
    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
      AND a.grantee = (SELECT oid FROM pg_roles WHERE rolname = %(app)s)
    UNION ALL
    SELECT c.relname, a.privilege_type, att.attname::text
    FROM pg_attribute att JOIN pg_class c ON c.oid = att.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace,
         aclexplode(att.attacl) a
    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm') AND NOT att.attisdropped
      AND a.grantee = (SELECT oid FROM pg_roles WHERE rolname = %(app)s)
"""

# Un rôle applicatif n'a aucun de ces pouvoirs ; « propriétaire » s'entend aussi d'un membre
# du propriétaire, même NOINHERIT (SET ROLE lui suffit).
POWERS = """
    SELECT current_user AS role, r.rolsuper, r.rolcreaterole, r.rolcreatedb, r.rolbypassrls,
           has_schema_privilege('public', 'CREATE') AS schema_create,
           has_database_privilege(current_database(), 'CREATE') AS database_create,
           EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND pg_has_role(c.relowner, 'MEMBER')) AS owner
    FROM pg_roles r WHERE r.rolname = current_user
"""


def rows(conn, sql: str, params=None) -> list[dict]:
    return conn.cursor(row_factory=dict_row).execute(sql, params).fetchall()


def expected(tables: Rights = GRANTS, sequences: dict = SEQUENCES) -> set[tuple[str, str, str | None]]:
    out = set()
    for table, privileges in tables.items():
        for privilege, columns in privileges.items():
            out |= {(table, privilege, None)} if columns is ALL else {(table, privilege, c) for c in columns}
    for sequence, privileges in sequences.items():
        out |= {(sequence, privilege, None) for privilege in privileges}
    return out


def check(conn, app: str, tables: Rights = GRANTS, sequences: dict = SEQUENCES) -> tuple[set, set]:
    """(manquants, en trop) : les droits du rôle `app` comparés à ceux déclarés."""
    actual = {(r["name"], r["privilege"], r["column_name"]) for r in rows(conn, ACTUAL, {"app": app})}
    want = expected(tables, sequences)
    return want - actual, actual - want


def excess_powers(conn) -> tuple[str, list[str]]:
    """Le rôle courant et les pouvoirs qu'un rôle applicatif ne doit pas avoir."""
    (row,) = rows(conn, POWERS)
    excess = [label for label, flag in (
        ("superutilisateur", row["rolsuper"]), ("CREATEROLE", row["rolcreaterole"]),
        ("CREATEDB", row["rolcreatedb"]), ("BYPASSRLS", row["rolbypassrls"]),
        ("CREATE sur le schéma public", row["schema_create"]), ("CREATE sur la base", row["database_create"]),
        ("propriétaire d'objets du schéma", row["owner"]),
    ) if flag]
    return row["role"], excess


def check_app_role(conn) -> None:
    """Lève si le service tourne avec plus que ses droits."""
    role, excess = excess_powers(conn)
    if excess:
        raise RuntimeError(
            f"la base est jointe sous « {role} », qui n'est pas un rôle applicatif : {', '.join(excess)}. "
            "YAH_DATABASE_URL doit désigner le rôle applicatif ; le propriétaire ne sert qu'aux migrations."
        )


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def apply(conn, app: str, declared: Rights = GRANTS, sequences: dict = SEQUENCES, is_ahead: bool = False) -> None:
    """Sous le propriétaire, dans la transaction des migrations : tout retirer au rôle, puis accorder ce qui est déclaré.
    `is_ahead` : une version plus récente est passée sur cette base ; ses tables restent, sans aucun droit."""
    if not rows(conn, "SELECT 1 FROM pg_roles WHERE rolname = %s", (app,)):
        raise RuntimeError(f"le rôle applicatif « {app} » n'existe pas (YAH_APP_ROLE)")
    tables = {r["relname"] for r in rows(conn, f"""
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind IN {RELKINDS}""")}
    if set(declared) - tables or (tables - set(declared) and not is_ahead):
        raise RuntimeError(
            "les droits déclarés ne décrivent pas le schéma : tables sans droits déclarés "
            f"{sorted(tables - set(declared))}, tables déclarées absentes {sorted(set(declared) - tables)}"
        )
    role = quote(app)
    statements = [
        f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}",
        f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {role}",
        f"ALTER DEFAULT PRIVILEGES REVOKE ALL ON TABLES FROM {role}",
        f"ALTER DEFAULT PRIVILEGES REVOKE ALL ON SEQUENCES FROM {role}",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {role}",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {role}",
    ]
    for table, privileges in declared.items():
        for privilege, columns in privileges.items():
            target = privilege if columns is ALL else f"{privilege} ({', '.join(map(quote, columns))})"
            statements.append(f"GRANT {target} ON {quote(table)} TO {role}")
    for sequence, privileges in sequences.items():
        statements.append(f"GRANT {', '.join(privileges)} ON SEQUENCE {quote(sequence)} TO {role}")
    for statement in statements:
        conn.execute(statement)
