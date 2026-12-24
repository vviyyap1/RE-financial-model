"""Runs the deal agent on the Claude Agent SDK and streams its work to the browser.

A turn runs in the background and belongs to the server, so closing or reloading
the page doesn't stop it. Browsers subscribe: each gets a snapshot, then changes.
"""

import asyncio
import json
import logging
import os
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import claude_agent_sdk
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    StreamEvent,
    TextBlock,
    ToolPermissionContext,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    get_session_info,
)

from . import excel
from .config import Settings
from .skills import PLUGIN_NAME, SkillLibrary
from .store import Store
from .workspace import Workspaces

log = logging.getLogger(__name__)

TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash", "WebSearch", "WebFetch", "Skill"]
MAX_MESSAGE_BYTES = 100 * 1024 * 1024
MAX_RESULT_CHARS = 20_000

INSTRUCTIONS = """
You are the main agent in a workspace for real estate financial analysts. You help them underwrite \
and process deals: reading offering memos, rent rolls and operating statements, building and checking \
financial models, and explaining what drives returns.

The current folder belongs to this chat. The analyst sees its files in a panel beside the chat, and can add \
files at any time.

- `input/` has what the analyst provided, and a copy of the firm's Excel models. Leave these files unchanged. \
To edit a model, save the result as a new file in `output/`.
- `output/` is for finished files you make for the analyst. Put nothing else there, and nothing in the folder \
above it.
- `work/` is for your scripts and scratch files.
- Older messages may mention `uploads/` and `models/`. Those files are now in `input/`, and results you saved \
before are in `output/`. If two had the same name, one is in a subfolder such as `input/from-models/`.

- Python with openpyxl is available as `python`. openpyxl does not recalculate formulas, so a value it \
reads after an edit is stale until the file is opened in Excel. Work out the number yourself if you need it, \
and say when a saved file still has to be recalculated.
- Keep formulas live when you edit a model. Don't replace them with fixed values.
- State where each input came from. Mark an assumption as an assumption, and never fill a gap in the deal \
documents with a made-up number.
- Check that totals tie, such as sources to uses, before you report returns.
- Your reader is an analyst, not a programmer. Lead with the answer, and use tables for figures.
""".strip()


def _result_text(content: str | list[dict[str, Any]] | None) -> str:
    if isinstance(content, list):
        content = "\n".join(c.get("text", f"[{c.get('type', 'content')}]") for c in content)
    text = content or ""
    return text if len(text) <= MAX_RESULT_CHARS else text[:MAX_RESULT_CHARS] + "\n… (shortened)"


