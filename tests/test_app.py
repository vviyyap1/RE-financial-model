import asyncio
import json
import os
import time
from typing import ClassVar

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    StreamEvent,
    TextBlock,
    ToolPermissionContext,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from fastapi.testclient import TestClient

from server import agent
from server.app import create_app
from server.config import Settings, load_settings


def stream_event(event):
    return StreamEvent(uuid="u", session_id="s1", event=event)


class FakeClient:
    """Stands in for the Agent SDK: streams text, asks to run a command, then finishes."""

    made: ClassVar[list["FakeClient"]] = []

    def __init__(self, options):
        self.options = options
        self.prompt = None
        self.interrupted = asyncio.Event()
        FakeClient.made.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def query(self, prompt):
        self.prompt = prompt

    async def interrupt(self):
        self.interrupted.set()

    async def receive_response(self):
        if self.prompt == "crash":
            raise RuntimeError("boom")
        if self.prompt == "wait":
            await self.interrupted.wait()
        elif "run" in self.prompt:
            yield AssistantMessage(content=[ToolUseBlock("t1", "Bash", {"command": "ls"})], model="m")
            answer = await self.options.can_use_tool("Bash", {"command": "ls"}, ToolPermissionContext())
            ok = isinstance(answer, PermissionResultAllow)
            yield UserMessage(content=[ToolResultBlock("t1", "models" if ok else "denied", not ok)])
        else:
            yield stream_event({"type": "message_start"})
            yield stream_event({"type": "content_block_start", "content_block": {"type": "text"}})
            for part in ("The cap rate ", "is 5.8%."):
                yield stream_event({"type": "content_block_delta", "delta": {"type": "text_delta", "text": part}})
            yield AssistantMessage(content=[TextBlock("The cap rate is 5.8%.")], model="m")
        yield ResultMessage("success", 1, 1, False, 1, "s1")


@pytest.fixture
def client(tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "deal.xlsx").write_bytes(b"original")
    settings = Settings(tmp_path / "data", tmp_path / "skills", tmp_path / "models", tmp_path / "dist")
    FakeClient.made.clear()
    with TestClient(create_app(settings, client_factory=FakeClient), base_url="http://localhost") as c:
        yield c


def new_chat(client, **body):
    return client.post("/api/chats", json=body).json()["id"]


def wait_until(check):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.01)
    raise AssertionError("timed out")


def finish(client, chat):
    def done():
        body = client.get(f"/api/chats/{chat}").json()
        return None if body["running"] else body

    return wait_until(done)


def send(client, chat, text):
    assert client.post(f"/api/chats/{chat}/messages", json={"text": text}).status_code == 202


def pending(client, chat):
    """The first approval the agent is waiting for, read from a fresh stream."""
    runner_turn = client.app.state.runner.turn(chat)
    return wait_until(lambda: next((r for r, _ in runner_turn.permissions.values()), None))


