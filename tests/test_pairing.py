import asyncio

import pytest
from fastapi.testclient import TestClient
from test_app import client, finish, new_chat, send  # noqa: F401

from server import pairing as pairing_module
from server.config import EXCEL_PORT
from server.pairing import HEADER, MAX_WAITING, MAX_WRONG, PairingError, Pairings, until_ended


@pytest.fixture
def panel(client):  # noqa: F811
    """The same app, reached on the add-in's port."""
    return TestClient(client.app, base_url=f"https://localhost:{EXCEL_PORT}")


def ask(panel, workbook="Deal.xlsm", **body):
    asked = panel.post("/api/excel/pairing", json={"workbook": workbook, **body}).json()
    return asked["code"], {HEADER: asked["secret"]}


def connect(client, code, chat, **body):  # noqa: F811
    return client.post("/api/excel/connect", json={"code": code, "chat_id": chat, **body})


def state(panel, key):
    return panel.get("/api/excel/pairing", headers=key).json()


def test_nothing_is_open_until_the_code_is_typed(client, panel):  # noqa: F811
    chat = new_chat(client)
    code, key = ask(panel)
    assert len(code) == 7 and code[4] == "-"
    for headers in ({}, key, {HEADER: "guess"}):
        for method, path in [
            ("GET", "/api/chats"),
            ("GET", f"/api/chats/{chat}"),
            ("POST", f"/api/chats/{chat}/messages"),
            ("GET", f"/api/chats/{chat}/stream"),
            ("GET", f"/api/chats/{chat}/excel?pane=p"),
            ("POST", f"/api/chats/{chat}/excel/changes"),
            ("PUT", "/api/settings"),
            ("GET", "/api/skills"),
            ("POST", "/api/excel/connect"),
            ("DELETE", f"/api/chats/{chat}"),
        ]:
            assert panel.request(method, path, headers=headers).status_code == 401, (method, path)
    assert state(panel, key) == {"status": "waiting"}
    assert client.get(f"/api/chats/{chat}").json()["workbook"] is None

    assert connect(client, code.lower().replace("-", " "), chat).status_code == 200
    assert state(panel, key)["chat"]["id"] == chat
    assert panel.get(f"/api/chats/{chat}", headers=key).status_code == 200
    assert client.get(f"/api/chats/{chat}").json()["workbook"] == "Deal.xlsm"
    assert connect(client, code, chat).status_code == 422  # A code works once.


def test_link_needs_the_secret_on_the_browsers_port_too(client):  # noqa: F811
    chat = new_chat(client)
    assert client.get(f"/api/chats/{chat}/excel?pane=p").status_code == 401
    assert client.post(f"/api/chats/{chat}/excel/changes", json={"pane": "p", "changes": []}).status_code == 401
    assert client.post(f"/api/chats/{chat}/excel/answers/x", json={}).status_code == 401


def test_connected_panel_stays_in_its_own_chat(client, panel):  # noqa: F811
    chat, other = new_chat(client), new_chat(client)
    code, key = ask(panel)
    connect(client, code, chat)
    for method, path in [
        ("GET", "/api/chats"),
        ("GET", f"/api/chats/{other}"),
        ("POST", f"/api/chats/{other}/messages"),
        ("GET", f"/api/chats/{chat}/../{other}"),
        ("DELETE", f"/api/chats/{chat}"),
        ("POST", f"/api/chats/{chat}/finder"),
        ("POST", "/api/excel/connect"),
        ("POST", "/api/skills"),
    ]:
        assert panel.request(method, path, headers=key).status_code == 403, (method, path)
        # The secret keeps its limits on the browser's port.
        assert client.request(method, path, headers=key).status_code == 403, (method, path)
    send_url = f"/api/chats/{chat}/messages"
    assert panel.post(send_url, json={"text": "hi"}, headers=key).status_code == 202
    finish(client, chat)


def test_claiming_another_port_does_not_help(client, panel):  # noqa: F811
    headers = {"host": "localhost:8010", "x-forwarded-port": "8010", "x-forwarded-proto": "http"}
    assert panel.get("/api/chats", headers=headers).status_code == 401


