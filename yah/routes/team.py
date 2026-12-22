"""L'équipe d'un coup (yah/team.py) : groupes → rôles → sessions ouvertes, ce qui attend la
personne, la dernière session fermée à reprendre. Lue par les machines ; la personne la voit
sur /equipe."""
from fastapi import APIRouter, Depends, Request

from ..auth import machine_of
from ..team import team

router = APIRouter()


@router.get("/team")
def read(request: Request, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        return team(conn)
