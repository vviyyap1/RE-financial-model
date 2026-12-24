"""The HTTP API, and the built web interface when there is one."""

import json
from collections.abc import AsyncIterator
from contextlib import aclosing, asynccontextmanager
from pathlib import PurePath
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictBool, StringConstraints

from .agent import AgentRunner, auth_status
from .config import Settings
from .excel import ExcelLinks, same_workbook
from .https import https_for_excel
from .skills import SkillError, SkillExists, SkillLibrary
from .store import Store
from .workspace import WORKBOOKS, Workspaces, show_in_finder

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
LOCAL_HOSTS = {"localhost", "127.0.0.1"}

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1024)]


class NewChat(BaseModel):
    title: Title = "New chat"
    skills: list[str] = []


class ChatChange(BaseModel):
    title: Title | None = None
    skills: list[str] | None = None


class NewMessage(BaseModel):
    text: Text


class PermissionAnswer(BaseModel):
    decision: Literal["allow", "allow_chat", "deny"]


class AppSettings(BaseModel):
    auto_allow: StrictBool


class ExcelAnswer(BaseModel):
    result: Any = None
    error: str | None = None


class ExcelChanges(BaseModel):
    pane: str
    changes: list[Annotated[str, StringConstraints(max_length=500)]]


class SkillBody(BaseModel):
    description: Description
    instructions: Text


class NewSkill(SkillBody):
    name: Title


