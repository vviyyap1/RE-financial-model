"""Lets the Excel add-in into one chat, once the analyst has typed its code in the browser.

The panel in Excel asks for a code and shows it. The analyst types the code into a chat
in the browser, which connects that workbook to that chat. The panel also gets a long
secret that it never shows, and sends it with every request. The secret does nothing
until the code is typed.

Everything is in memory, so connections end when the app stops. This connects a workbook
to a chat. It is not a sign-in for people.
"""

import asyncio
import re
import secrets
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

HEADER = "x-excel-session"
CODE_SECONDS = 300
ON_SCREEN_SECONDS = 10  # The panel checks in every 2 seconds while it shows a code.
MAX_WRONG = 5
MAX_WAITING = 20
MAX_ENDED = 100
LETTERS = "BCDFGHJKMNPQRSTVWXZ"  # No vowels, so no words, and no L, which looks like I.

# What a connected panel may do in its own chat. Everything else is refused.
_PANEL_MAY = [
    ("GET", r""),
    ("PATCH", r""),
    ("POST", r"/messages"),
    ("GET", r"/stream"),
    ("POST", r"/stop"),
    ("POST", r"/permissions/[^/]+"),
    ("POST", r"/files"),
    ("GET", r"/excel"),
    ("DELETE", r"/excel/connection"),
    ("POST", r"/excel/answers/[^/]+"),
    ("POST", r"/excel/changes"),
]
_PANEL_MAY_ANYWHERE = {("GET", "/api/skills"), ("GET", "/api/settings"), ("PUT", "/api/settings")}
# Open to a panel that isn't connected yet.
_OPEN = {("POST", "/api/excel/pairing"), ("GET", "/api/excel/pairing")}
# Only the add-in uses these, so they need a connected panel whichever address they arrive on.
_LINK = re.compile(r"/api/chats/[^/]+/excel(/answers/[^/]+|/changes)?")


class PairingError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


@dataclass(eq=False)
class Pairing:
    workbook: str
    last_chat: str | None = None  # The chat this workbook was connected to before.
    suggested: set[str] = field(default_factory=set)
    secret: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    code: str = ""
    expires: float = 0
    seen: float = field(default_factory=time.monotonic)
    chat_id: str | None = None
    ended: asyncio.Event = field(default_factory=asyncio.Event)
    reason: str | None = None


class Pairings:
    def __init__(self) -> None:
        self._waiting: dict[str, Pairing] = {}  # By code.
        self._connected: dict[str, Pairing] = {}  # By chat: one workbook each.
        self._by_secret: dict[str, Pairing] = {}
        self._ended: list[Pairing] = []  # Kept a while, so the panel can say why.
        self._wrong = 0

    def _forget_code(self, pairing: Pairing) -> None:
        self._waiting.pop(pairing.code, None)
        self._by_secret.pop(pairing.secret, None)

    def _sweep(self) -> None:
        now = time.monotonic()
        for pairing in [p for p in self._waiting.values() if p.expires <= now]:
            self._forget_code(pairing)

    def request(self, workbook: str, last_chat: str | None = None, suggested: set[str] | None = None) -> Pairing:
        self._sweep()
        while len(self._waiting) >= MAX_WAITING:
            self._forget_code(next(iter(self._waiting.values())))
        pairing = Pairing(workbook, last_chat, suggested or set(), expires=time.monotonic() + CODE_SECONDS)
        while not pairing.code or pairing.code in self._waiting:
            pairing.code = "".join(secrets.choice(LETTERS) for _ in range(6))
        self._waiting[pairing.code] = self._by_secret[pairing.secret] = pairing
        return pairing

    def by_secret(self, secret: str | None) -> Pairing | None:
        self._sweep()
        pairing = self._by_secret.get(secret) if secret else None
        if pairing:
            pairing.seen = time.monotonic()
        return pairing

    def connected(self, chat_id: str) -> Pairing | None:
        return self._connected.get(chat_id)

    def asking(self, chat_id: str) -> str | None:
        """A workbook that shows its code in Excel now, and probably belongs to this chat."""
        self._sweep()
        if chat_id in self._connected:
            return None
        recent = time.monotonic() - ON_SCREEN_SECONDS
        found = [p.workbook for p in self._waiting.values() if chat_id in p.suggested and p.seen > recent]
        return found[-1] if found else None

    def find(self, typed: str) -> Pairing:
        self._sweep()
        code = re.sub(r"[^A-Z]", "", typed.upper())
        if pairing := self._waiting.get(code):
            return pairing
        self._wrong += 1
        if self._wrong >= MAX_WRONG:
            self._wrong = 0
            for waiting in list(self._waiting.values()):
                self._forget_code(waiting)
            raise PairingError("Too many wrong codes. Excel will show a new one in a moment.", 429)
        raise PairingError("That code isn't right, or it has expired. Check the code in Excel now.")

    def approve(self, pairing: Pairing, chat_id: str) -> None:
        self.end(chat_id, f"{pairing.workbook} is connected to this chat now.")
        self._waiting.pop(pairing.code, None)
        self._wrong = 0
        pairing.code = ""
        pairing.chat_id = chat_id
        self._connected[chat_id] = pairing

    def end(self, chat_id: str, reason: str) -> None:
        if pairing := self._connected.pop(chat_id, None):
            pairing.reason = reason
            pairing.ended.set()
            self._ended.append(pairing)
            for old in self._ended[:-MAX_ENDED]:
                self._by_secret.pop(old.secret, None)
            del self._ended[:-MAX_ENDED]

    def refusal(self, method: str, path: str, secret: str | None, on_addin_port: bool) -> tuple[int, str] | None:
        """Why this request may not go ahead, or None. Requests from the browser window pass."""
        if not path.startswith("/api/"):
            return None
        if not (on_addin_port or secret or _LINK.fullmatch(path)):
            return None
        if (method, path) in _OPEN:
            return None
        pairing = self.by_secret(secret)
        if not pairing or pairing.chat_id is None or pairing.ended.is_set():
            return 401, "This workbook isn't connected. Type the code from Excel into the deal's chat in the browser."
        chat = f"/api/chats/{pairing.chat_id}"
        if (method, path) in _PANEL_MAY_ANYWHERE:
            return None
        if any(method == m and re.fullmatch(re.escape(chat) + p, path) for m, p in _PANEL_MAY):
            return None
        return 403, "The Excel add-in can't do that. Use the app in the browser."


async def until_ended(events: AsyncIterator[Any], ended: asyncio.Event) -> AsyncIterator[Any]:
    """Pass events on, but stop as soon as the connection has ended."""
    stop = asyncio.create_task(ended.wait())
    step: asyncio.Future[Any] | None = None
    try:
        while not ended.is_set():
            step = asyncio.ensure_future(anext(events, None))
            await asyncio.wait({step, stop}, return_when=asyncio.FIRST_COMPLETED)
            if ended.is_set() or (event := step.result()) is None:
                return
            yield event
    finally:
        stop.cancel()
        if step and not step.done():  # Let go of the source before the caller closes it.
            step.cancel()
            await asyncio.wait({step})
