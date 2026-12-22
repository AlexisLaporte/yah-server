"""Les groupes réservés à une machine : le mod n'y prend pas de rôle ailleurs."""
from fastapi import APIRouter, Depends, Request

from .. import reservations
from ..auth import machine_of

router = APIRouter()


@router.get("/reservations")
def list_reservations(request: Request, _: str = Depends(machine_of)) -> dict:
    with request.app.state.pool.connection() as conn:
        found = reservations.all_(conn)
    return {"reservations": [{"group": group, "machine": machine} for group, machine in sorted(found.items())]}
