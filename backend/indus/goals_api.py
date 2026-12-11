"""Project-scoped goal submission, control and evidence inspection."""

from typing import Annotated, Literal

from fastapi import HTTPException, Path, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from indus.agent_roles import ROLES
from indus.goal_planner import InvalidPlan, propose
from indus.goals import GoalConflict, GoalIntent, GoalSpec, Step
from indus.inference import InferenceError
from indus.voice import while_connected

Project = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Identifier = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["approve", "pause", "resume", "cancel", "verify-pass", "verify-fail"]
    revision: int = Field(ge=0)


class PlanEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)
    steps: list[Step] = Field(min_length=1, max_length=12)


class Replan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)
    feedback: str = Field(min_length=1, max_length=400, pattern=r"\S")
    use_context: bool = False


class GoalPlanInput(GoalIntent):
    use_context: bool = False


def install_goals(app, goals, owner, inference_slot, manager_factory, context_memory=None):
    def require_owner():
        if not owner.enabled:
            raise HTTPException(403, "Initialize owner authentication to use persistent goals")

    @app.get("/api/agent-roles")
    def agent_roles():
        require_owner()
        return [role.public(identifier) for identifier, role in ROLES.items()]

    @app.get("/api/projects/{project}/goals")
    def listing(project: Project):
        require_owner()
        return goals.list(project)

    @app.post("/api/projects/{project}/goals", status_code=201)
    def submit(project: Project, spec: GoalSpec):
        require_owner()
        return goals.submit(project, spec)

    @app.post("/api/projects/{project}/goals/plan", status_code=201)
    async def plan(project: Project, request: Request, data: GoalPlanInput):
        require_owner()
        intent = GoalIntent.model_validate(data.model_dump(exclude={"use_context"}))
        if inference_slot.locked():
            raise HTTPException(409, "An inference request is already running")
        async with inference_slot:
            try:
                manager = await run_in_threadpool(manager_factory)
                project_context = None
                if data.use_context:
                    if context_memory is None:
                        raise HTTPException(403, "Curated project context is unavailable")
                    query = " ".join([intent.objective, *intent.criteria])
                    project_context = await run_in_threadpool(context_memory.context, project, query)
                spec = await while_connected(
                    request, propose(manager, intent, project_context=project_context),
                )
            except InvalidPlan as error:
                raise HTTPException(422, str(error)) from None
            except InferenceError as error:
                raise HTTPException(503, str(error)) from None
        return await run_in_threadpool(goals.submit, project, spec)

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

    @app.put("/api/projects/{project}/goals/{identifier}/plan")
    def replace_steps(project: Project, identifier: Identifier, data: PlanEdit):
        require_owner()
        try:
            return goals.replace_steps(project, identifier, data.revision, data.steps)
        except GoalConflict as error:
            raise HTTPException(409, str(error)) from None
        except KeyError:
            raise HTTPException(404, "Goal not found") from None
        except ValueError:
            raise HTTPException(422, "Check plan dependencies and the goal's allowed capabilities") from None

    @app.post("/api/projects/{project}/goals/{identifier}/replan")
    async def replan(project: Project, identifier: Identifier, data: Replan, request: Request):
        require_owner()
        if inference_slot.locked():
            raise HTTPException(409, "An inference request is already running")
        async with inference_slot:
            try:
                spec, execution = await run_in_threadpool(goals.reserve_replan, project, identifier, data.revision)
                manager = await run_in_threadpool(manager_factory)
                context = {**execution, "previous_steps": [step.model_dump() for step in spec.steps],
                           "feedback": data.feedback}
                if data.use_context:
                    if context_memory is None:
                        raise HTTPException(403, "Curated goal context is unavailable")
                    query = " ".join([spec.objective, *spec.criteria, data.feedback])
                    context["untrusted_goal_memory"] = await run_in_threadpool(
                        context_memory.context, project, query, goal_id=identifier,
                    )
                revised = await while_connected(request, propose(manager, spec, revision_context=context))
                return await run_in_threadpool(
                    goals.replace_steps, project, identifier, data.revision, revised.steps, model_replan=True,
                )
            except GoalConflict as error:
                raise HTTPException(409, str(error)) from None
            except KeyError:
                raise HTTPException(404, "Goal not found") from None
            except InvalidPlan as error:
                raise HTTPException(422, str(error)) from None
            except InferenceError as error:
                raise HTTPException(503, str(error)) from None

    @app.post("/api/goals/emergency-stop")
    def stop():
        require_owner()
        goals.emergency_stop()
        return {"paused": True}
