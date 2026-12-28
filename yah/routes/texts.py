"""La relève des textes, dont chaque machine tient une copie : le brief et l'en cours des groupes, la
fiche des rôles. Leur contenu seul : qui est actif, sous qui et dans quel dossier se lit dans /actors et
/projects."""
from fastapi import APIRouter, Depends, Request, Response

from ..auth import machine_of
from ..documents import DOCUMENT_COLUMNS, DOCUMENTS, public
from ..pages import Limit, cut

router = APIRouter()
# Le nom de chaque genre dans l'API, et ce à quoi le texte appartient.
KINDS = {"brief": ("brief", "group"), "chantier": ("current", "group"), "role": ("card", "role")}
OWNER = "CASE kind WHEN 'role' THEN name_key ELSE group_name END"
# La version supprimée d'une fiche dit qu'un rôle a changé de groupe ou s'est archivé : pas un texte.
LAST = f"""SELECT DISTINCT ON (kind, {OWNER}) * FROM {DOCUMENTS}
           WHERE kind IN ('brief', 'chantier', 'role') AND NOT (kind = 'role' AND deleted)
           ORDER BY kind, {OWNER}, version DESC"""


@router.get("/texts")
def changed(request: Request, since: int = 0, limit: int = Limit, _: str = Depends(machine_of)):
    """La version en vigueur de chaque texte changé depuis `since`, par pages (pages.py), et le repère d'où
    repartir ; 304 si rien n'a changé. Un rôle archivé garde sa dernière fiche."""
    mark = request.app.state.marks.get("documents")
    if since >= mark:
        return Response(status_code=304)
    with request.app.state.pool.connection() as conn:
        rows = conn.execute(f"""SELECT {DOCUMENT_COLUMNS} FROM ({LAST}) last WHERE NOT deleted AND seq > %s
                                ORDER BY seq LIMIT %s""", (since, limit + 1)).fetchall()
    kept, more = cut(rows, limit, lambda row: len(row["body"].encode()))
    return {"seq": kept[-1]["seq"] if more else max([mark, *(row["seq"] for row in kept)]),
            "texts": [shown(row) for row in kept], "more": more}


def shown(row: dict) -> dict:
    kind, owner = KINDS[row["kind"]]
    one = public(row)
    return {"kind": kind, owner: one[owner], **{name: one[name] for name in ("version", "seq", "author", "at", "body")}}
