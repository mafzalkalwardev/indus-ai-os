"""Owner-local manual approval endpoints for registered tools."""

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as PathParam
from pydantic import BaseModel, Field

from indus.tool_broker import APPROVAL_SECONDS, PROJECT, ToolBroker
from indus.tool_providers import ToolDenied, ToolInput


Project = Annotated[str, PathParam(pattern=PROJECT)]


class Approval(BaseModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{32}$")


def install_tools(app: FastAPI, home: Path, data: Path):
    broker = ToolBroker(home, data)

    @app.get("/api/tools/{project}")
    async def tools(project: Project):
        try:
            return {"actions": broker.permitted(project), "stopped": broker.stopped}
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None

    @app.post("/api/tools/{project}/propose")
    async def propose(project: Project, data: ToolInput):
        try:
            token, preview = broker.prepare(project, data)
            return {"token": token, "expires_in_seconds": APPROVAL_SECONDS, "preview": preview}
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None
        except OSError:
            raise HTTPException(503, "Tool audit is unavailable") from None

    @app.post("/api/tools/{project}/execute")
    async def execute(project: Project, data: Approval):
        try:
            return await broker.execute(project, data.token)
        except ToolDenied as error:
            raise HTTPException(403, str(error)) from None
        except (ValueError, OSError, RuntimeError):
            raise HTTPException(422, "Tool could not complete the scoped operation") from None

    @app.post("/api/tools/stop/all", status_code=204)
    async def stop():
        broker.stop()
