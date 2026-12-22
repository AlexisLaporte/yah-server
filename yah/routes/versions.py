"""Ce que partagent les écritures versionnées : le corps d'un texte, le nom d'un groupe, la version sur
laquelle s'appuie une écriture."""
import re

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

from ..rules import GROUP

ETAG = re.compile(r'^(?:W/)?"(\d+)"$')


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str


def check_group(group: str) -> None:
    if not GROUP.fullmatch(group):
        raise HTTPException(404, f"nom de groupe invalide : {group!r} (minuscules, chiffres, « _ » et « - »)")


def expected_version(if_match: str | None, if_none_match: str | None) -> int:
    """La version sur laquelle s'appuie l'écriture ; 0 pour un texte neuf."""
    if if_none_match is not None:
        if if_none_match.strip() != "*" or if_match is not None:
            raise HTTPException(400, "If-None-Match n'admet que « * », et jamais avec If-Match")
        return 0
    if if_match is None:
        raise HTTPException(428, 'If-Match: "<version>" attendu (If-None-Match: * pour un texte neuf)')
    found = ETAG.fullmatch(if_match.strip())
    if not found:
        raise HTTPException(400, 'If-Match : "<version>" attendu, par exemple "3"')
    return int(found[1])
