"""Les assistants d'une personne (Claude…) : ceux qu'elle laisse tenir ses choses à faire. Relu à chaque appel : fermer coupe aussitôt, sans attendre
la fin du jeton. Les applications possibles sont celles du service (YAH_ASSISTANTS), jamais une autre."""


def opened(conn, account: int) -> dict:
    """Application → depuis quand."""
    return {row["client_id"]: row["opened_at"] for row in conn.execute("SELECT client_id, opened_at FROM assistants WHERE account_id = %s", (account,))}


def let_in(conn, account: int, client: str) -> None:
    conn.execute("INSERT INTO assistants (account_id, client_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (account, client))


def shut_out(conn, account: int, client: str) -> None:
    conn.execute("DELETE FROM assistants WHERE account_id = %s AND client_id = %s", (account, client))


def whose(conn, issuer: str, sub: str, client: str) -> dict | None:
    """Le compte ouvert que nomme un jeton, si sa personne laisse entrer cette application."""
    return conn.execute("""SELECT a.id, a.name FROM identities i JOIN accounts a ON a.id = i.account_id JOIN assistants s ON s.account_id = a.id
                           WHERE i.issuer = %s AND i.sub = %s AND s.client_id = %s AND a.closed_at IS NULL""", (issuer, sub, client)).fetchone()
