"""Owner-curated memory endpoints with project-checked source identifiers."""

from typing import Annotated

from fastapi import HTTPException, Path, Query
from fastapi.responses import JSONResponse

from indus.context_memory import ContextFull, IDENTIFIER, Note
from indus.memory import ConversationMissing

Project = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Identifier = Annotated[str, Path(pattern=IDENTIFIER)]


def install_context(app, memory, owner):
    prefix = "/api/projects/{project}/context"

    @app.exception_handler(ContextFull)
    async def full(_, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    def act(operation, *args):
        if not owner.enabled:
            raise HTTPException(403, "Initialize owner authentication to use curated context")
        try:
            return operation(*args)
        except (KeyError, ConversationMissing):
            raise HTTPException(404, "Context record or source not found") from None

    @app.get(prefix)
    def listing(project: Project, q: Annotated[str, Query(max_length=200)] = "",
                goal: Annotated[str | None, Query(pattern=IDENTIFIER)] = None):
        return act(memory.search, project, q, goal)

    @app.post(prefix, status_code=201)
    def put(project: Project, data: Note):
        return act(memory.put, project, data)

    @app.delete(prefix + "/{identifier}", status_code=204)
    def remove(project: Project, identifier: Identifier):
        act(memory.remove, project, identifier)

    @app.post(prefix + "/purge")
    def purge(project: Project):
        return {"removed": act(memory.purge, project)}

    @app.get(prefix + "/summary/{identifier}")
    def summary(project: Project, identifier: Identifier):
        return act(memory.summary, project, identifier)
