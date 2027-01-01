"""Les modèles de rôle (yah/models) : pour l'outil `role` du mod, et la page de la personne."""
from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from .. import settings, ui_manage
from ..auth import machine_of
from ..models import models
from .edit import Person, person_of, respond
from .shell import shell

router = APIRouter()


@router.get("/models")
def read(_: str = Depends(machine_of)) -> dict:
    return {"models": list(models())}


@router.get("/modeles", response_class=HTMLResponse)
def show(person: Person = Depends(person_of)) -> HTMLResponse:
    if settings.has_screens_end():
        return respond(shell())
    return respond(ui_manage.models_page(person, models()))
