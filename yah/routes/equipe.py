"""Les anciennes adresses de l'équipe."""
from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from .edit import HEADERS

router = APIRouter()


@router.get("/etat")
def old_address() -> RedirectResponse:
    """L'ancienne page de l'état des rôles : l'équipe la remplace."""
    return RedirectResponse("/equipe", status_code=303, headers=HEADERS)