def create_app(settings: Settings, **runner_options: Any) -> FastAPI:
    store = Store(settings.data_dir / "app.db")
    skills = SkillLibrary(settings.skills_dir)
    workspaces = Workspaces(settings)
    links = ExcelLinks()
    runner = AgentRunner(settings, store, skills, workspaces, links, **runner_options)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with https_for_excel(app, settings):
            yield
            await runner.shutdown()
            links.close_all()

    app = FastAPI(title="RE financial model", lifespan=lifespan)
    app.state.runner = runner
    app.state.links = links

    @app.middleware("http")
    async def local_only(request: Request, call_next: Any) -> Any:
        """Refuse other websites: this API can run commands on the analyst's computer."""
        origin = request.headers.get("origin")
        hosts = [urlsplit(f"//{request.headers.get('host', '')}").hostname]
        if origin:
            hosts.append(urlsplit(origin).hostname)
        if any(host not in LOCAL_HOSTS for host in hosts):
            return JSONResponse({"detail": "This app only answers pages on this computer."}, status_code=403)
        return await call_next(request)

    def chat_or_404(chat_id: str) -> dict[str, Any]:
        chat = store.get_chat(chat_id)
        if not chat:
            raise HTTPException(404, "That chat no longer exists.")
        return chat

    def with_state(chat: dict[str, Any]) -> dict[str, Any]:
        return {**chat, "running": runner.turn(chat["id"]) is not None, "workbook": links.workbook(chat["id"])}

    def known_skills(slugs: list[str]) -> list[str]:
        missing = [s for s in slugs if not skills.exists(s)]
        if missing:
            raise HTTPException(422, f"No such skill: {', '.join(missing)}")
        return list(dict.fromkeys(slugs))

    @app.get("/api/status")
    async def status() -> dict[str, Any]:
        return {"model": settings.model, "auth": await auth_status(settings)}

    @app.get("/api/settings")
    async def get_settings() -> AppSettings:
        return AppSettings(auto_allow=runner.auto_allow)

    @app.put("/api/settings")
    async def change_settings(body: AppSettings) -> AppSettings:
        runner.set_auto_allow(body.auto_allow)
        return body

    @app.get("/api/chats")
    async def list_chats() -> list[dict[str, Any]]:
        return [with_state(c) for c in store.list_chats()]

    @app.post("/api/chats", status_code=201)
    async def create_chat(body: NewChat) -> dict[str, Any]:
        chat = store.create_chat(body.title, known_skills(body.skills))
        workspaces.create(chat["id"])
        return with_state(chat)

    @app.get("/api/chats/{chat_id}")
    async def get_chat(chat_id: str) -> dict[str, Any]:
        chat = chat_or_404(chat_id)
        return {**with_state(chat), "messages": store.list_messages(chat_id)}

    @app.patch("/api/chats/{chat_id}")
    async def change_chat(chat_id: str, body: ChatChange) -> dict[str, Any]:
        chat_or_404(chat_id)
        if body.skills is not None:
            store.set_skills(chat_id, known_skills(body.skills))
        if body.title is not None:
            store.set_title(chat_id, body.title)
        return with_state(chat_or_404(chat_id))

    @app.delete("/api/chats/{chat_id}", status_code=204)
    async def delete_chat(chat_id: str) -> None:
        chat_or_404(chat_id)
        await runner.stop(chat_id)
        store.delete_chat(chat_id)
        workspaces.delete(chat_id)
        runner.forget(chat_id)
        links.close(chat_id)

    @app.get("/api/excel/chats")
    async def chats_for_workbook(workbook: str) -> list[dict[str, Any]]:
        """Every chat, with its workbooks, and those that already have this workbook first."""
        found = []
        for chat in store.list_chats():
            paths = [PurePath(f["path"]) for f in workspaces.files(chat["id"]) if f["section"] != "work"]
            names = [p.name for p in paths if p.suffix.lower() in WORKBOOKS]
            names = [n for n in dict.fromkeys(names) if not workspaces.is_firm_model(n)]
            match = not workspaces.is_firm_model(workbook) and any(same_workbook(workbook, n) for n in names)
            found.append({**with_state(chat), "workbooks": names, "match": match})
        return sorted(found, key=lambda c: not c["match"])

    @app.get("/api/chats/{chat_id}/excel")
    async def link_workbook(chat_id: str, pane: str, workbook: str) -> StreamingResponse:
        """Held open by the add-in for as long as the workbook is linked."""
        chat_or_404(chat_id)

        async def lines() -> AsyncIterator[str]:
            async with aclosing(links.connect(chat_id, pane, workbook)) as events:
                async for event in events:
                    yield f"data: {json.dumps(event)}\n\n"

        return StreamingResponse(lines(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.post("/api/chats/{chat_id}/excel/answers/{request_id}", status_code=204)
    async def answer_excel(chat_id: str, request_id: str, body: ExcelAnswer) -> None:
        if not links.answer(chat_id, request_id, body.result, body.error):
            raise HTTPException(404, "The agent is no longer waiting for this answer.")

    @app.post("/api/chats/{chat_id}/excel/changes", status_code=204)
    async def excel_changes(chat_id: str, body: ExcelChanges) -> None:
        links.add_changes(chat_id, body.pane, body.changes)

    @app.post("/api/chats/{chat_id}/messages", status_code=202)
    async def send_message(chat_id: str, body: NewMessage) -> dict[str, Any]:
        chat = chat_or_404(chat_id)
        try:
            turn = runner.start(chat, body.text)
        except RuntimeError as error:
            raise HTTPException(409, str(error)) from error
        return {"message_id": turn.message_id}

    @app.get("/api/chats/{chat_id}/stream")
    async def stream(chat_id: str) -> StreamingResponse:
        chat_or_404(chat_id)
        turn = runner.turn(chat_id)

        async def lines() -> AsyncIterator[str]:
            if turn is None:
                yield 'data: {"type": "idle"}\n\n'
                return
            async for event in turn.events():
                yield f"data: {json.dumps(event)}\n\n"

        return StreamingResponse(lines(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.post("/api/chats/{chat_id}/stop", status_code=204)
    async def stop(chat_id: str) -> None:
        chat_or_404(chat_id)
        await runner.stop(chat_id)

    @app.post("/api/chats/{chat_id}/permissions/{request_id}", status_code=204)
    async def answer_permission(chat_id: str, request_id: str, body: PermissionAnswer) -> None:
        if not runner.answer_permission(chat_id, request_id, body.decision):
            raise HTTPException(404, "The agent is no longer waiting for this answer.")

    @app.get("/api/chats/{chat_id}/files")
    async def list_files(chat_id: str) -> list[dict[str, Any]]:
        chat_or_404(chat_id)
        return workspaces.files(chat_id)

    @app.post("/api/chats/{chat_id}/files", status_code=201)
    async def upload(chat_id: str, file: UploadFile) -> dict[str, Any]:
        chat_or_404(chat_id)
        if (file.size or 0) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Files can be up to 100 MB.")
        target = workspaces.new_upload(chat_id, file.filename or "file")
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                out.write(chunk)
        return {"path": f"input/{target.name}"}

    @app.get("/api/chats/{chat_id}/files/{path:path}")
    async def download(chat_id: str, path: str) -> FileResponse:
        chat_or_404(chat_id)
        target = workspaces.resolve(chat_id, path)
        if not target:
            raise HTTPException(404, "That file no longer exists.")
        # Always a download: a page the agent wrote must not run on this origin.
        return FileResponse(target, filename=target.name, content_disposition_type="attachment")

    @app.post("/api/chats/{chat_id}/finder", status_code=204)
    async def open_in_finder(chat_id: str) -> None:
        chat_or_404(chat_id)
        if not await show_in_finder(workspaces.path(chat_id)):
            raise HTTPException(500, "Finder couldn't open this chat's folder.")

    @app.get("/api/skills")
    async def list_skills() -> list[dict[str, Any]]:
        return skills.list()

    @app.post("/api/skills", status_code=201)
    async def create_skill(body: NewSkill) -> dict[str, Any]:
        try:
            return skills.create(body.name, body.description, body.instructions)
        except SkillError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/api/skills/import", status_code=201)
    def import_skill(file: UploadFile, replace: bool = False) -> dict[str, Any]:  # Not async: unpacking takes a while.
        if (file.size or 0) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Files can be up to 100 MB.")
        try:
            return skills.import_archive(file.file, file.filename or "", replace)
        except SkillExists as error:
            raise HTTPException(409, str(error)) from error
        except SkillError as error:
            raise HTTPException(422, str(error)) from error

    @app.put("/api/skills/{slug}")
    async def update_skill(slug: str, body: SkillBody) -> dict[str, Any]:
        if not skills.exists(slug):
            raise HTTPException(404, "That skill no longer exists.")
        return skills.update(slug, body.description, body.instructions)

    @app.delete("/api/skills/{slug}", status_code=204)
    async def delete_skill(slug: str) -> None:
        if not skills.exists(slug):
            raise HTTPException(404, "That skill no longer exists.")
        skills.delete(slug)
        store.remove_skill_everywhere(slug)

    if settings.web_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.web_dist, html=True), name="web")
    return app
