"""REST endpoints for approved local workflow tasks and schedules."""

from contextlib import aclosing
import json
import time
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from indus.inference import InferenceError
from indus.tasks import RECIPES, ROLES, TaskConflict, TaskQueue
from indus.voice import while_connected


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


class PlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    goal: str = Field(min_length=1, max_length=400)
    key: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")


class PlanChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    recipe: Recipe | Literal["unsupported"]


async def select_recipe(manager, goal):
    prompt = (
        'Select one read-only workflow from the options. Return exactly JSON with one "recipe" field. '
        'Options: "host-report" for hardware, "memory-report" for conversation metadata, '
        '"workspace-report" for both, or "unsupported" for any other request. Goal: '
        + json.dumps(goal, ensure_ascii=False)
    )
    output = ""
    async with aclosing(manager.stream(prompt, 48, chat=([], prompt), require_chat_template=True)) as completion:
        async for chunk in completion:
            output += chunk
            if len(output) > 256:
                raise HTTPException(422, "The model did not provide a valid workflow choice")
    try:
        choice = PlanChoice.model_validate_json(output).recipe
    except ValueError as error:
        raise HTTPException(422, "The model did not provide a valid workflow choice") from error
    if choice not in RECIPES:
        raise HTTPException(422, "The request has no approved local workflow")
    return choice


def install_tasks(app: FastAPI, queue: TaskQueue, owner, inference_slot, manager_factory):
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

    @app.post("/api/projects/{project}/tasks/plan", status_code=201)
    async def plan(project: Project, request: Request, data: PlanInput):
        if not owner.enabled:
            raise HTTPException(403, "Local planning requires owner authentication")
        if not data.goal.strip():
            raise HTTPException(422, "Enter a goal")
        if inference_slot.locked():
            raise HTTPException(409, "An inference request is already running")
        async with inference_slot:
            try:
                manager = await run_in_threadpool(manager_factory)
                recipe = await while_connected(request, select_recipe(manager, data.goal))
            except InferenceError as error:
                raise HTTPException(503, str(error)) from None
        return await run_in_threadpool(queue.submit, project, recipe, data.key)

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
