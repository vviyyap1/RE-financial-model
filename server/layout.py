"""Moves chats from before input/, output/ and work/ existed into those folders.

It runs once per chat, when the app starts. It backs everything up first, never
overwrites or renames a file, and picks up where it left off if it is interrupted.
"""

import hashlib
import logging
import shutil
import sqlite3
import urllib.error
import urllib.request
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .config import Settings
from .workspace import FOLDERS, WORKBOOKS, place, read_layout, visible_files, write_layout

log = logging.getLogger("uvicorn.error")


def upgrade(settings: Settings) -> None:
    """Organize every chat that needs it. The app still works if this fails, so it never stops the app."""
    if not settings.workspaces_dir.is_dir():
        return
    folders = [f for f in sorted(settings.workspaces_dir.iterdir()) if f.is_dir() and not f.name.startswith(".")]
    waiting = [f for f in folders if not read_layout(f).get("done")]
    if not waiting:
        return
    if _app_is_running(settings.port):
        log.warning("Another copy of the app is running, so chat files stay where they are until the next start.")
        return
    try:
        saved = back_up(settings)
        created = _created(settings)
    except Exception:
        log.exception("Couldn't back up the chat files, so they stay where they are.")
        return
    print(f"Sorting chat files into input, output and work folders. Backup: {saved}", flush=True)
    for folder in waiting:
        try:
            organize(folder, created.get(folder.name))
        except Exception:
            log.exception("Couldn't finish organizing the files in %s. The next start tries again.", folder)


def organize(root: Path, created: float | None) -> dict[str, str]:
    """Sort one chat's files into its folders. Returns where each file went."""
    before = read_layout(root)
    if before.get("done"):
        return {}
    for name in FOLDERS:
        (root / name).mkdir(exist_ok=True)
    first = {"uploads": 0, "models": 1}  # A file the analyst attached keeps its name if two clash.
    moves: dict[str, str] = {}
    taken: set[str] = set()
    for old in sorted(visible_files(root), key=lambda p: (first.get(p.parts[0], 2), p)):
        # Each chat's copy of a model keeps the original's date, so a later one means the agent changed it.
        edited = (
            created is not None
            and old.suffix.lower() in WORKBOOKS
            and (root / old).stat().st_mtime > created
        )
        new = place(old, edited)
        if new != old:
            new = _free(root, old, new, taken)
            taken.add(str(new).casefold())
            moves[old.as_posix()] = new.as_posix()
    # Written before anything moves, so an interrupted run can still say where each file went.
    record = {**before.get("moved", {}), **moves}
    write_layout(root, {"moved": record, "done": False})
    for old_name, new_name in moves.items():
        target = root / new_name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(target)
        (root / old_name).rename(target)
        folder = (root / old_name).parent
        while folder != root and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    write_layout(root, {"moved": record, "done": True})
    return moves


def _free(root: Path, old: Path, new: Path, taken: set[str]) -> Path:
    """This path, or one in a subfolder if it is in use. Excel workbooks are matched to chats by file name."""
    section, *rest = new.parts
    origin = f"from-{old.parts[0]}" if len(old.parts) > 1 else "from-chat"
    path, n = new, 1
    while (root / path).exists() or str(path).casefold() in taken:
        path = Path(section, origin if n == 1 else f"{origin}-{n}", *rest)
        n += 1
    return path


def back_up(settings: Settings) -> Path:
    """Copy every chat's files and the database, and check the copy."""
    target = settings.data_dir / "backups" / datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")
    partial = target.with_name(f"{target.name}.partial")
    partial.mkdir(parents=True)
    shutil.copytree(settings.workspaces_dir, partial / "workspaces", symlinks=True)
    if checksums(settings.workspaces_dir) != checksums(partial / "workspaces"):
        raise OSError(f"The backup in {partial} doesn't match the original files.")
    database = settings.data_dir / "app.db"
    if database.exists():
        with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(partial / "app.db")) as copy:
            source.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise OSError(f"The database copy in {partial} is damaged.")
    return partial.rename(target)


def checksums(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def _created(settings: Settings) -> dict[str, float]:
    database = settings.data_dir / "app.db"
    if not database.exists():
        return {}
    with closing(sqlite3.connect(database)) as db:
        return {i: datetime.fromisoformat(at).timestamp() for i, at in db.execute("SELECT id, created_at FROM chats")}


def _app_is_running(port: int) -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/chats", timeout=1).close()
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False  # Nothing there, or live reload holding the port while this copy starts.
    return True
