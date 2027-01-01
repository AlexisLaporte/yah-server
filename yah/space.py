"""L'espace : ce qui appartient à une personne, ses rôles, ses fils, ses sessions, ses réglages. Un espace est une application
entière (app.create_app) sur sa propre base ; aucune requête n'a donc à dire de qui elle parle, ni ne peut lire chez un autre.

Ce qui n'est pas en base et change d'un espace à l'autre est ici, et se lit par `here()`. L'espace est posé à l'entrée de chaque
requête (InSpace) et de l'horloge (recall.py). Hors d'une application (l'administration, un script), c'est celui de l'environnement.
"""
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo


@dataclass
class Space:
    # Son nom dans le service ; vide dans une installation à une seule personne.
    name: str = ""
    # Vides : ceux de l'installation (settings.py).
    workspace_root: str | None = None
    timezone: ZoneInfo | None = None
    # Les réglages de la personne en vigueur (preferences.Known), lus de sa base.
    preferences: Any = None
    # Devant toute adresse qui y mène d'ailleurs, un e-mail ou une alerte : le même numéro désigne une autre tâche dans une autre organisation. Vide pour la première
    # d'une personne.
    prefix: str = ""
    # Son identifiant, lu de sa base au démarrage : il reste le même si le nom change.
    id: str = ""


_here: ContextVar[Space] = ContextVar("yah_space", default=Space())


def here() -> Space:
    return _here.get()


def enter(space: Space) -> None:
    """Pour la vie d'un fil d'exécution, ou d'une tâche."""
    _here.set(space)


class InSpace:
    """Chaque requête, socket comprise, a lieu dans l'espace de son application."""

    def __init__(self, app, space: Space):
        self.app, self.space = app, space

    async def __call__(self, scope, receive, send) -> None:
        token = _here.set(self.space)
        try:
            await self.app(scope, receive, send)
        finally:
            _here.reset(token)
