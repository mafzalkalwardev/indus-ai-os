"""Owner-local document management and citation workflow endpoints."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, HTTPException, Path as PathParam, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from indus.config import RuntimeConfig
from indus.knowledge import KnowledgeError, KnowledgeIndex, MAX_DOCUMENT
from indus.research import allowed_origins, fetch_document

Project = Annotated[str, PathParam(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Identifier = Annotated[str, PathParam(pattern=r"^[a-f0-9]{32}$")]


class ImportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=160)
    url: str = Field(min_length=10, max_length=2048)


class DocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=MAX_DOCUMENT)
    source: str | None = Field(default=None, max_length=2048)
    filename: str | None = Field(default=None, max_length=160, pattern=r"^[^/\\\x00-\x1f]+$")


class ProjectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)


def install_knowledge(app: FastAPI, home: Path, config: RuntimeConfig, index: KnowledgeIndex, *,
                      project_filter: str | None = None):
    router = APIRouter(prefix="/api/projects/{project}/knowledge")

    @app.exception_handler(KnowledgeError)
    async def invalid(_request: Request, error: KnowledgeError):
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.get("/api/projects")
    def projects():
        with index.store.connect() as db:
            rows = db.execute(
                """WITH scopes AS (
                    SELECT id FROM projects UNION SELECT project FROM conversations
                    UNION SELECT project FROM knowledge UNION SELECT project FROM jobs
                    UNION SELECT project FROM schedules UNION SELECT project FROM goals
                    UNION SELECT project FROM integrations UNION SELECT project FROM developer_workspaces
                    UNION SELECT project FROM context_notes
                    UNION SELECT value FROM json_each(:allowed)
                )
                SELECT scopes.id, coalesce(p.name, scopes.id) AS name, coalesce(p.description, '') AS description
                FROM scopes LEFT JOIN projects p ON scopes.id = p.id
                WHERE :allowed IS NULL OR scopes.id IN (SELECT value FROM json_each(:allowed))
                ORDER BY name LIMIT 100""",
                {"allowed": project_filter},
            )
            return [dict(row) for row in rows]

    @app.put("/api/projects/{project}")
    def save_project(project: Project, data: ProjectInput):
        if not data.name.strip():
            raise HTTPException(422, "Project name is required")
        with index.store.connect(write=True) as db:
            db.execute(
                """INSERT INTO projects (id, name, description) VALUES (?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET name = excluded.name, description = excluded.description""",
                (project, data.name, data.description),
            )
        return {"id": project, **data.model_dump()}

    @router.get("")
    def documents(project: Project, offset: Annotated[int, Query(ge=0)] = 0):
        return index.list(project, offset)

    @router.post("", status_code=201)
    def add(project: Project, data: DocumentInput):
        return index.add(project, data.title, data.text, data.source, data.filename)

    @router.get("/search")
    def search(project: Project, q: Annotated[str, Query(min_length=1, max_length=200)],
               limit: Annotated[int, Query(ge=1, le=40)] = 12):
        return index.search(project, q, limit)

    @router.get("/report")
    def report(project: Project, q: Annotated[str, Query(min_length=1, max_length=200)]):
        sources = index.search(project, q, 10)
        return {"query": q, "citations": [
            {**document, "citation": number} for number, document in enumerate(sources, 1)
        ]}

    @router.post("/web", status_code=201)
    async def web(project: Project, data: ImportInput):
        if not config.network_tools_enabled:
            raise HTTPException(403, "Research network access is disabled")
        policy = await run_in_threadpool(allowed_origins, home, project)
        text = await fetch_document(data.url, policy)
        return await run_in_threadpool(index.add, project, data.title, text, data.url)

    @router.get("/{identifier}")
    def get(project: Project, identifier: Identifier):
        try:
            return index.get(project, identifier)
        except KeyError:
            raise HTTPException(404, "Document not found") from None

    @router.delete("/{identifier}", status_code=204)
    def delete(project: Project, identifier: Identifier):
        try:
            index.remove(project, identifier)
        except KeyError:
            raise HTTPException(404, "Document not found") from None

    app.include_router(router)
