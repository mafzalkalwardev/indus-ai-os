"""REST endpoints for approved local workflow tasks and schedules."""

import time
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from indus.tasks import RECIPES, ROLES, TaskConflict, TaskQueue


Project = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Identifier = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
Recipe = Literal["host-report", "memory-report", "workspace-report"]


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    recipe: Recipe
    key: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")


class ScheduleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    recipe: Recipe
    interval_seconds: int = Field(ge=60, le=30 * 24 * 60 * 60)
    approved: Literal[True]


def install_tasks(app: FastAPI, queue: TaskQueue):
    @app.exception_handler(TaskConflict)
    async def conflict(_request: Request, error: TaskConflict):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.get("/api/workflows")
    def recipes():
        return [{"id": name, "steps": [ROLES[step] for step in parts]} for name, parts in RECIPES.items()]

    @app.get("/api/projects/{project}/tasks")
    def jobs(project: Project):
        return queue.list(project)

    @app.post("/api/projects/{project}/tasks", status_code=201)
    def submit(project: Project, data: TaskInput):
        return queue.submit(project, data.recipe, data.key)

    @app.get("/api/projects/{project}/tasks/{job}")
    def task(project: Project, job: Identifier):
        try:
            return queue.get(project, job)
        except KeyError:
            raise HTTPException(404, "Task not found") from None

    @app.post("/api/projects/{project}/tasks/{job}/{action}")
    async def transition(project: Project, job: Identifier, action: Literal["approve", "cancel"]):
        try:
            result = queue.transition(project, job, "queued" if action == "approve" else "cancelled")
            queue.changed.set()
            return result
        except KeyError:
            raise HTTPException(404, "Task not found") from None

    @app.get("/api/projects/{project}/schedules")
    def schedules(project: Project):
        return queue.schedules(project)

    @app.post("/api/projects/{project}/schedules", status_code=201)
    def schedule(project: Project, data: ScheduleInput):
        return queue.schedule(project, data.recipe, data.interval_seconds, int(time.time()))

    @app.delete("/api/projects/{project}/schedules/{identifier}", status_code=204)
    def disable(project: Project, identifier: Identifier):
        try:
            queue.disable_schedule(project, identifier)
        except KeyError:
            raise HTTPException(404, "Schedule not found") from None
