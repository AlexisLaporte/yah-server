"""La taille d'un corps de requête, bornée avant que yah ne le lise : l'entrée et le jeton ne se vérifient qu'après, et un
inconnu remplirait sinon la mémoire."""
import asyncio
import time

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# La borne d'un corps, et celles de deux routes : un lot de textes mis en JSON (routes/batch.py), un mot de passe et une
# adresse de retour (routes/login.py).
MOST = 2 * 1024 * 1024
BY_PATH = {"/batch": 16 * 1024 * 1024, "/entrer": 16 * 1024}
# Un corps arrive en entier dans ce délai : une requête jamais finie ne garde pas sa place.
WITHIN_S = 60.0
# Tous les corps tenus en même temps, ensemble.
ALL = 64 * 1024 * 1024


class Refusal(Exception):
    def __init__(self, status: int, said: str):
        super().__init__(said)
        self.status, self.said = status, said


class Bodies:
    """413 au-delà de la borne, sur la taille annoncée, sinon sur les octets reçus ; 503 si trop de corps arrivent à la fois."""
    def __init__(self, app: ASGIApp, by_path: dict[str, int] = BY_PATH):
        self.app, self.by_path = app, by_path
        self.held = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        most = self.by_path.get(scope["path"], MOST)
        too_large = Refusal(413, f"corps de la requête : {most // 1024} Kio au plus")
        announced = next((value for name, value in scope["headers"] if name == b"content-length"), b"0")
        if not announced.isdigit() or int(announced) > most:
            return await self.refuse(too_large, scope, receive, send)
        received, is_started, is_whole = 0, False, False
        until = time.monotonic() + WITHIN_S
        refusal: Refusal | None = None

        async def counted() -> Message:
            nonlocal received, refusal, is_whole
            # Le corps reçu, une réponse en flux attend encore ici que le client parte.
            try:
                message = await (receive() if is_whole else asyncio.wait_for(receive(), until - time.monotonic()))
            except TimeoutError:
                refusal = Refusal(408, f"corps de la requête : {WITHIN_S:.0f} secondes au plus")
                raise refusal from None
            is_whole = not message.get("more_body", False)
            size = len(message.get("body", b""))
            received += size
            self.held += size
            if received > most:
                refusal = too_large
            elif self.held > ALL:
                refusal = Refusal(503, "trop de requêtes volumineuses en même temps : réessayer")
            if refusal:
                raise refusal
            return message

        async def noted(message: Message) -> None:
            """Refusé, ce que répond l'application (elle prend l'arrêt pour un corps illisible) est tu."""
            nonlocal is_started
            if refusal is None or is_started:
                is_started = True
                await send(message)

        try:
            await self.app(scope, counted, noted)
        except Refusal:
            pass
        finally:
            self.held -= received
        if refusal and not is_started:
            await self.refuse(refusal, scope, receive, send)

    @staticmethod
    async def refuse(refusal: Refusal, scope: Scope, receive: Receive, send: Send) -> None:
        # La suite du corps n'est pas lue : la connexion ne sert plus.
        await JSONResponse({"detail": refusal.said}, status_code=refusal.status, headers={"Connection": "close"})(scope, receive, send)
