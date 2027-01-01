"""Les outils des sessions : écrire à un rôle, tenir ses demandes, demander à la personne, lire et changer les rôles, agir dans
les projets partagés.

Leurs consignes, leurs contrôles et leurs réponses vivent ici, une seule fois. Dans Claude Code, l'extension les
déclare tels que yah les donne et transmet chaque appel (routes/tools.py) ; un agent sans elle y vient par MCP
(routes/mcp.py).
"""
import functools
import hashlib
import json

from .. import settings
from . import ask, project, role, send, task
from .call import Call, need, told

TOOLS = {one.NAME: one for one in (send, role, task, ask, project)}
# Ce qu'un agent sans l'extension n'a pas.
SESSIONS_ONLY = {project.NAME}


def parameters(tool, is_agent: bool) -> dict:
    """Ses paramètres ; pour un agent, ceux qui lui sont ouverts ; sans ceux d'une fonction éteinte."""
    opened = getattr(tool, "AGENT_PARAMETERS", tool.PARAMETERS) if is_agent else tool.PARAMETERS
    said = getattr(tool, "WITH_DELEGATES", {}) if settings.has_delegates() else {}
    return {name: {**spec, "description": said.get(name, spec.get("description"))} for name, spec in tool.PARAMETERS.items()
            if name in opened and (settings.has_humans() or name not in getattr(tool, "WITH_HUMANS", ()))}


def description(tool, is_agent: bool) -> str:
    text = getattr(tool, "AGENT_DESCRIPTION", tool.DESCRIPTION) if is_agent else tool.DESCRIPTION
    return f"{text} {tool.DELEGATES}" if settings.has_delegates() and hasattr(tool, "DELEGATES") else text


def definitions(is_agent: bool = False) -> list[dict]:
    """Ce que lit une session de chaque outil ; ou un agent, à qui rien n'est annoncé et qui ne change pas les rôles."""
    return [{"name": name, "description": description(tool, is_agent),
             "inputSchema": {"type": "object", "properties": parameters(tool, is_agent)}} for name, tool in TOOLS.items()
            if not (is_agent and name in SESSIONS_ONLY)]


@functools.cache
def version() -> str:
    """Une empreinte des consignes : elle change avec elles."""
    return hashlib.sha256(json.dumps(definitions(), ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def run(call: Call, name: str, given: dict) -> str:
    """La réponse de l'outil ; lève Refusal, ou Question si la personne doit d'abord confirmer. L'une et l'autre annulent
    la transaction."""
    tool = TOOLS[name]
    known = [one for one in parameters(tool, call.is_agent) if one not in getattr(tool, "HERE", ())]
    unknown = [one for one in given if one not in known]
    need(not unknown, f"Paramètre inconnu pour l'outil {name} : {', '.join(unknown)}. Ses paramètres : {', '.join(known)}.")
    with told("Refusé"):
        text = tool.run(call, {one: value for one, value in given.items() if value is not None})
    if call.question:
        raise call.question
    if call.read_by:
        text += f"\nLisible par {', '.join(sorted(call.read_by))}, une autre personne, dans ce groupe : ni autre groupe, ni secret, ni client. Si c'est écrit, dis-le à ta personne."
    return text
