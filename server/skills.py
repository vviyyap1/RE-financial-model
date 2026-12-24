"""Skills the analyst writes, stored as SKILL.md files.

The folder is a Claude plugin, so the Agent SDK loads it by path. Skills in the
analyst's own ~/.claude folder stay separate.
"""

import json
import re
import shutil
import stat
import tempfile
import threading
import unicodedata
import zipfile
import zlib
from pathlib import Path
from typing import IO, Any

import yaml

PLUGIN_NAME = "desk"
_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?(.*)\Z", re.DOTALL)
_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


# Limits for an uploaded skill, counted on what is really unpacked.
MAX_FILES = 500
MAX_BYTES = 100 * 1024 * 1024
MAX_SKILL_MD_BYTES = 1024 * 1024
MAX_DESCRIPTION = 1024
_JUNK = {"__MACOSX", ".DS_Store", "Thumbs.db", "desktop.ini"}
# Frontmatter that lets a skill run things, or skip the analyst's approval.
_UNSAFE_KEYS = {"allowed-tools", "hooks", "context", "agent", "background", "shell"}
# Claude Code runs these commands as it loads a skill. The agent turns that off.
_LOAD_COMMAND = re.compile(r"(^|\s)!`[^`\n]+`|^\s*```+!", re.MULTILINE)


class SkillError(ValueError):
    pass


class SkillExists(SkillError):
    pass


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower())[:64].strip("-")


class SkillLibrary:
    def __init__(self, root: Path):
        self.root = root
        self._import_lock = threading.Lock()
        manifest = root / ".claude-plugin" / "plugin.json"
        if not manifest.exists():
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(
                json.dumps({"name": PLUGIN_NAME, "description": "Analyst skills", "version": "0.1.0"}, indent=2) + "\n"
            )
        (root / "skills").mkdir(exist_ok=True)

    def _file(self, slug: str) -> Path:
        if not _SLUG.fullmatch(slug) or len(slug) > 64:
            raise SkillError("That is not a valid skill name.")
        return self.root / "skills" / slug / "SKILL.md"

    def folder(self, slug: str) -> Path:
        return self._file(slug).parent

    def exists(self, slug: str) -> bool:
        try:
            return self._file(slug).is_file()
        except SkillError:
            return False

    def get(self, slug: str) -> dict[str, Any] | None:
        if not self.exists(slug):
            return None
        text = self._file(slug).read_text(encoding="utf-8")
        match = _FRONTMATTER.match(text)
        meta: Any = {}
        if match:
            try:
                meta = yaml.safe_load(match[1])
            except yaml.YAMLError:
                pass  # A hand-edited file: still show it, so it can be fixed.
        if not isinstance(meta, dict):
            meta = {}
        return {
            "slug": slug,
            "description": str(meta.get("description") or ""),
            "instructions": (match[2] if match else text).strip(),
            "files": self._supporting_files(slug),
        }

    def _supporting_files(self, slug: str) -> list[dict[str, Any]]:
        folder = self.folder(slug)
        files = [p for p in sorted(folder.rglob("*")) if p.is_file() and p.name not in _JUNK]
        return [
            {"path": p.relative_to(folder).as_posix(), "size": p.stat().st_size}
            for p in files
            if p != folder / "SKILL.md"
        ]

    def list(self) -> list[dict[str, Any]]:
        found = (self.get(p.parent.name) for p in sorted((self.root / "skills").glob("*/SKILL.md")))
        return [s for s in found if s]

    def create(self, name: str, description: str, instructions: str) -> dict[str, Any]:
        slug = slugify(name)
        if not slug:
            raise SkillError("Give the skill a name with letters or numbers.")
        if self._file(slug).parent.exists():
            raise SkillError(f"A skill called {slug} already exists.")
        return self._write(slug, description, instructions, {})

    def update(self, slug: str, description: str, instructions: str) -> dict[str, Any]:
        # Keep frontmatter fields that the form doesn't show.
        match = _FRONTMATTER.match(self._file(slug).read_text(encoding="utf-8"))
        try:
            meta = yaml.safe_load(match[1]) if match else {}
        except yaml.YAMLError:
            meta = {}
        return self._write(slug, description, instructions, meta if isinstance(meta, dict) else {})

    def import_archive(self, archive: IO[bytes], filename: str, replace: bool = False) -> dict[str, Any]:
        """Add a skill from a .skill or .zip file. Nothing in it is run.

        It is unpacked and checked in a temporary folder next to the library, so
        a file that is refused leaves nothing behind.
        """
        temp = Path(tempfile.mkdtemp(prefix=".import-", dir=self.root))
        try:
            new = temp / "new"
            top = _unpack(archive, new)
            slug, description, instructions, extra, notes = _read_import(new, top or Path(filename).stem)
            (new / "SKILL.md").write_text(_skill_text(slug, description, instructions, extra), encoding="utf-8")
            target = self.folder(slug)
            with self._import_lock:
                if not target.exists():
                    new.rename(target)
                elif not replace:
                    raise SkillExists(f"A skill called {slug} already exists.")
                else:
                    old = temp / "old"
                    target.rename(old)
                    try:
                        new.rename(target)
                    except OSError:
                        old.rename(target)
                        raise
        finally:
            shutil.rmtree(temp, ignore_errors=True)
        skill = self.get(slug)
        assert skill
        return {**skill, "notes": notes}

    def _write(self, slug: str, description: str, instructions: str, extra: dict[str, Any]) -> dict[str, Any]:
        path = self._file(slug)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_skill_text(slug, description, instructions, extra), encoding="utf-8")
        skill = self.get(slug)
        assert skill
        return skill

    def delete(self, slug: str) -> None:
        shutil.rmtree(self._file(slug).parent)


