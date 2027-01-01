"""Les outils par MCP : l'ouverture, les refus, et le rôle que tient l'agent."""
import pytest

from conftest import Machine, actor, seat, sid, text
from test_threads import start, views
from yah import cli


@pytest.fixture
def agent(machines, database, monkeypatch, capsys):
    """Un appel JSON-RPC de l'agent « codex », qui tient « yah codex »."""
    laptop = machines["portable"]
    seat(laptop, "harness", "yah cto")
    assert actor(laptop, "yah codex", group="harness", manager="yah cto").status_code == 200
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    cli.main(["agent", "add", "codex", "Yah Codex"])
    codex = Machine(laptop.client, "codex", capsys.readouterr().out.strip())

    def send(method, params=None, **message):
        return codex.call("POST", "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}, **message})
    send.machine = codex
    return send


def said(answer) -> tuple[str, bool]:
    assert answer.status_code == 200, answer.text
    result = answer.json()["result"]
    return result["content"][0]["text"], result["isError"]


def test_a_client_opens_then_lists_the_tools(agent):
    opened = agent("initialize", {"protocolVersion": "2025-06-18"}).json()["result"]
    assert opened["protocolVersion"] == "2025-06-18" and "« yah codex »" in opened["instructions"]
    assert agent("initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == "2025-11-25"
    listed = {one["name"]: one["inputSchema"]["properties"] for one in agent("tools/list").json()["result"]["tools"]}
    assert set(listed) == {"send", "role", "task", "ask"}
    # Un agent lit les rôles et les textes ; il ne les change pas.
    assert set(listed["role"]) == {"search", "read", "tasks", "etat", "model", "equipe"}


def test_an_unknown_method_and_a_notification(agent):
    assert agent("server/discover").json()["error"]["code"] == -32601
    codex = agent.machine
    note = codex.call("POST", "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert note.status_code == 202 and note.content == b""
    assert codex.call("GET", "/mcp").status_code == 405
    assert codex.call("POST", "/mcp", json=[]).status_code == 400


def test_the_token_of_an_agent_opens_only_this_door(agent, machines, database):
    codex, laptop = agent.machine, machines["portable"]
    for path in ("/threads", "/texts", "/sessions", "/actors", "/team", "/tools", "/history"):
        assert codex.call("GET", path).status_code == 403, path
    # Ni son nom de rôle, ni le bandeau de la personne ne lui ouvrent les autres routes.
    asked = {"kind": "demande", "to": {"actor": "yah cto"}, "subject": "Sujet"}
    assert codex.call("POST", "/threads", role="yah%20cto", session=sid(), headers={"Yah-Channel": "bandeau"}, json=asked).status_code == 403
    assert codex.call("POST", "/tools/task", role="yah%20cto", session=sid(), json={"arguments": {}}).status_code == 403
    # Une machine n'y entre pas, un jeton inconnu non plus.
    assert laptop.call("POST", "/mcp", role="yah%20codex", json={}).status_code == 403
    assert Machine(laptop.client, "x", "yah_x").call("POST", "/mcp", json={}).status_code == 401
    cli.main(["machine", "revoke", "codex"])
    laptop.client.app.state.tokens.clear()
    assert agent("tools/list").status_code == 401


def test_the_role_of_the_token_wins_over_the_header(agent):
    codex = agent.machine
    listed = codex.call("POST", "/mcp", role="yah%20cto", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).json()
    assert "« yah codex »" in listed["result"]["instructions"]


def test_an_agent_is_added_for_an_active_role_only(agent):
    with pytest.raises(SystemExit, match="rôle actif attendu"):
        cli.main(["agent", "add", "autre", "inconnu"])


def test_the_agent_works_in_the_name_of_its_role(agent, machines):
    laptop = machines["portable"]
    number = start(laptop, "yah codex")["id"]
    text, is_refused = said(agent("tools/call", {"name": "task", "arguments": {"action": "list"}}))
    assert f"à lire : n° {number} « Sujet », de « yah cto »" in text and not is_refused
    assert "corps" in said(agent("tools/call", {"name": "send", "arguments": {"action": "read", "id": number}}))[0]
    said(agent("tools/call", {"name": "task", "arguments": {"action": "update", "id": number, "status": "completed", "result": "Fait."}}))
    assert views(laptop, "yah codex")["news"] == [] and views(laptop, "yah cto")["news"] == [number]
    text, is_refused = said(agent("tools/call", {"name": "send", "arguments": {"to": "inconnu", "kind": "info", "subject": "a", "message": "b"}}))
    assert is_refused and "acteur inconnu" in text
    assert agent("tools/call", {"name": "shell"}).json()["error"]["code"] == -32602


def test_an_agent_changes_neither_cards_nor_roles(agent, machines):
    text(machines["portable"], "/actors/yah%20codex/card", "# yah codex\nRôle : tu relis.\n")
    read, _ = said(agent("tools/call", {"name": "role", "arguments": {"read": "yah codex"}}))
    assert "tu relis" in read and "Pour la changer" not in read
    for arguments in ({"archive": "yah codex"}, {"edit": "yah cto", "old_text": "a", "new_text": "b"}, {"write": "vitrail/brief", "text": "x"}):
        answer, is_refused = said(agent("tools/call", {"name": "role", "arguments": arguments}))
        assert is_refused and "Paramètre inconnu pour l'outil role" in answer
    assert machines["portable"].call("GET", "/actors/yah%20codex").json()["status"] == "active"


def test_an_agent_does_not_read_what_awaits_the_person(agent, machines):
    asked = machines["portable"].call("POST", "/threads", role="yah%20cto", session=sid(), json={
        "kind": "demande", "to": {"actor": "personne"}, "subject": "Une affaire privée", "text": "Le détail."}).json()["id"]
    for name, arguments in (("send", {"action": "read", "id": asked}), ("task", {"action": "get", "id": asked})):
        answer, _ = said(agent("tools/call", {"name": name, "arguments": arguments}))
        assert "Le détail" not in answer and "affaire privée" not in answer, answer
