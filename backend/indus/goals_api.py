"""Project-scoped goal submission, control and evidence inspection."""

from typing import Annotated, Literal

from fastapi import HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field

from indus.goals import GoalConflict, GoalSpec

Project = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Identifier = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["approve", "pause", "resume", "cancel", "verify-pass", "verify-fail"]
    revision: int = Field(ge=0)


def install_goals(app, goals, owner):
    def require_owner():
        if not owner.enabled:
            raise HTTPException(403, "Initialize owner authentication to use persistent goals")

    @app.get("/api/projects/{project}/goals")
    def listing(project: Project):
        require_owner()
        return goals.list(project)

    @app.post("/api/projects/{project}/goals", status_code=201)
    def submit(project: Project, spec: GoalSpec):
        require_owner()
        return goals.submit(project, spec)

    @app.get("/api/projects/{project}/goals/{identifier}")
    def inspect(project: Project, identifier: Identifier):
        require_owner()
        try:
            return goals.inspect(project, identifier)
        except KeyError:
            raise HTTPException(404, "Goal not found") from None

    @app.post("/api/projects/{project}/goals/{identifier}/transition")
    def transition(project: Project, identifier: Identifier, data: Action):
        require_owner()
        try:
            return goals.transition(project, identifier, data.action, data.revision)
        except GoalConflict as error:
            raise HTTPException(409, str(error)) from None
        except KeyError:
            raise HTTPException(404, "Goal not found") from None

    @app.post("/api/goals/emergency-stop")
    def stop():
        require_owner()
        goals.emergency_stop()
        return {"paused": True}