class Turn:
    """One reply in progress: its blocks so far, and any approvals it is waiting for."""

    def __init__(self, chat_id: str, message_id: int):
        self.chat_id = chat_id
        self.message_id = message_id
        self.blocks: list[dict[str, Any]] = []
        self.permissions: dict[str, tuple[dict[str, Any], asyncio.Future[str]]] = {}
        self.client: ClaudeSDKClient | None = None
        self.task: asyncio.Task[None] | None = None
        self.stopped = False
        self.finished = False
        self._streaming: list[int] = []  # Text blocks streamed but not yet confirmed.
        self._subscribers: set[asyncio.Queue[dict[str, Any] | None]] = set()

    def send(self, event: dict[str, Any]) -> None:
        for queue in self._subscribers:
            queue.put_nowait(event)

    def close(self) -> None:
        self.finished = True
        self.send({"type": "done"})
        for queue in self._subscribers:
            queue.put_nowait(None)

    async def events(self) -> AsyncIterator[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        # No await between the snapshot and subscribing, so nothing is missed.
        snapshot = {
            "type": "snapshot",
            "message_id": self.message_id,
            "blocks": json.loads(json.dumps(self.blocks)),
            "permissions": [request for request, _ in self.permissions.values()],
        }
        if self.finished:
            yield snapshot
            yield {"type": "done"}
            return
        self._subscribers.add(queue)
        try:
            yield snapshot
            while (event := await queue.get()) is not None:
                yield event
        finally:
            self._subscribers.discard(queue)

    def put(self, block: dict[str, Any], index: int | None = None) -> None:
        if index is None:
            index = len(self.blocks)
            self.blocks.append(block)
        else:
            self.blocks[index] = block
        self.send({"type": "block", "index": index, "block": dict(block)})

    def handle(self, message: Any) -> bool:
        """Apply one SDK message. Returns True when the result is worth saving."""
        if getattr(message, "parent_tool_use_id", None):
            return False
        if isinstance(message, StreamEvent):
            self._handle_stream(message.event)
            return False
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    kind = "error" if message.error else "text"
                    index = self._streaming.pop(0) if self._streaming else None
                    self.put({"type": kind, "text": block.text}, index)
                elif isinstance(block, ToolUseBlock):
                    self.put(
                        {
                            "type": "tool",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input,
                            "result": None,
                            "is_error": False,
                        }
                    )
            return True
        if isinstance(message, UserMessage) and isinstance(message.content, list):
            results = {b.tool_use_id: b for b in message.content if isinstance(b, ToolResultBlock)}
            for index, block in enumerate(self.blocks):
                if block["type"] == "tool" and block["id"] in results:
                    result = results[block["id"]]
                    self.put(
                        {**block, "result": _result_text(result.content), "is_error": bool(result.is_error)}, index
                    )
            return bool(results)
        return False

    def _handle_stream(self, event: dict[str, Any]) -> None:
        if event.get("type") == "message_start":
            self._streaming.clear()
        elif event.get("type") == "content_block_start" and event["content_block"]["type"] == "text":
            self._streaming.append(len(self.blocks))
            self.put({"type": "text", "text": ""})
        elif event.get("type") == "content_block_delta" and event["delta"]["type"] == "text_delta" and self._streaming:
            index = self._streaming[-1]
            self.blocks[index]["text"] += event["delta"]["text"]
            self.send({"type": "delta", "index": index, "text": event["delta"]["text"]})


class AgentRunner:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        skills: SkillLibrary,
        workspaces: Workspaces,
        links: excel.ExcelLinks,
        client_factory: Any = ClaudeSDKClient,
    ):
        self._settings = settings
        self._store = store
        self._skills = skills
        self._workspaces = workspaces
        self._links = links
        self._client_factory = client_factory
        self._turns: dict[str, Turn] = {}
        # Tools the analyst allowed for the rest of a chat. Forgotten on restart.
        self._allowed: dict[str, set[str]] = {}

    def turn(self, chat_id: str) -> Turn | None:
        return self._turns.get(chat_id)

    def start(self, chat: dict[str, Any], text: str) -> Turn:
        if chat["id"] in self._turns:
            raise RuntimeError("The agent is still working on the last message.")
        history = self._store.list_messages(chat["id"])
        self._store.add_message(chat["id"], "user", [{"type": "text", "text": text}])
        turn = Turn(chat["id"], self._store.add_message(chat["id"], "assistant", []))
        self._turns[chat["id"]] = turn
        turn.task = asyncio.create_task(self._run(turn, chat, text, history))
        return turn

    async def stop(self, chat_id: str) -> None:
        turn = self._turns.get(chat_id)
        if not turn or not turn.task:
            return
        turn.stopped = True
        for request_id in list(turn.permissions):
            self.answer_permission(chat_id, request_id, "deny")
        if turn.client:
            try:
                await asyncio.wait_for(turn.client.interrupt(), timeout=5)
                await asyncio.wait({turn.task}, timeout=5)
            except Exception:
                log.warning("Interrupt failed, cancelling instead", exc_info=True)
        if not turn.task.done():
            turn.task.cancel()
        await asyncio.wait({turn.task})

    async def shutdown(self) -> None:
        await asyncio.gather(*(self.stop(chat_id) for chat_id in list(self._turns)))

    def forget(self, chat_id: str) -> None:
        self._allowed.pop(chat_id, None)

    @property
    def auto_allow(self) -> bool:
        return self._store.get_setting("auto_allow", False)

    def set_auto_allow(self, on: bool) -> None:
        """Allow every request without asking, including any that are waiting now."""
        self._store.set_setting("auto_allow", on)
        if on:
            for turn in self._turns.values():
                for request_id in turn.permissions:
                    self.answer_permission(turn.chat_id, request_id, "allow")

    def answer_permission(self, chat_id: str, request_id: str, decision: str) -> bool:
        turn = self._turns.get(chat_id)
        if not turn or request_id not in turn.permissions:
            return False
        _, future = turn.permissions[request_id]
        if not future.done():
            future.set_result(decision)
        return True

    def _options(self, turn: Turn, chat: dict[str, Any], workspace: Path, resume: str | None) -> ClaudeAgentOptions:
        async def can_use_tool(name: str, tool_input: dict[str, Any], context: ToolPermissionContext) -> Any:
            return await self._ask(turn, name, tool_input, context)

        enabled = [s for s in chat["skills"] if self._skills.exists(s)]
        append = f"{INSTRUCTIONS}\n\n{excel.INSTRUCTIONS}"
        if enabled:
            append += "\n\nThe analyst turned on these skills for this chat. Use each one when its task comes up: "
            append += ", ".join(f"{PLUGIN_NAME}:{s}" for s in enabled) + "."
            append += (
                "\nA skill may be written for another setup. Here, keep scripts and working copies in `work/` and "
                "finished files in `output/`, whatever folders it names. Its own files are read-only: copy one "
                "before you change it. If it needs a program that isn't installed, say so and use its fallback. "
                "Don't install software unless the analyst asks for it."
            )
        # Reading a skill's own files is fine. Changing them, or running one, still asks.
        readable = [f"Read(/{self._skills.folder(s).resolve()}/**)" for s in enabled]
        return ClaudeAgentOptions(
            cwd=workspace,
            model=self._settings.model,
            effort=self._settings.effort,  # type: ignore[arg-type]
            system_prompt={"type": "preset", "preset": "claude_code", "append": append},
            tools=TOOLS,
            # Edits inside the chat's folder go ahead. Commands, web pages and
            # anything outside the folder ask the analyst through can_use_tool,
            # unless Auto-allow is on.
            # The analyst chose to link the workbook, and can undo a change in Excel.
            allowed_tools=["WebSearch", f"mcp__{excel.SERVER_NAME}", *readable],
            permission_mode="acceptEdits",
            can_use_tool=can_use_tool,
            # Leave out the personal and project Claude Code settings on this computer.
            setting_sources=[],
            # Otherwise commands written into a skill could run as it loads, without asking.
            settings=json.dumps({"disableSkillShellExecution": True}),
            strict_mcp_config=True,
            mcp_servers={excel.SERVER_NAME: excel.excel_server(self._links, turn.chat_id)},
            plugins=[{"type": "local", "path": str(self._skills.root.resolve())}],
            skills=[f"{PLUGIN_NAME}:{s}" for s in enabled],
            include_partial_messages=True,
            # Pages of a PDF arrive as pictures in one message, well over the SDK's usual 1 MB.
            max_buffer_size=MAX_MESSAGE_BYTES,
            resume=resume,
            # Puts this app's Python, which has openpyxl, first for the agent.
            env={"PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"},
        )

    async def _ask(self, turn: Turn, name: str, tool_input: dict[str, Any], context: ToolPermissionContext) -> Any:
        if turn.stopped:
            return PermissionResultDeny(message="The analyst stopped this reply.", interrupt=True)
        if self.auto_allow:
            return PermissionResultAllow()
        allowed = self._allowed.setdefault(turn.chat_id, set())
        # "Allow for this chat" never covers a path outside the chat's folder.
        if name in allowed and not context.blocked_path:
            return PermissionResultAllow()
        request = {
            "id": uuid.uuid4().hex,
            "tool": name,
            "input": tool_input,
            "reason": context.decision_reason,
            "can_remember": not context.blocked_path,
        }
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        turn.permissions[request["id"]] = (request, future)
        turn.send({"type": "permission", "request": request})
        try:
            decision = await future
        finally:
            turn.permissions.pop(request["id"], None)
            turn.send({"type": "permission_done", "id": request["id"]})
        if decision == "deny" or turn.stopped:
            return PermissionResultDeny(message="The analyst said no to this step.", interrupt=turn.stopped)
        if decision == "allow_chat" and request["can_remember"]:
            allowed.add(name)
        return PermissionResultAllow()

    def _session_to_resume(self, chat: dict[str, Any], workspace: Path) -> str | None:
        session_id = chat["session_id"]
        # Claude Code deletes old session files, after 30 days by default.
        if session_id and get_session_info(session_id, directory=str(workspace)):
            return session_id
        return None

    async def _run(self, turn: Turn, chat: dict[str, Any], text: str, history: list[dict[str, Any]]) -> None:
        try:
            workspace = self._workspaces.path(chat["id"])
            resume = self._session_to_resume(chat, workspace)
            prompt = text if resume or not history else _with_history(text, history)
            if note := await self._links.note(chat["id"]):
                prompt = f"{note}\n\n{prompt}"
            async with self._client_factory(self._options(turn, chat, workspace, resume)) as client:
                turn.client = client
                if turn.stopped:
                    return
                await client.query(prompt)
                async for message in client.receive_response():
                    if turn.handle(message):
                        self._store.update_message(turn.message_id, turn.blocks)
                    if isinstance(message, ResultMessage):
                        self._store.set_session(chat["id"], message.session_id)
                        shown = any(b["type"] == "error" for b in turn.blocks)
                        if message.is_error and not turn.stopped and not shown:
                            detail = message.result or "; ".join(message.errors or []) or message.subtype
                            turn.put({"type": "error", "text": detail})
        except asyncio.CancelledError:
            turn.stopped = True
        except Exception as error:
            log.exception("The agent failed in chat %s", chat["id"])
            if not turn.stopped:
                turn.put({"type": "error", "text": f"The agent could not finish: {error}"})
        finally:
            turn.client = None
            if turn.stopped:
                turn.put({"type": "error", "text": "Stopped."})
            self._store.update_message(turn.message_id, turn.blocks)
            self._turns.pop(chat["id"], None)
            turn.close()


def _with_history(text: str, history: list[dict[str, Any]]) -> str:
    """Rebuild the conversation when its session file is gone."""
    lines = [
        f"{'Analyst' if m['role'] == 'user' else 'You'}: {b['text']}"
        for m in history
        for b in m["blocks"]
        if b["type"] == "text" and b["text"]
    ]
    return (
        "Earlier messages in this chat, for context:\n\n"
        + "\n\n".join(lines)
        + f"\n\nThe analyst's new message:\n\n{text}"
    )


def cli_path() -> str:
    """The Claude Code program that comes with the SDK, or the one on PATH."""
    bundled = Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude"
    return str(bundled) if bundled.exists() else "claude"


async def auth_status(settings: Settings) -> dict[str, Any]:
    if settings.auth == "api_key":
        return {"mode": "api_key", "ready": True}
    login = f"'{cli_path()}' auth login"
    try:
        process = await asyncio.create_subprocess_exec(
            cli_path(), "auth", "status", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
        output, _ = await asyncio.wait_for(process.communicate(), timeout=20)
        ready = bool(json.loads(output).get("loggedIn"))
    except (OSError, TimeoutError, ValueError):
        ready = False
    return {"mode": "plan", "ready": ready, "login_command": None if ready else login}
