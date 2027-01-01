"""À qui yah peut écrire par e-mail, et jusqu'où chacun a été prévenu (post.py)."""


def keep_address(conn, issuer: str, sub: str, allowed: frozenset[int], address: str | None) -> None:
    """L'adresse lue à cette connexion remplace l'ancienne ; sans elle, yah n'en garde aucune."""
    conn.execute("""INSERT INTO mailings (account_id, address) SELECT account_id, %s FROM identities WHERE issuer = %s AND sub = %s AND account_id = ANY(%s)
                    ON CONFLICT (account_id) DO UPDATE SET address = excluded.address""", (address, issuer, sub, list(allowed)))


def forget_others(conn, allowed: frozenset[int]) -> None:
    """Au démarrage : yah ne garde pas l'adresse d'un compte qui ne reçoit plus rien, ou qui est fermé."""
    conn.execute("""UPDATE mailings SET address = NULL WHERE address IS NOT NULL
                    AND (account_id <> ALL(%s) OR account_id IN (SELECT id FROM accounts WHERE closed_at IS NOT NULL))""", (list(allowed),))


def of(conn, account: int) -> dict | None:
    return conn.execute("SELECT address, stopped_at FROM mailings WHERE account_id = %s", (account,)).fetchone()


def stop(conn, account: int) -> None:
    conn.execute("INSERT INTO mailings (account_id, stopped_at) VALUES (%s, now()) ON CONFLICT (account_id) DO UPDATE SET stopped_at = now()", (account,))


def resume(conn, account: int) -> None:
    """Elle repart d'aujourd'hui : ce qui est arrivé pendant l'arrêt n'est pas envoyé."""
    conn.execute("DELETE FROM mail_marks WHERE account_id = %s", (account,))
    conn.execute("UPDATE mailings SET stopped_at = NULL, tried_at = NULL WHERE account_id = %s", (account,))


def take_hour(conn, account: int) -> str | None:
    """Son adresse, une seule fois par heure d'horloge ; rien si elle a arrêté, si son compte est fermé, ou si l'heure est déjà prise."""
    row = conn.execute("""UPDATE mailings m SET tried_at = now() FROM accounts a
                          WHERE a.id = m.account_id AND a.closed_at IS NULL AND m.account_id = %s AND m.address IS NOT NULL AND m.stopped_at IS NULL
                            AND (m.tried_at IS NULL OR m.tried_at < date_trunc('hour', now())) RETURNING m.address""", (account,)).fetchone()
    return row and row["address"]


def marks(conn, account: int) -> dict[tuple[int, str], int]:
    return {(row["owner"], row["group_name"]): row["upto"] for row in conn.execute("SELECT owner, group_name, upto FROM mail_marks WHERE account_id = %s", (account,))}


def advance(conn, account: int, reached: dict[tuple[int, str], int]) -> None:
    for (owner, group), upto in reached.items():
        conn.execute("""INSERT INTO mail_marks (account_id, owner, group_name, upto) VALUES (%s, %s, %s, %s)
                        ON CONFLICT (account_id, owner, group_name) DO UPDATE SET upto = greatest(mail_marks.upto, excluded.upto)""", (account, owner, group, upto))


def has_seen(conn, account: int, owner: int, group: str, upto: int) -> None:
    """Elle a ouvert la page de ce groupe : ce qu'elle y a vu ne lui sera pas écrit."""
    conn.execute("UPDATE mail_marks SET upto = greatest(upto, %s) WHERE account_id = %s AND owner = %s AND group_name = %s", (upto, account, owner, group))
