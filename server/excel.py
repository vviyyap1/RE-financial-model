"""Links an open Excel workbook to a chat.

The add-in panel in Excel holds one event stream open per link. The agent's tools
send a request down that stream, the panel carries it out in the workbook, and
posts the answer back. Excel does the calculating.
"""

import asyncio
import json
import re
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import PurePosixPath
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool

SERVER_NAME = "excel"
TIMEOUT = 120.0
PING_SECONDS = 15
MAX_CHANGES = 100

INSTRUCTIONS = """
The analyst can link a workbook that is open in Excel to this chat, from the add-in in Excel. A note at the top \
of their message says when one is linked. The mcp__excel__ tools then work in that open workbook, and the \
analyst sees each change as you make it.

- When a workbook is linked, "the model" means that workbook. Read and change it with the Excel tools. Files in \
the chat's folder are separate copies: don't edit one of those instead unless the analyst asks for a file.
- Find the labels around a cell before you write to it, and check that it is an input and not a formula.
- Excel recalculates after each write. Take results from Excel, not from your own arithmetic, and read the key \
outputs back before you report them.
- To test a scenario without leaving it in the model, use what_if.
- Changes are not saved to disk until the analyst saves the workbook. They can undo your changes with Undo in Excel.
- If a tool says no workbook is linked, tell the analyst how to connect it. Don't switch to a file quietly.
""".strip()


class ExcelError(Exception):
    """Something the agent should be told in plain words."""


class Link:
    def __init__(self, pane: str, workbook: str):
        self.pane = pane
        self.workbook = workbook
        self.queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self.waiting: dict[str, asyncio.Future[Any]] = {}
        self.changes: list[str] = []

    def close(self, event: dict[str, Any] | None = None) -> None:
        if event:
            self.queue.put_nowait(event)
        self.queue.put_nowait(None)
        for future in self.waiting.values():
            if not future.done():
                future.set_exception(ExcelError("The link to Excel dropped before this step finished. Check the cells."))


class ExcelLinks:
    """At most one open workbook per chat. A newer link takes over from an older one."""

    def __init__(self) -> None:
        self._links: dict[str, Link] = {}

    def workbook(self, chat_id: str) -> str | None:
        link = self._links.get(chat_id)
        return link.workbook if link else None

    async def connect(self, chat_id: str, pane: str, workbook: str) -> AsyncIterator[dict[str, Any]]:
        link = Link(pane, workbook)
        if old := self._links.get(chat_id):
            if old.pane == pane:  # The same panel reconnecting.
                link.changes = old.changes
                old.close()
            else:
                old.close({"type": "replaced", "workbook": workbook})
        self._links[chat_id] = link
        try:
            yield {"type": "linked"}
            while True:
                try:
                    event = await asyncio.wait_for(link.queue.get(), PING_SECONDS)
                except TimeoutError:
                    event = {"type": "ping"}
                if event is None:
                    return
                yield event
        finally:
            link.close()
            if self._links.get(chat_id) is link:
                del self._links[chat_id]

    def close(self, chat_id: str) -> None:
        if link := self._links.pop(chat_id, None):
            link.close({"type": "ended"})

    def close_all(self) -> None:
        for link in self._links.values():
            link.close()

    async def request(self, chat_id: str, action: str, args: dict[str, Any], timeout: float = TIMEOUT) -> Any:
        link = self._links.get(chat_id)
        if not link:
            raise ExcelError(
                "No workbook is linked to this chat right now. The analyst can open the workbook in Excel, choose Deal chat "
                "on the Home tab, and type the code it shows into this chat in the browser, under Connect Excel."
            )
        request_id = uuid.uuid4().hex
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        link.waiting[request_id] = future
        # The panel skips a request that it only gets to after the deadline.
        deadline = int((time.time() + timeout) * 1000)
        link.queue.put_nowait({"type": "request", "id": request_id, "action": action, "args": args, "deadline": deadline})
        try:
            return await asyncio.wait_for(future, timeout)
        except TimeoutError:
            raise ExcelError(
                "Excel didn't answer in time. It may be waiting on a dialog, or a cell may be open for editing. "
                "Read the cells before trying again: part of this step may have gone through."
            ) from None
        finally:
            link.waiting.pop(request_id, None)

    def answer(self, chat_id: str, request_id: str, result: Any, error: str | None) -> bool:
        link = self._links.get(chat_id)
        future = link.waiting.get(request_id) if link else None
        if not future or future.done():
            return False
        if error is None:
            future.set_result(result)
        else:
            future.set_exception(ExcelError(error))
        return True

    def add_changes(self, chat_id: str, pane: str, changes: list[str]) -> None:
        link = self._links.get(chat_id)
        if link and link.pane == pane:
            link.changes = (link.changes + changes)[-MAX_CHANGES:]

    async def note(self, chat_id: str) -> str:
        """What the agent should know about the open workbook before it reads the analyst's message."""
        link = self._links.get(chat_id)
        if not link:
            return ""
        lines = [f"Linked workbook, open in Excel now: {link.workbook}"]
        try:
            lines.append(f"The analyst has selected {await self.request(chat_id, 'selection', {}, timeout=3)}")
        except ExcelError:
            pass
        if link.changes:
            lines.append("Cells the analyst changed in Excel since their last message:")
            lines += [f"- {change}" for change in link.changes]
            link.changes = []
        return "<excel>\n" + "\n".join(lines) + "\n</excel>"


