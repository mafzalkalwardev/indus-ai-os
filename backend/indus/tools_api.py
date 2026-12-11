"""Owner-local manual approval endpoints for registered tools."""

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as PathParam, Query, Request
from pydantic import BaseModel, Field

from indus.owner_access import OwnerAccess
from indus.tool_broker import APPROVAL_SECONDS, PROJECT, ToolBroker
from indus.tool_providers import ToolDenied, ToolInput


Project = Annotated[str, PathParam(pattern=PROJECT)]


class Approval(BaseModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


def install_tools(app: FastAPI, home: Path, data: Path, owner: OwnerAccess):
    broker = ToolBroker(home, data)

    def approval_session(request: Request):
        session = owner.session(request)
        if owner.enabled and session is None:
            raise HTTPException(401, "Owner authentication required")
        return session

    @app.get("/api/tools/{project}")
    async def tools(project: Project, request: Request):
        try:
            return {"actions": broker.permitted(project, approval_session(request)), "stopped": broker.stopped}
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None

    @app.get("/api/tools/{project}/displays")
    async def displays(project: Project, request: Request):
        session = approval_session(request)
        try:
            permitted = broker.permitted(project, session)
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None
        if "desktop.screenshot_display" not in permitted:
            raise HTTPException(403, "Selected display capture is not permitted for this project")
        try:
            from indus.windows_capture import list_connected_displays

            return {"displays": await list_connected_displays()}
        except (OSError, RuntimeError):
            raise HTTPException(503, "Connected display discovery is unavailable") from None

    @app.get("/api/tools/{project}/history")
    async def history(project: Project, request: Request, limit: Annotated[int, Query(ge=1, le=50)] = 25):
        approval_session(request)
        try:
            return {"events": broker.history(project, limit)}
        except (ToolDenied, OSError):
            raise HTTPException(503, "Tool history is unavailable") from None

    @app.get("/api/tools/{project}/pending")
    async def pending(project: Project, request: Request):
        session = approval_session(request)
        if session is None:
            raise HTTPException(403, "Initialize owner access to review pending tools")
        try:
            return {"items": broker.pending_reviews(project, session)}
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None

    @app.post("/api/tools/{project}/propose")
    async def propose(project: Project, data: ToolInput, request: Request):
        try:
            token, preview = broker.prepare(project, data, approval_session(request))
            return {"token": token, "expires_in_seconds": APPROVAL_SECONDS, "preview": preview}
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None
        except OSError:
            raise HTTPException(503, "Tool audit is unavailable") from None

    @app.post("/api/tools/{project}/execute")
    async def execute(project: Project, data: Approval, request: Request):
        try:
            return await broker.execute(project, data.token, approval_session(request))
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None
        except (ValueError, OSError, RuntimeError):
            raise HTTPException(422, "Tool could not complete the scoped operation") from None

    @app.post("/api/tools/{project}/discard", status_code=204)
    async def discard(project: Project, data: Approval, request: Request):
        try:
            broker.discard(project, data.token, approval_session(request))
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None
        except OSError:
            raise HTTPException(503, "Tool audit is unavailable") from None

    @app.post("/api/tools/stop/all", status_code=204)
    async def stop():
        broker.stop()
