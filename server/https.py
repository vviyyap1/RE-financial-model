"""A second, HTTPS address for the same app. Excel only loads add-ins over HTTPS.

It starts when excel-addin/install.sh has made a certificate for this computer.
"""

import asyncio
import contextlib
import logging
import socket
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any

import uvicorn

from .config import EXCEL_PORT, Settings

log = logging.getLogger("uvicorn.error")


class _Server(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield  # The main server handles Ctrl+C and then stops this one.


@asynccontextmanager
async def https_for_excel(app: Any, settings: Settings) -> AsyncIterator[None]:
    cert, key = settings.certs_dir / "localhost.crt", settings.certs_dir / "localhost.key"
    if not (cert.exists() and key.exists()):
        yield
        return
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", EXCEL_PORT))
    except OSError as error:
        sock.close()
        log.warning("The Excel add-in is off: port %s isn't free (%s).", EXCEL_PORT, error)
        yield
        return
    server = _Server(
        uvicorn.Config(
            app,
            ssl_certfile=cert,
            ssl_keyfile=key,
            lifespan="off",
            timeout_graceful_shutdown=2,
            log_config=None,  # Keep the main server's logging as it is.
        )
    )
    task = asyncio.create_task(server.serve(sockets=[sock]))
    log.info("Excel add-in ready on https://localhost:%s", EXCEL_PORT)
    try:
        yield
    finally:
        server.should_exit = True
        await asyncio.wait({task})