def same_workbook(a: str, b: str) -> bool:
    """Whether two file names are the same workbook. Browsers and Finder number their copies."""

    def key(name: str) -> str:
        path = PurePosixPath(name.replace("\\", "/"))
        stem = re.sub(r"( \(\d+\)| copy( \d+)?)$", "", path.stem.strip(), flags=re.IGNORECASE)
        return re.sub(r"[\W_]+", " ", stem).strip().lower()

    return key(a) == key(b)


ADDRESS = {
    "type": "string",
    "description": "Sheet and cells, such as Summary!D5 or 'Detail Expenses'!B4:F20",
}


def _schema(required: list[str], **properties: Any) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


TOOLS: list[tuple[str, str, dict[str, Any]]] = [
    (
        "overview",
        "List the sheets of the linked workbook with their used ranges, plus named ranges, what the analyst has "
        "selected, and whether Excel recalculates automatically. Start here.",
        _schema([]),
    ),
    (
        "read",
        "Read cells from the linked workbook. Gives each non-empty cell's value, how it is displayed, and its "
        "formula. Large ranges come in parts.",
        _schema(["address"], address=ADDRESS),
    ),
    (
        "find",
        "Find text, such as a label, in the linked workbook. Gives the matching cells.",
        _schema(
            ["text"],
            text={"type": "string", "minLength": 1},
            sheet={"type": "string", "description": "Look in this sheet only"},
        ),
    ),
    (
        "write",
        "Write values or formulas into the linked workbook, then read them back after Excel recalculates. All the "
        "writes in one call are checked first and undo as one step. Refuses to put a fixed value over a formula "
        "unless replace_formulas is true.",
        _schema(
            ["writes"],
            writes={
                "type": "array",
                "minItems": 1,
                "items": _schema(
                    ["address", "cells"],
                    address=ADDRESS,
                    cells={
                        "type": "array",
                        "items": {"type": "array", "items": {"type": ["string", "number", "boolean", "null"]}},
                        "description": "Rows of cells, the same shape as the address. A string that starts with = is a "
                        "formula. null leaves a cell as it is, and an empty string clears it. Write 5% as 0.05.",
                    },
                    number_format={"type": "string", "description": "Excel number format, such as 0.00% or #,##0"},
                ),
            },
            also_read={"type": "array", "items": ADDRESS, "description": "Outputs to read after recalculating"},
            replace_formulas={"type": "boolean", "description": "Allow fixed values to replace formulas"},
            create_sheets={"type": "boolean", "description": "Add any sheet in the addresses that doesn't exist"},
        ),
    ),
    (
        "what_if",
        "Try sets of inputs in the linked workbook, read the outputs Excel calculates for each, then put the "
        "original inputs back. Use it for scenarios and sensitivities.",
        _schema(
            ["cases", "outputs"],
            cases={
                "type": "array",
                "minItems": 1,
                "maxItems": 50,
                "items": {
                    "type": "array",
                    "minItems": 1,
                    "items": _schema(
                        ["address", "value"],
                        address={"type": "string", "description": "One cell, such as Summary!D5"},
                        value={"type": ["string", "number", "boolean"]},
                    ),
                },
                "description": "Each case is a list of input cells and the values to try together",
            },
            outputs={"type": "array", "minItems": 1, "items": ADDRESS},
        ),
    ),
    (
        "check_errors",
        "Recalculate the whole linked workbook and list the formula cells that show an error, such as #NUM! or #REF!.",
        _schema([]),
    ),
]


def excel_server(links: ExcelLinks, chat_id: str) -> Any:
    """The agent's Excel tools for one chat."""

    def make(name: str, description: str, schema: dict[str, Any]) -> Any:
        @tool(name, description, schema)
        async def run(args: dict[str, Any]) -> dict[str, Any]:
            try:
                result = await links.request(chat_id, name, args)
            except ExcelError as error:
                return {"content": [{"type": "text", "text": str(error)}], "is_error": True}
            text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
            return {"content": [{"type": "text", "text": text}]}

        return run

    return create_sdk_mcp_server(SERVER_NAME, tools=[make(*spec) for spec in TOOLS])
