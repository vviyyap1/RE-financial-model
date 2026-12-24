import os
import shutil
from datetime import UTC, datetime

import pytest
from test_app import client, new_chat  # noqa: F401

from server import app as app_module
from server import layout
from server.config import Settings
from server.layout import checksums, organize, upgrade
from server.store import Store
from server.workspace import Workspaces, place, read_layout, visible_files

OLD = [
    "uploads/OM.pdf",
    "uploads/Model.xlsm",
    "models/Model.xlsm",
    "models/sub/Other.xlsx",
    "models/Edited.xlsm",
    "Deal_Model_v2.xlsm",
    "Edited.xlsm",
    "charts/noi.PNG",
    "build.py",
    "scripts/run.py",
    ".hidden/keep.txt",
    "~$Deal_Model_v2.xlsm",
]
NEW = {
    "uploads/OM.pdf": "input/OM.pdf",
    "uploads/Model.xlsm": "input/Model.xlsm",
    "models/Model.xlsm": "input/from-models/Model.xlsm",
    "models/sub/Other.xlsx": "input/sub/Other.xlsx",
    "models/Edited.xlsm": "output/Edited.xlsm",
    "Deal_Model_v2.xlsm": "output/Deal_Model_v2.xlsm",
    "Edited.xlsm": "output/from-chat/Edited.xlsm",
    "charts/noi.PNG": "output/charts/noi.PNG",
    "build.py": "work/build.py",
    "scripts/run.py": "work/scripts/run.py",
}


@pytest.fixture
def settings(tmp_path):
    """An app folder with one chat from before the folders existed."""
    # Nothing listens on port 1, so no other copy of the app is running.
    settings = Settings(tmp_path / "data", tmp_path / "skills", tmp_path / "models", tmp_path / "dist", port=1)
    chat = Store(settings.data_dir / "app.db").create_chat("Old deal", [])
    root = settings.workspaces_dir / chat["id"]
    before = datetime.now(UTC).timestamp() - 3600
    for name in OLD:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
        if name.startswith("models/") and "Edited" not in name:
            os.utime(path, (before, before))
    os.utime(root / "models" / "Edited.xlsm", (before + 7200, before + 7200))
    return settings


def only_chat(settings):
    (root,) = settings.workspaces_dir.iterdir()
    return root


def test_old_chat_is_backed_up_and_organized_once(settings):
    root = only_chat(settings)
    old = checksums(root)
    upgrade(settings)
    assert {name: (root / name).read_text() for name in NEW.values()} == {new: name for name, new in NEW.items()}
    assert (root / ".hidden/keep.txt").exists() and (root / "~$Deal_Model_v2.xlsm").exists()
    assert not (root / "uploads").exists() and not (root / "models").exists()

    (backup,) = (settings.data_dir / "backups").iterdir()
    assert checksums(backup / "workspaces" / root.name) == old
    assert [c["title"] for c in Store(backup / "app.db").list_chats()] == ["Old deal"]

    after = checksums(root)
    (root / "later.txt").write_text("made after the move")
    upgrade(settings)
    assert checksums(root) == {**after, "later.txt": checksums(root)["later.txt"]}
    assert len(list((settings.data_dir / "backups").iterdir())) == 1


def test_interrupted_move_is_finished_later(settings, monkeypatch):
    root = only_chat(settings)
    rename, count = type(root).rename, iter(range(100))

    def stop_after_four(self, target):
        if self.is_relative_to(root) and next(count) >= 4:
            raise OSError("power cut")
        return rename(self, target)

    monkeypatch.setattr(type(root), "rename", stop_after_four)
    upgrade(settings)
    assert not read_layout(root)["done"]
    monkeypatch.undo()
    upgrade(settings)
    assert {name: (root / name).read_text() for name in NEW.values()} == {new: name for name, new in NEW.items()}
    assert read_layout(root) == {"moved": NEW, "done": True}


def test_existing_files_are_never_replaced(tmp_path):
    for name in ("input/a.pdf", "uploads/a.pdf", "uploads/A.PDF", "models/a.pdf"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        if not (tmp_path / name).exists():  # Most Macs treat a.pdf and A.PDF as one name.
            (tmp_path / name).write_text(name)
    contents = sorted((tmp_path / p).read_text() for p in visible_files(tmp_path))
    organize(tmp_path, None)
    assert (tmp_path / "input/a.pdf").read_text() == "input/a.pdf"
    assert sorted((tmp_path / p).read_text() for p in visible_files(tmp_path)) == contents


@pytest.mark.parametrize("problem", ["running", "backup"])
def test_nothing_moves_while_the_app_runs_or_without_a_backup(settings, monkeypatch, problem):
    old = checksums(only_chat(settings))
    if problem == "running":
        monkeypatch.setattr(layout, "_app_is_running", lambda port: True)
    else:
        monkeypatch.setattr(shutil, "copytree", lambda *_, **__: 1 / 0)
    upgrade(settings)
    assert checksums(only_chat(settings)) == old


def test_old_paths_still_open_and_stay_inside_the_chat(settings):
    root = only_chat(settings)
    upgrade(settings)
    workspaces = Workspaces(settings)
    for old, new in NEW.items():
        assert workspaces.resolve(root.name, old) == (root / new).resolve()
    assert workspaces.resolve(root.name, "../../app.db") is None
    assert workspaces.resolve(root.name, "uploads/../../../app.db") is None


def test_files_are_listed_by_section(client):  # noqa: F811
    chat = new_chat(client)
    root = client.app.state.runner._workspaces.path(chat)
    for name in ("output/memo.docx", "work/build.py", "stray.xlsx", "stray.py"):
        (root / name).write_text("x")
    files = client.get(f"/api/chats/{chat}/files").json()
    assert {f["path"]: f["section"] for f in files} == {
        "input/deal.xlsx": "input",
        "output/memo.docx": "output",
        "work/build.py": "work",
        "stray.xlsx": "output",
        "stray.py": "work",
    }
    assert all(place(p) == p for p in visible_files(root) if len(p.parts) > 1)


def test_excel_matches_finished_workbooks_only(client):  # noqa: F811
    chat = new_chat(client, title="Deal")
    root = client.app.state.runner._workspaces.path(chat)
    (root / "output/Deal_Model_v2.xlsm").write_text("x")
    (root / "work/scratch.xlsx").write_text("x")
    client.post(f"/api/chats/{chat}/files", files={"file": ("deal.xlsx", b"another copy of the blank model")})

    def match(name):
        client.app.state.pairings._waiting.clear()
        client.post("/api/excel/pairing", json={"workbook": name})
        return client.get(f"/api/chats/{chat}").json()["workbook_asking"] == name

    assert match("Deal Model v2 (1).xlsm")
    assert not match("scratch.xlsx")
    assert not match("deal.xlsx")


def test_finder_opens_only_a_chats_own_folder(client, monkeypatch):  # noqa: F811
    opened = []

    async def show(folder):
        opened.append(folder)
        return True

    monkeypatch.setattr(app_module, "show_in_finder", show)
    chat = new_chat(client)
    assert client.post(f"/api/chats/{chat}/finder").status_code == 204
    assert opened == [client.app.state.runner._workspaces.path(chat)]
    for bad in ("nope", "..", "%2e%2e", "..%2F..%2Fcerts"):
        assert client.post(f"/api/chats/{bad}/finder").status_code in (404, 405)
    headers = {"origin": "https://evil.example"}
    assert client.post(f"/api/chats/{chat}/finder", headers=headers).status_code == 403
    assert len(opened) == 1
