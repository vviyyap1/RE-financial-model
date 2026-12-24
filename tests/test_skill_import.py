"""Uploading .skill files. The archive is untrusted, so most tests try to misuse it."""

import io
import json
import stat
import zipfile

import pytest

from server import skills as skills_module

from test_app import FakeClient, client, finish, new_chat, send  # noqa: F401

SKILL = "---\nname: Rent Check\ndescription: Checks rents\nlicense: MIT\n---\n\nRead references/a.md\n"


def pack(entries, encrypt=False):
    """A zip from (name, content) pairs, or a dict. Content can carry a Unix mode as a third item."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content, *mode in entries.items() if isinstance(entries, dict) else entries:
            info = zipfile.ZipInfo("placeholder")
            info.filename = name
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (mode[0] if mode else stat.S_IFREG | 0o644) << 16
            z.writestr(info, content)
    raw = data.getvalue()
    if encrypt:  # Set the "encrypted" flag in the central directory.
        at = raw.index(b"PK\x01\x02") + 8
        raw = raw[:at] + b"\x01" + raw[at + 1 :]
    return raw


def upload(client, raw, name="file.skill", **params):
    return client.post("/api/skills/import", files={"file": (name, raw)}, params=params)


@pytest.fixture
def library(client, tmp_path):
    return tmp_path / "skills"


def everything(library):
    return {p.relative_to(library).as_posix(): p.read_bytes() for p in library.rglob("*") if p.is_file()}


@pytest.mark.parametrize("top", ["", "some-folder/"])
def test_import_keeps_files_and_other_frontmatter(client, library, top):
    raw = pack(
        [
            (f"{top}SKILL.md", SKILL),
            (f"{top}references/a.md", "alpha"),
            (f"{top}model.xlsm", b"\x00\x01"),
            (f"__MACOSX/{top}._SKILL.md", "junk"),
            (f"{top}.DS_Store", "junk"),
        ]
    )
    response = upload(client, raw)
    assert response.status_code == 201
    skill = response.json()
    assert (skill["slug"], skill["description"], skill["notes"]) == ("rent-check", "Checks rents", [])
    assert skill["files"] == [{"path": "model.xlsm", "size": 2}, {"path": "references/a.md", "size": 5}]
    folder = library / "skills" / "rent-check"
    assert "license: MIT" in (folder / "SKILL.md").read_text()
    assert {p.name for p in folder.rglob("*") if p.is_file()} == {"SKILL.md", "a.md", "model.xlsm"}
    assert [s["slug"] for s in client.get("/api/skills").json()] == ["rent-check"]

    # Editing the text in the form keeps the files.
    edited = client.put("/api/skills/rent-check", json={"description": "New", "instructions": "Other"}).json()
    assert edited["files"] == skill["files"]
    assert "license: MIT" in (folder / "SKILL.md").read_text()


def test_name_falls_back_to_the_folder(client):
    text = "---\ndescription: d\n---\nDo it"
    assert upload(client, pack({"My Folder/SKILL.md": text})).json()["slug"] == "my-folder"
    assert upload(client, pack({"SKILL.md": text}), "Lease Audit.zip").json()["slug"] == "lease-audit"


OK = ("SKILL.md", SKILL)
REFUSED = {
    "absolute path": pack([OK, ("/tmp/evil", "x")]),
    "parent path": pack([OK, ("../evil", "x")]),
    "parent path inside junk": pack([OK, ("__MACOSX/../../evil", "x")]),
    "inner parent path": pack([OK, ("a/../../evil", "x")]),
    "backslashes": pack([OK, ("..\\evil", "x")]),
    "drive letter": pack([OK, ("C:/evil", "x")]),
    "null character": pack([OK, ("a\x00b", "x")]),
    "symlink": pack([OK, ("link", "/etc/passwd", stat.S_IFLNK | 0o777)]),
    "symlinked folder": pack([OK, ("link/", "/etc", stat.S_IFLNK | 0o777)]),
    "pipe": pack([OK, ("pipe", "", stat.S_IFIFO | 0o644)]),
    "encrypted": pack([OK], encrypt=True),
    "same letters in another case": pack([OK, ("a.md", "1"), ("A.md", "2")]),
    "folders in another case": pack([OK, ("ref/a.md", "1"), ("Ref/b.md", "2")]),
    "same accent in another form": pack([OK, ("caf\u00e9", "1"), ("cafe\u0301", "2")]),
    "file and folder": pack([OK, ("a", "1"), ("a/b", "2")]),
    "no SKILL.md": pack({"readme.md": "x"}),
    "two top folders": pack({"a/SKILL.md": SKILL, "b/x.md": "x"}),
    "not a zip": b"hello",
    "cut short": pack([OK])[:-30],
    "no description": pack({"SKILL.md": "---\nname: x\n---\nDo it"}),
    "description is a list": pack({"SKILL.md": "---\nname: x\ndescription: [a]\n---\nDo it"}),
    "long description": pack({"SKILL.md": f"---\nname: x\ndescription: {'a' * 1025}\n---\nDo it"}),
    "no instructions": pack({"SKILL.md": "---\nname: x\ndescription: d\n---\n"}),
    "no frontmatter": pack({"SKILL.md": "Do it"}),
    "broken frontmatter": pack({"SKILL.md": "---\nname: [\n---\nDo it"}),
    "not text": pack({"SKILL.md": b"\xff\xfe\x00"}),
}


@pytest.mark.parametrize("raw", REFUSED.values(), ids=REFUSED.keys())
def test_refused_files_leave_nothing_behind(client, library, tmp_path, raw):
    before = everything(tmp_path)
    response = upload(client, raw)
    assert response.status_code == 422, response.text
    assert isinstance(response.json()["detail"], str)
    assert everything(tmp_path) == before
    assert sorted(p.name for p in library.iterdir()) == [".claude-plugin", "skills"]


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_duplicate_paths_are_refused(client, library):
    assert upload(client, pack([OK, ("a.md", "1"), ("a.md", "2")])).status_code == 422
    assert not any((library / "skills").iterdir())


def test_limits_count_what_is_really_unpacked(client, library, monkeypatch):
    monkeypatch.setattr(skills_module, "MAX_BYTES", 10_000)
    raw = pack([OK, ("big", b"0" * 50_000)])
    assert "too large" in upload(client, raw).json()["detail"]
    # The same file, claiming to hold 5 bytes.
    lying = raw.replace((50_000).to_bytes(4, "little"), (5).to_bytes(4, "little"))
    assert lying != raw
    assert upload(client, lying).status_code == 422

    monkeypatch.setattr(skills_module, "MAX_FILES", 3)
    assert "too many" in upload(client, pack([OK, *((f"{i}.md", "x") for i in range(3))])).json()["detail"]
    assert not any((library / "skills").iterdir())


def test_existing_skill_is_kept_unless_replacing(client, library, monkeypatch):
    upload(client, pack([OK, ("old.md", "old")]))
    chat = new_chat(client, skills=["rent-check"])
    before = everything(library)
    newer = pack([OK, ("new.md", "new")])
    response = upload(client, newer)
    assert response.status_code == 409
    assert "rent-check already exists" in response.json()["detail"]
    assert everything(library) == before

    # A replacement that is refused, or fails half way, leaves the old one.
    assert upload(client, pack([OK, ("../x", "x")]), replace=True).status_code == 422
    rename = skills_module.Path.rename

    def fail(self, target):
        if self.name == "new":
            raise OSError("disk")
        return rename(self, target)

    monkeypatch.setattr(skills_module.Path, "rename", fail)
    with pytest.raises(OSError):
        upload(client, newer, replace=True)
    monkeypatch.undo()
    assert everything(library) == before

    assert [f["path"] for f in upload(client, newer, replace=True).json()["files"]] == ["new.md"]
    assert sorted(p.name for p in library.iterdir()) == [".claude-plugin", "skills"]
    assert client.get(f"/api/chats/{chat}").json()["skills"] == ["rent-check"]


def test_settings_that_skip_approval_are_removed(client, library):
    text = (
        "---\nname: x\ndescription: d\nAllowed_Tools: Bash\nallowed-tools: [Bash]\ncontext: fork\nversion: 2\n"
        "hooks:\n  PreToolUse: []\n---\nToday: !`date`\n"
    )
    skill = upload(client, pack({"SKILL.md": text})).json()
    saved = (library / "skills" / "x" / "SKILL.md").read_text()
    assert "version: 2" in saved
    assert not any(word in saved.lower() for word in ("allowed", "hooks", "context"))
    assert "allowed-tools, context, hooks" in skill["notes"][0]
    assert "commands that run when the skill loads" in skill["notes"][1]


def test_agent_can_read_only_the_skills_that_are_on(client, library):
    upload(client, pack([OK, ("a.md", "x")]))
    client.post("/api/skills", json={"name": "other", "description": "d", "instructions": "i"})
    chat = new_chat(client, skills=["rent-check"])
    send(client, chat, "hi")
    finish(client, chat)
    options = FakeClient.made[0].options
    rules = [t for t in options.allowed_tools if t.startswith("Read")]
    assert rules == [f"Read(/{library.resolve()}/skills/rent-check/**)"]
    assert "Bash" not in options.allowed_tools
    assert not options.add_dirs
    assert json.loads(options.settings) == {"disableSkillShellExecution": True}


def test_other_websites_cannot_import(client, library):
    response = client.post(
        "/api/skills/import", files={"file": ("a.skill", pack([OK]))}, headers={"origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert not any((library / "skills").iterdir())
