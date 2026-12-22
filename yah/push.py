"""Les notifications sur les appareils de la personne (Web Push).

Un appareil s'inscrit depuis la page /boite (yah/static/push.js) : le navigateur rend un point
d'envoi chez son service de notification (Google, Apple, Mozilla) et deux clés ; yah les garde
dans push_subscriptions. Quand une demande arrive à la personne (ouverte, passée ou rouverte), yah
signe un envoi avec sa clé VAPID et le pousse, chiffré pour l'appareil, à chaque inscription ;
rien pendant la pause. Un point d'envoi que le service dit disparu (404, 410) est oublié.

La clé privée vient de YAH_VAPID_PRIVATE_KEY (32 octets en base64url) : sans elle, rien n'est envoyé et la page le dit.
"""
import json
import logging
import os
import threading
from collections.abc import Callable

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
import requests
from py_vapid import Vapid02, b64urlencode
from pywebpush import WebPushException, webpush

from . import delivery, settings, threads
from .rules import PERSON

log = logging.getLogger("yah.push")
TTL = 24 * 3600


def payload(one: dict) -> dict:
    """Ce que l'appareil affiche de cette demande (son en-tête) : son auteur en titre, son sujet en
    corps ; un toucher l'ouvre dans la boîte."""
    return {"title": f"{'Bloqué' if one['blocking'] else 'Demande'} · {one['author'] or 'sans rôle'}", "body": one["subject"],
            "url": f"/boite/{one['id']}", "tag": f"yah-{one['id']}"}


class Push:
    def __init__(self, private_key: str | None, transport: Callable = webpush,
                 spawn: Callable[[Callable[[], None]], None] | None = None):
        self.vapid = Vapid02.from_raw(private_key.encode()) if private_key else None
        self.public_key = (b64urlencode(self.vapid.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
                           if self.vapid else None)
        self.transport = transport
        self.spawn = spawn or (lambda work: threading.Thread(target=work, daemon=True).start())

    @classmethod
    def from_env(cls) -> "Push":
        key = os.environ.get("YAH_VAPID_PRIVATE_KEY") or None
        if key is None:
            log.warning("YAH_VAPID_PRIVATE_KEY absente : aucune notification ne part")
        return cls(key)

    def send(self, subscription: dict, message: dict) -> None:
        # Aucune redirection suivie : l'envoi ne va qu'à l'hôte vérifié à l'inscription (routes/push.py).
        session = requests.Session()
        session.max_redirects = 0
        self.transport(
            subscription_info={"endpoint": subscription["endpoint"],
                               "keys": {"p256dh": subscription["p256dh"], "auth": subscription["auth"]}},
            data=json.dumps(message, ensure_ascii=False), vapid_private_key=self.vapid,
            vapid_claims={"sub": settings.origin()}, ttl=TTL, timeout=10, requests_session=session)

    def deliver(self, pool, message: dict, endpoint: str | None = None) -> int:
        """Pousse `message` à chaque inscription (ou à la seule `endpoint`) ; rend le nombre d'envois réussis."""
        with pool.connection() as conn:
            rows = conn.execute("SELECT * FROM push_subscriptions WHERE %s::text IS NULL OR endpoint = %s",
                                (endpoint, endpoint)).fetchall()
        sent = 0
        for one in rows:
            try:
                self.send(one, message)
            except WebPushException as error:
                status = error.response.status_code if error.response is not None else None
                with pool.connection() as conn:
                    if status in (404, 410):
                        conn.execute("DELETE FROM push_subscriptions WHERE endpoint = %s", (one["endpoint"],))
                    else:
                        conn.execute("UPDATE push_subscriptions SET last_error = %s WHERE endpoint = %s",
                                     (f"{status or ''} {error}"[:500], one["endpoint"]))
                log.warning("notification refusée par %s : %s", one["endpoint"][:60], status)
                continue
            except Exception as error:  # le réseau : noté sur l'inscription, sans arrêter les autres
                with pool.connection() as conn:
                    conn.execute("UPDATE push_subscriptions SET last_error = %s WHERE endpoint = %s",
                                 (str(error)[:500], one["endpoint"]))
                log.warning("notification non partie vers %s : %s", one["endpoint"][:60], error)
                continue
            sent += 1
            with pool.connection() as conn:
                conn.execute("UPDATE push_subscriptions SET last_sent_at = now(), last_error = NULL WHERE endpoint = %s",
                             (one["endpoint"],))
        return sent

    def notify(self, pool, one: dict) -> None:
        """Après l'ouverture, le passage ou la réouverture d'un fil (son en-tête) : une demande que porte
        désormais la personne part sur ses appareils, hors pause, sans retenir la réponse au geste."""
        if self.vapid is None or not threads.is_asked(one) or one["last"]["author"] == PERSON:
            return

        def work() -> None:
            with pool.connection() as conn:
                if delivery.load(conn)["paused_at"] is not None:
                    return
            self.deliver(pool, payload(one))
        self.spawn(work)
