"""La pause, lue par les machines (yah/delivery.py)."""
from fastapi import APIRouter, Depends, Request

from .. import delivery
from ..auth import machine_of

router = APIRouter()


@router.get("/delivery")
def read(request: Request, _: str = Depends(machine_of)) -> dict:
    """La pause, en lecture : seule la personne la pose et la lève (/boite)."""
    with request.app.state.pool.connection() as conn:
        return delivery.public(delivery.load(conn))