def test_reply_is_saved_once(client):
    chat = new_chat(client)
    send(client, chat, "What is the cap rate?")
    messages = finish(client, chat)["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["blocks"] == [{"type": "text", "text": "The cap rate is 5.8%."}]


def test_stream_ends_and_idle_chat_says_so(client):
    chat = new_chat(client)
    body = client.get(f"/api/chats/{chat}/stream").text
    assert json.loads(body.removeprefix("data: ")) == {"type": "idle"}


def test_late_subscriber_gets_snapshot_then_changes():
    async def scenario():
        turn = agent.Turn("c", 1)
        turn.put({"type": "text", "text": "a"})
        events = turn.events()
        first = await anext(events)
        turn.put({"type": "text", "text": "b"})
        turn.close()
        return [first, *[e async for e in events]]

    events = asyncio.run(scenario())
    assert events[0]["blocks"] == [{"type": "text", "text": "a"}]
    assert events[1]["index"] == 1
    assert events[2] == {"type": "done"}


@pytest.mark.parametrize(("decision", "result"), [("allow", "models"), ("deny", "denied")])
def test_command_waits_for_the_analyst(client, decision, result):
    chat = new_chat(client)
    send(client, chat, "run it")
    request = pending(client, chat)
    assert request["input"] == {"command": "ls"}
    assert client.post(f"/api/chats/{chat}/messages", json={"text": "again"}).status_code == 409
    url = f"/api/chats/{chat}/permissions/{request['id']}"
    assert client.post(url, json={"decision": decision}).status_code == 204
    tool = finish(client, chat)["messages"][1]["blocks"][0]
    assert (tool["result"], tool["is_error"]) == (result, decision == "deny")


def test_allow_for_chat_is_remembered_for_that_chat_only(client):
    chat, other = new_chat(client), new_chat(client)
    send(client, chat, "run it")
    client.post(f"/api/chats/{chat}/permissions/{pending(client, chat)['id']}", json={"decision": "allow_chat"})
    finish(client, chat)
    send(client, chat, "run it again")
    assert finish(client, chat)["messages"][3]["blocks"][0]["result"] == "models"
    send(client, other, "run it")
    assert pending(client, other)


def test_allow_for_chat_does_not_cover_paths_outside(client):
    runner = client.app.state.runner
    runner._allowed["c"] = {"Read"}

    async def scenario():
        turn = agent.Turn("c", 1)
        context = ToolPermissionContext(blocked_path="/etc/hosts")
        task = asyncio.create_task(runner._ask(turn, "Read", {}, context))
        await asyncio.sleep(0)
        ((request, future),) = turn.permissions.values()
        future.set_result("deny")
        await task
        return request

    assert asyncio.run(scenario())["can_remember"] is False


def set_auto_allow(client, on):
    assert client.put("/api/settings", json={"auto_allow": on}).json() == {"auto_allow": on}


def last_result(client, chat):
    return finish(client, chat)["messages"][-1]["blocks"][0]["result"]


def test_auto_allow_is_off_until_turned_on(client):
    assert client.get("/api/settings").json() == {"auto_allow": False}
    assert client.put("/api/settings", json={"auto_allow": "yes"}).status_code == 422
    chat = new_chat(client)
    send(client, chat, "run it")
    assert pending(client, chat)


def test_auto_allow_runs_without_asking_until_turned_off(client):
    set_auto_allow(client, True)
    chat = new_chat(client)
    send(client, chat, "run it")
    assert last_result(client, chat) == "models"
    set_auto_allow(client, False)
    send(client, chat, "run it again")
    assert pending(client, chat)


def test_auto_allow_releases_waiting_requests_in_every_chat(client):
    chats = [new_chat(client), new_chat(client)]
    for chat in chats:
        send(client, chat, "run it")
        pending(client, chat)
    set_auto_allow(client, True)
    assert [last_result(client, chat) for chat in chats] == ["models", "models"]


def test_auto_allow_survives_a_restart(client, tmp_path):
    set_auto_allow(client, True)
    settings = Settings(tmp_path / "data", tmp_path / "skills", tmp_path / "models", tmp_path / "dist")
    with TestClient(create_app(settings, client_factory=FakeClient), base_url="http://localhost") as restarted:
        assert restarted.get("/api/settings").json() == {"auto_allow": True}


def test_auto_allow_covers_paths_outside_but_not_a_stopped_reply(client):
    set_auto_allow(client, True)
    runner = client.app.state.runner
    turn = agent.Turn("c", 1)
    context = ToolPermissionContext(blocked_path="/etc/hosts")
    assert isinstance(asyncio.run(runner._ask(turn, "Read", {}, context)), PermissionResultAllow)
    turn.stopped = True
    assert isinstance(asyncio.run(runner._ask(turn, "Read", {}, context)), PermissionResultDeny)


def test_stop_and_crash_are_shown(client):
    chat = new_chat(client)
    send(client, chat, "wait")
    wait_until(lambda: client.app.state.runner.turn(chat).client)
    assert client.post(f"/api/chats/{chat}/stop").status_code == 204
    assert finish(client, chat)["messages"][1]["blocks"] == [{"type": "error", "text": "Stopped."}]
    send(client, chat, "crash")
    # The fake has no session file, so the prompt carries the history and "crash" isn't sent alone.
    assert "Analyst: wait" in wait_until(lambda: FakeClient.made[1].prompt)


def test_crash_is_reported(client):
    chat = new_chat(client)
    send(client, chat, "crash")
    assert "boom" in finish(client, chat)["messages"][1]["blocks"][0]["text"]


def test_session_is_resumed_when_it_exists(client, monkeypatch):
    chat = new_chat(client)
    send(client, chat, "first")
    finish(client, chat)
    monkeypatch.setattr(agent, "get_session_info", lambda *_, **__: object())
    send(client, chat, "second")
    finish(client, chat)
    assert (FakeClient.made[1].options.resume, FakeClient.made[1].prompt) == ("s1", "second")
    # The SDK stops a reply at 1 MB per message by default, which a few photo pages of an OM exceed.
    assert FakeClient.made[0].options.max_buffer_size > 50 * 1024 * 1024


def test_skills_round_trip_and_apply_to_chat(client):
    body = {"name": "Check: T-12 & rents!", "description": 'Use for "T-12": checks', "instructions": "Do it\n---\nwell"}
    skill = client.post("/api/skills", json=body).json()
    assert skill["slug"] == "check-t-12-rents"
    assert (skill["description"], skill["instructions"]) == (body["description"], body["instructions"])
    assert client.post("/api/skills", json=body).status_code == 422

    chat = new_chat(client, skills=[skill["slug"]])
    send(client, chat, "hi")
    finish(client, chat)
    assert FakeClient.made[0].options.skills == ["desk:check-t-12-rents"]

    assert client.delete(f"/api/skills/{skill['slug']}").status_code == 204
    assert client.get(f"/api/chats/{chat}").json()["skills"] == []
    assert client.patch(f"/api/chats/{chat}", json={"skills": ["nope"]}).status_code == 422


def test_files_are_copied_uploaded_and_contained(client, tmp_path):
    chat = new_chat(client)
    upload = {"file": ("../../rent roll.csv", b"unit,rent")}
    assert client.post(f"/api/chats/{chat}/files", files=upload).json() == {"path": "input/rent roll.csv"}
    assert client.post(f"/api/chats/{chat}/files", files=upload).json() == {"path": "input/rent roll-2.csv"}
    paths = [f["path"] for f in client.get(f"/api/chats/{chat}/files").json()]
    assert paths == ["input/deal.xlsx", "input/rent roll-2.csv", "input/rent roll.csv"]
    response = client.get(f"/api/chats/{chat}/files/input/rent roll.csv")
    assert response.content == b"unit,rent"
    assert response.headers["content-disposition"].startswith("attachment")
    assert client.get(f"/api/chats/{chat}/files/..%2F..%2Fapp.db").status_code == 404

    client.delete(f"/api/chats/{chat}")
    assert client.get(f"/api/chats/{chat}").status_code == 404
    assert (tmp_path / "models" / "deal.xlsx").read_bytes() == b"original"


@pytest.mark.parametrize("folder", ["missing", "only a README"])
def test_app_works_without_an_excel_model(tmp_path, folder):
    models = tmp_path / "models"
    if folder != "missing":
        models.mkdir()
        (models / "README.md").write_text("Put models here")
    settings = Settings(tmp_path / "data", tmp_path / "skills", models, tmp_path / "dist")
    with TestClient(create_app(settings, client_factory=FakeClient), base_url="http://localhost") as c:
        chat = new_chat(c)
        assert c.get(f"/api/chats/{chat}/files").json() == []
        c.post("/api/excel/pairing", json={"workbook": "deal.xlsx"})
        assert c.get(f"/api/chats/{chat}").json()["workbook_asking"] is None


def test_other_sites_are_refused(client):
    assert client.get("/api/chats", headers={"origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/chats", headers={"host": "evil.example"}).status_code == 403
    assert client.get("/api/chats", headers={"origin": "http://localhost:5173"}).status_code == 200


def test_plan_sign_in_ignores_api_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("AGENT_AUTH", raising=False)
    assert load_settings(tmp_path).auth == "plan"
    assert "ANTHROPIC_API_KEY" not in os.environ
    monkeypatch.setenv("AGENT_AUTH", "api_key")
    with pytest.raises(SystemExit):
        load_settings(tmp_path)