def _skill_text(slug: str, description: str, instructions: str, extra: dict[str, Any]) -> str:
    meta = {**extra, "name": slug, "description": " ".join(description.split())}
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=10_000)
    return f"---\n{front}---\n\n{instructions.strip()}\n"


def _safe_parts(info: zipfile.ZipInfo) -> tuple[str, ...]:
    """The entry's path, refused unless it is a plain file or folder inside the skill."""
    name = info.orig_filename  # zipfile cuts filename at a null character.
    bad = SkillError(f"This file can't be added: it has an unsafe path or entry ({name[:100]!r}).")
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise bad  # A link, device or pipe.
    if "\\" in name or re.match(r"[A-Za-z]:", name) or any(unicodedata.category(c) == "Cc" for c in name):
        raise bad
    parts = tuple(name.removesuffix("/").split("/"))  # A leading slash leaves an empty first part.
    if any(p in ("", ".", "..") or len(p.encode("utf-8", "replace")) > 255 for p in parts):
        raise bad
    return parts


def _unpack(archive: IO[bytes], target: Path) -> str | None:
    """Unpack the skill into target. Returns the name of its top folder, if it has one."""
    try:
        with zipfile.ZipFile(archive) as z:
            return _unpack_entries(z, target)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, UnicodeError) as error:
        raise SkillError("This file is damaged, or isn't a .skill or .zip file.") from error


def _unpack_entries(z: zipfile.ZipFile, target: Path) -> str | None:
    if len(z.infolist()) > MAX_FILES * 4:  # Folders and macOS extras count here, but not below.
        raise SkillError(f"This skill has too many files. The limit is {MAX_FILES}.")
    files: dict[tuple[str, ...], zipfile.ZipInfo] = {}
    spelling: dict[tuple[str, ...], tuple[str, ...]] = {}
    for info in z.infolist():
        parts = _safe_parts(info)
        if any(p in _JUNK or p.startswith("._") for p in parts):
            continue
        if info.flag_bits & 0x1:
            raise SkillError("This skill is protected with a password. Save it without one and try again.")
        # A Mac treats these as one path: Notes.md, notes.md, and other forms of an accent.
        for end in range(1, len(parts) + 1):
            key = tuple(unicodedata.normalize("NFC", p).casefold() for p in parts[:end])
            if spelling.setdefault(key, parts[:end]) != parts[:end]:
                raise SkillError(f"Two files in this skill have the same name: {'/'.join(parts)[:100]}.")
        if info.is_dir():
            continue
        if parts in files:
            raise SkillError(f"Two files in this skill have the same name: {'/'.join(parts)[:100]}.")
        files[parts] = info
    if len(files) > MAX_FILES:
        raise SkillError(f"This skill has too many files. The limit is {MAX_FILES}.")
    if any(parts[:end] in files for parts in files for end in range(1, len(parts))):
        raise SkillError("In this skill, one name is used for both a file and a folder.")

    top = None
    if ("SKILL.md",) not in files:
        tops = {parts[0] for parts in files}
        top = tops.pop() if len(tops) == 1 else None
        if top is None or (top, "SKILL.md") not in files:
            raise SkillError("This file has no SKILL.md, so it isn't a skill.")

    left = MAX_BYTES
    for parts, info in files.items():
        path = target.joinpath(*(parts[1:] if top else parts))
        path.parent.mkdir(parents=True, exist_ok=True)
        with z.open(info) as source, path.open("xb") as out:
            while chunk := source.read(min(left + 1, 1024 * 1024)):
                left -= len(chunk)
                if left < 0:
                    raise SkillError(f"This skill is too large. The limit is {MAX_BYTES // 1024 // 1024} MB unpacked.")
                out.write(chunk)
    return top


def _read_import(folder: Path, fallback: str) -> tuple[str, str, str, dict[str, Any], list[str]]:
    """The slug, description, instructions, other frontmatter, and what was changed."""
    path = folder / "SKILL.md"
    if path.stat().st_size > MAX_SKILL_MD_BYTES:
        raise SkillError("This skill's SKILL.md is too large.")
    try:
        match = _FRONTMATTER.match(path.read_text(encoding="utf-8-sig"))
        meta = yaml.safe_load(match[1]) if match else None
    except (UnicodeDecodeError, yaml.YAMLError, ValueError, RecursionError) as error:
        raise SkillError("This skill's SKILL.md can't be read.") from error
    if not match or not isinstance(meta, dict):
        raise SkillError("This skill's SKILL.md doesn't start with a name and description.")
    description, instructions = meta.get("description"), match[2].strip()
    if not isinstance(description, str) or not description.strip():
        raise SkillError("This skill has no description, so the agent wouldn't know when to use it.")
    if len(description) > MAX_DESCRIPTION:
        raise SkillError(f"This skill's description is too long. The limit is {MAX_DESCRIPTION} characters.")
    if not instructions:
        raise SkillError("This skill has no instructions.")
    name = meta.get("name")
    slug = slugify(name if isinstance(name, str) else "") or slugify(fallback)
    if not slug:
        raise SkillError("This skill has no name with letters or numbers.")

    unsafe = [k for k in meta if str(k).lower().replace("_", "-") in _UNSAFE_KEYS]
    notes = []
    if unsafe:
        notes.append(
            f"Removed settings that could run things without asking you: {', '.join(map(str, unsafe))}. "
            "The agent still asks before it runs a command, unless Auto-allow is on."
        )
    if _LOAD_COMMAND.search(instructions):
        notes.append("Its instructions include commands that run when the skill loads. This app doesn't run those.")
    return slug, description, instructions, {k: v for k, v in meta.items() if k not in unsafe}, notes
