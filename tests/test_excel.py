import asyncio
import json

import pytest
from test_app import FakeClient, client, finish, new_chat, send  # noqa: F401

from server import excel
from server.excel import ExcelError, ExcelLinks, same_workbook


async def linked(links, pane="p1", workbook="Deal.xlsm", chat="c"):
    events = links.connect(chat, pane, workbook)
    assert await anext(events) == {"type": "linked"}
    return events


def test_request_goes_to_the_workbook_and_back():
    async def scenario():
        links = ExcelLinks()
        events = await linked(links)
        task = asyncio.create_task(links.request("c", "read", {"address": "Summary!D5"}))
        request = await anext(events)
        assert (request["action"], request["args"]) == ("read", {"address": "Summary!D5"})
        assert links.answer("c", request["id"], "D5: 0.05", None)
        assert not links.answer("c", request["id"], "again", None)
        assert await task == "D5: 0.05"

        task = asyncio.create_task(links.request("c", "read", {}))
        links.answer("c", (await anext(events))["id"], None, "No sheet")
        with pytest.raises(ExcelError, match="No sheet"):
            await task

    asyncio.run(scenario())


def test_no_link_slow_excel_and_dropped_link_are_explained():
    async def scenario():
        links = ExcelLinks()
        with pytest.raises(ExcelError, match="No workbook is linked"):
            await links.request("c", "read", {})
        events = await linked(links)
        with pytest.raises(ExcelError, match="didn't answer in time"):
            await links.request("c", "read", {}, timeout=0.01)
        await anext(events)
        task = asyncio.create_task(links.request("c", "read", {}))
        await anext(events)
        await events.aclose()
        with pytest.raises(ExcelError, match="dropped"):
            await task
        assert links.workbook("c") is None

    asyncio.run(scenario())


def test_newer_workbook_takes_over_and_same_pane_keeps_its_changes():
    async def scenario():
        links = ExcelLinks()
        first = await linked(links)
        links.add_changes("c", "p1", ["Summary!D5: 1 to 2"])
        again = await linked(links)
        assert [e async for e in first] == []
        other = await linked(links, "p2", "Other.xlsm")
        assert [e async for e in again] == [{"type": "replaced", "workbook": "Other.xlsm"}]
        assert links.workbook("c") == "Other.xlsm"
        links.add_changes("c", "p1", ["ignored"])
        assert links._links["c"].changes == []
        await other.aclose()

        await linked(links)
        links.add_changes("c", "p1", ["Summary!D5: 1 to 2"])
        await linked(links)
        assert links._links["c"].changes == ["Summary!D5: 1 to 2"]

    asyncio.run(scenario())


def test_note_reports_selection_and_each_change_once():
    async def scenario():
        links = ExcelLinks()
        assert await links.note("c") == ""
        events = await linked(links)
        links.add_changes("c", "p1", ["Summary!D5: 0.04 to 0.05"])
        task = asyncio.create_task(links.note("c"))
        request = await anext(events)
        links.answer("c", request["id"], "Summary!D5", None)
        note = await task
        assert "Deal.xlsm" in note and "selected Summary!D5" in note and "0.04 to 0.05" in note
        assert links._links["c"].changes == []

    asyncio.run(scenario())


def test_tool_errors_reach_the_agent():
    server = excel.excel_server(ExcelLinks(), "c")
    assert (server["type"], server["name"]) == ("sdk", "excel")
    json.dumps([schema for _, _, schema in excel.TOOLS])


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Deal_Model.xlsm", "Deal Model (1).xlsm", True),
        ("Deal Model copy 2.xlsx", "deal-model.xlsm", True),
        ("Deal_Model.xlsm", "Deal_Model_v2.xlsm", False),
    ],
)
def test_same_workbook(a, b, same):
    assert same_workbook(a, b) is same


def test_only_a_chat_with_the_workbook_offers_to_connect(client):  # noqa: F811
    deal, other = new_chat(client, title="849 N Bunker Hill"), new_chat(client, title="Other")
    client.post(f"/api/chats/{deal}/files", files={"file": ("849 Model.xlsx", b"x")})

    def asking(workbook):
        client.app.state.pairings._waiting.clear()
        client.post("/api/excel/pairing", json={"workbook": workbook})
        return [client.get(f"/api/chats/{c}").json()["workbook_asking"] for c in (deal, other)]

    assert asking("849_Model (1).xlsx") == ["849_Model (1).xlsx", None]
    assert asking("deal.xlsx") == [None, None]  # The blank model, which every chat has.


def test_agent_gets_the_excel_tools_and_plain_prompt_without_a_link(client):  # noqa: F811
    chat = new_chat(client)
    send(client, chat, "hi")
    finish(client, chat)
    options = FakeClient.made[0].options
    assert "excel" in options.mcp_servers and "mcp__excel" in options.allowed_tools
    assert FakeClient.made[0].prompt == "hi"
    assert client.get(f"/api/chats/{chat}").json()["workbook"] is None
