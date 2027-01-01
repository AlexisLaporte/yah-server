"""Les écritures rejouables : avec Idempotency-Key (uuid), une seconde requête de la même machine avec la
même clé dans les 7 jours au moins rend la réponse déjà donnée, sans rien refaire."""
import hashlib
import json
import uuid

from fastapi import HTTPException
from psycopg.types.json import Jsonb

DAYS = 7


def digest(*parts: object) -> bytes:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).digest()


def replayed(conn, machine: str, key: str | None, request_hash: bytes) -> dict | None:
    """La réponse déjà rendue pour cette clé, ou None ; tient la clé jusqu'à la fin de la transaction
    pour qu'une requête jumelle attende la première."""
    if key is None:
        return None
    try:
        key = str(uuid.UUID(key))
    except ValueError:
        raise HTTPException(400, "Idempotency-Key : un uuid attendu")
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"idem/{machine}/{key}",))
    row = conn.execute("SELECT * FROM idempotency_keys WHERE machine = %s AND key = %s", (machine, key)).fetchone()
    if row is not None and bytes(row["request_hash"]) != request_hash:
        raise HTTPException(422, "Idempotency-Key déjà utilisée pour une autre requête")
    return row["response"] if row else None


def forget(conn) -> None:
    """Efface les clés périmées. L'horloge seule le fait (recall.py), une fois par jour : deux écritures qui effaceraient la même ligne, chacune avec ses
    verrous, s'attendraient l'une l'autre."""
    conn.execute("DELETE FROM idempotency_keys WHERE at < now() - make_interval(days => %s)", (DAYS,))


def keep(conn, machine: str, key: str | None, request_hash: bytes, response: dict) -> None:
    if key is not None:
        conn.execute("INSERT INTO idempotency_keys (machine, key, request_hash, response) VALUES (%s, %s, %s, %s)",
                     (machine, str(uuid.UUID(key)), request_hash, Jsonb(response)))
