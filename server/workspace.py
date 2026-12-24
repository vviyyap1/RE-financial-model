"""Each chat gets its own folder. The agent works on the files in it.

  input/   what the analyst provides, and a copy of each Excel model
  output/  finished files the agent makes for the analyst
  work/    the agent's scripts and scratch files
"""

import asyncio
import json
import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .config import Settings

FOLDERS = ("input", "output", "work")
WORKBOOKS = {".xlsx", ".xlsm"}
DOCUMENTS = WORKBOOKS | {".csv", ".pdf", ".docx", ".pptx", ".md", ".txt", ".png", ".jpg", ".html"}
LAYOUT = ".layout.json"  # Says that a chat has these folders, and where its older files went.


def visible_files(root: Path) -> Iterator[Path]:
    """Every file in the folder, relative to it. Leaves out hidden files and Excel's lock files."""
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_file() and not any(part.startswith((".", "~$")) for part in relative.parts):
            yield relative


def place(path: Path, edited: bool = False) -> Path:
    """Where a file belongs. Chats used to have uploads/ and models/, with the agent's files beside them."""
    folder, *rest = path.parts
    if rest and folder in FOLDERS:
        return path
    if rest and folder == "uploads":
        return Path("input", *rest)
    if rest and folder == "models":
        return Path("output" if edited else "input", *rest)
    return ("output" if path.suffix.lower() in DOCUMENTS else "work") / path


def read_layout(root: Path) -> dict[str, Any]:
    try:
        return json.loads((root / LAYOUT).read_text())
    except FileNotFoundError:
        return {}


def write_layout(root: Path, layout: dict[str, Any]) -> None:
    new = root / f"{LAYOUT}.new"
    new.write_text(json.dumps(layout, indent=1))
    os.replace(new, root / LAYOUT)


class Workspaces:
    def __init__(self, settings: Settings):
        self._settings = settings

    def path(self, chat_id: str) -> Path:
        return self._settings.workspaces_dir / chat_id

    def create(self, chat_id: str) -> Path:
        """Make the folders, with a copy of each Excel model so the originals never change."""
        path = self.path(chat_id)
        for name in FOLDERS:
            (path / name).mkdir(parents=True)
        if self._settings.models_dir.is_dir():
            for model in self._settings.models_dir.glob("*.xls[xm]"):
                if not model.name.startswith("~$"):
                    shutil.copy2(model, path / "input" / model.name)
        write_layout(path, {"moved": {}, "done": True})
        return path

    def delete(self, chat_id: str) -> None:
        shutil.rmtree(self.path(chat_id), ignore_errors=True)

    def files(self, chat_id: str) -> list[dict[str, Any]]:
        root = self.path(chat_id)
        found = []
        for path in visible_files(root):
            info = (root / path).stat()
            section = place(path).parts[0]
            found.append(
                {"path": path.as_posix(), "section": section, "size": info.st_size, "modified": info.st_mtime}
            )
        return found

    def is_firm_model(self, name: str) -> bool:
        """Whether this is the name of a blank model, which every chat has a copy of."""
        path = Path(name)
        original = re.sub(r"-\d+$", "", path.stem) + path.suffix  # The analyst may attach another copy of it.
        return any((self._settings.models_dir / n).is_file() for n in (path.name, original))

    def resolve(self, chat_id: str, relative: str) -> Path | None:
        """The file at this path, or None if it is missing or outside the chat's folder."""
        root = self.path(chat_id).resolve()
        if not (root / relative).exists():
            relative = read_layout(root).get("moved", {}).get(relative, relative)
        target = (root / relative).resolve()
        return target if target.is_relative_to(root) and target.is_file() else None

    def new_upload(self, chat_id: str, filename: str) -> Path:
        """A free path for an upload: a second rent-roll.xlsx becomes rent-roll-2.xlsx."""
        name = re.sub(r"[^\w.() -]+", "_", Path(filename.replace("\\", "/")).name).lstrip(". ") or "file"
        folder = self.path(chat_id) / "input"
        folder.mkdir(exist_ok=True)
        target, n = folder / name, 2
        while target.exists():
            target = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
            n += 1
        return target


async def show_in_finder(folder: Path) -> bool:
    process = await asyncio.create_subprocess_exec("/usr/bin/open", str(folder))
    return await process.wait() == 0
