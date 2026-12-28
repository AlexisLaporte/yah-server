"""Les verrous des écritures : pris dans une transaction, rendus avec elle."""

# Le verrou de l'organigramme : acteurs et groupes s'écrivent un à la fois.
CHART = "organigramme"


def lock(conn, *names: str) -> None:
    """Prend ces verrous jusqu'à la fin de la transaction, dans un ordre fixe (l'organigramme d'abord) :
    deux écritures croisées ne s'attendent pas l'une l'autre."""
    for name in sorted(set(names), key=lambda one: (one != CHART, one)):
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (name,))