@pytest.mark.parametrize("how", ["disconnect", "delete", "replace", "restart"])
def test_connection_ends(client, panel, how):  # noqa: F811
    chat = new_chat(client)
    code, key = ask(panel)
    connect(client, code, chat)
    if how == "disconnect":
        client.delete(f"/api/chats/{chat}/excel/connection")
    elif how == "delete":
        client.delete(f"/api/chats/{chat}")
    elif how == "replace":
        connect(client, ask(panel, "Other.xlsm")[0], chat)
    else:
        client.app.state.pairings.__init__()
    assert panel.get(f"/api/chats/{chat}", headers=key).status_code == 401
    if how == "restart":
        assert panel.get("/api/excel/pairing", headers=key).status_code == 401
    else:
        assert state(panel, key)["status"] == "ended"
    if how == "replace":
        assert client.get(f"/api/chats/{chat}").json()["workbook"] == "Other.xlsm"


def test_moving_to_another_chat_is_confirmed(client, panel):  # noqa: F811
    first, second = new_chat(client, title="849 N Bunker Hill"), new_chat(client, title="Other deal")
    code, key = ask(panel, last_chat=first)
    assert client.get(f"/api/chats/{first}").json()["workbook_asking"] == "Deal.xlsm"
    refused = connect(client, code, second)
    assert refused.status_code == 409 and "849 N Bunker Hill" in refused.json()["detail"]
    assert state(panel, key) == {"status": "waiting"}
    assert connect(client, code, second, move=True).status_code == 200


def test_code_without_a_chat_starts_one_named_after_the_workbook(client, panel):  # noqa: F811
    code, _ = ask(panel, "12_Main_St Model.xlsm")
    chat = connect(client, code, None).json()
    assert chat["title"] == "12 Main St Model"
    assert client.get(f"/api/chats/{chat['id']}/files").json()  # It has its folder.


def test_wrong_and_old_codes(monkeypatch):
    pairings = Pairings()
    waiting = pairings.request("Deal.xlsm")
    for _ in range(MAX_WRONG - 1):
        with pytest.raises(PairingError, match="isn't right"):
            pairings.find("AAAA-AA")
    with pytest.raises(PairingError, match="Too many"):
        pairings.find("AAAA-AA")
    assert pairings.by_secret(waiting.secret) is None

    monkeypatch.setattr(pairing_module, "CODE_SECONDS", -1)
    old = pairings.request("Deal.xlsm")
    with pytest.raises(PairingError):
        pairings.find(old.code)
    monkeypatch.setattr(pairing_module, "CODE_SECONDS", 300)
    for _ in range(MAX_WAITING + 5):
        pairings.request("Deal.xlsm")
    assert len(pairings._waiting) == MAX_WAITING == len(pairings._by_secret)


def test_chat_stops_offering_once_the_panel_is_gone(monkeypatch):
    pairings = Pairings()
    old = pairings.request("Deal.xlsm", suggested={"c"})
    assert pairings.asking("c") == "Deal.xlsm"
    monkeypatch.setattr(pairing_module, "ON_SCREEN_SECONDS", 0)
    assert pairings.asking("c") is None  # Closed, with its code still valid.
    monkeypatch.setattr(pairing_module, "ON_SCREEN_SECONDS", 10)
    pairings.request("Deal.xlsm", suggested={"c"})
    pairings.approve(old, "c")
    assert pairings.asking("c") is None


def test_running_reply_stops_reaching_a_disconnected_panel():
    async def scenario():
        queue: asyncio.Queue = asyncio.Queue()
        closed = []

        async def source():
            try:
                while True:
                    yield await queue.get()
            finally:
                closed.append(True)

        ended, events, got = asyncio.Event(), source(), []

        async def read():
            async for event in until_ended(events, ended):
                got.append(event)
            await events.aclose()

        task = asyncio.create_task(read())
        queue.put_nowait("a")
        await asyncio.sleep(0.01)
        ended.set()
        await asyncio.wait_for(task, 1)
        queue.put_nowait("b")
        assert (got, closed) == (["a"], [True])

    asyncio.run(scenario())
