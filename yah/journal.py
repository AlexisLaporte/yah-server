"""Le journal du service : une ligne pour ce qui échoue ou tarde, aucune pour le reste.

Les machines interrogent yah plusieurs fois par seconde : le journal d'accès d'uvicorn noierait le reste. Une ligne ne dit ni qui demande, ni ce qui suit « ? » (une recherche peut citer quelqu'un).
"""
import logging
import time

log = logging.getLogger("yah.journal")
# Au-delà, une réponse se dit même réussie.
SLOW_S = 1.0


class Journal:
    def __init__(self, app):
        self.app = app
        logging.getLogger("uvicorn.access").disabled = True

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = time.monotonic()

        async def said(message):
            # Au début de la réponse : un flux (/api/live) reste ouvert des heures sans être lent.
            if message["type"] == "http.response.start":
                spent = time.monotonic() - start
                if message["status"] >= 400 or spent >= SLOW_S:
                    log.warning("%s %r %d en %d ms", scope["method"], scope["path"], message["status"], spent * 1000)
            await send(message)

        await self.app(scope, receive, said)
