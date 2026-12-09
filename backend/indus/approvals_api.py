"""Project inbox for durable requests awaiting owner review."""

from typing import Annotated

from fastapi import HTTPException, Query

from indus.knowledge_api import Project


def install_approvals(app, store, owner):
    @app.get("/api/projects/{project}/approvals")
    def approvals(project: Project, offset: Annotated[int, Query(ge=0)] = 0):
        if not owner.enabled:
            raise HTTPException(403, "Initialize owner access to review pending approvals")
        with store.connect() as db:
            rows = db.execute(
                """SELECT 'goal' AS kind, id, json_extract(specification, '$.objective') AS title
                   FROM goals WHERE project = :project AND state = 'WAITING_FOR_APPROVAL'
                   UNION ALL
                   SELECT 'task', id, recipe FROM jobs WHERE project = :project AND status = 'approval'
                   UNION ALL
                   SELECT 'business', id, kind FROM integrations
                   WHERE project = :project AND status = 'proposal'
                   ORDER BY kind, title, id LIMIT 51 OFFSET :offset""",
                {"project": project, "offset": offset},
            ).fetchall()
        return {"items": [dict(row) for row in rows[:50]], "has_more": len(rows) > 50}
