"""Un corps trop gros est refusé avant l'entrée et le jeton, sur sa taille annoncée ou sur ce qui arrive."""
import asyncio

from yah import bodies


def test_only_a_batch_of_texts_may_be_large(app_client):
    large = b"x" * (bodies.MOST + 1)
    assert app_client.post("/batch", content=large).status_code != 413
    assert app_client.post("/batch", content=b"x" * (bodies.BY_PATH["/batch"] + 1)).status_code == 413


def test_the_bodies_held_together_are_bounded():
    """Ce que trois requêtes tiennent à la fois : la troisième dépasse ALL, elle est refusée, et la place revient."""
    async def scenario():
        gate, answers = asyncio.Event(), []

        async def app(scope, receive, send):
            while (await receive()).get("more_body"):
                pass
            await gate.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})

        held = bodies.Bodies(app)

        def request():
            async def receive():
                return {"type": "http.request", "body": b"x" * bodies.MOST, "more_body": False}

            async def send(message):
                if message["type"] == "http.response.start":
                    answers.append(message["status"])
            return asyncio.create_task(held({"type": "http", "path": "/mcp", "headers": []}, receive, send))
        first = [request() for _ in range(bodies.ALL // bodies.MOST)]
        await asyncio.sleep(0)
        await request()
        assert answers == [503]
        gate.set()
        await asyncio.gather(*first)
        assert answers[1:] == [200] * len(first) and held.held == 0
    asyncio.run(scenario())


def pieces(size: int):
    for _ in range(0, size, 65536):
        yield b"x" * 65536


def test_a_body_too_large_is_refused_before_anything_else(app_client):
    large = b"x" * (bodies.MOST + 1)
    for path in ("/mcp", "/tools/task", "/threads", "/reglages/pause"):
        answer = app_client.post(path, content=large)
        assert answer.status_code == 413 and "Kio au plus" in answer.json()["detail"], path
        assert app_client.post(path, content=b"{}").status_code in (401, 403), path


def test_the_login_takes_only_a_small_form(app_client):
    assert app_client.post("/entrer", content=b"x" * (bodies.BY_PATH["/entrer"] + 1)).status_code == 413


def test_a_body_that_does_not_say_its_size_is_counted(app_client):
    assert app_client.post("/tools/task", content=pieces(bodies.MOST + 65536)).status_code == 413
    assert app_client.post("/tools/task", content=pieces(65536)).status_code != 413
    assert app_client.post("/mcp", content=b"{}", headers={"Content-Length": "-1"}).status_code == 413


def test_a_body_that_never_ends_is_given_up(monkeypatch):
    monkeypatch.setattr("yah.bodies.WITHIN_S", 0.1)
    sent = []

    async def app(scope, receive, send):
        while (await receive()).get("more_body"):
            pass

    async def receive():
        if not sent:
            sent.append("début")
            return {"type": "http.request", "body": b"a", "more_body": True}
        await asyncio.sleep(5)

    async def send(message):
        sent.append(message.get("status"))
    guard = bodies.Bodies(app)
    asyncio.run(guard({"type": "http", "path": "/threads", "headers": []}, receive, send))
    assert sent[1] == 408 and guard.held == 0
