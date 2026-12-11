"""Approval, dispatch and reporting endpoints for project business actions."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, FastAPI, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from indus.integrations import (
    BusinessError, IntegrationLedger, Invoice, IssueList, OPERATION, Operation, ProviderRejected, ProviderUncertain,
    authorization, call_provider, invoice_draft, load_accounts, provider_request,
)
from indus.vault import RuntimeVault

Project = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Identifier = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    account: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,80}$")
    operation: Operation


def install_integrations(app: FastAPI, home, config, store, transport=None, credentials=None):
    ledger = IntegrationLedger(store)
    router = APIRouter(prefix="/api/projects/{project}/business")

    @app.exception_handler(BusinessError)
    async def invalid(_request: Request, error: BusinessError):
        return JSONResponse({"detail": str(error)}, status_code=409)

    def record(project, identifier):
        try:
            return ledger.get(project, identifier)
        except KeyError:
            raise HTTPException(404, "Business proposal not found") from None

    @router.get("/accounts")
    def accounts(project: Project):
        return [{"id": name, "kind": account.kind} for name, account in load_accounts(home).items()
                if project in account.projects]

    @router.get("/report")
    def report(project: Project):
        return ledger.report(project)

    @router.get("")
    def listing(project: Project):
        return ledger.list(project)

    @router.get("/{identifier}")
    def inspect(project: Project, identifier: Identifier):
        return record(project, identifier)

    @router.post("", status_code=201)
    def propose(project: Project, data: Proposal):
        if isinstance(data.operation, Invoice) == bool(data.account):
            raise BusinessError("Choose an approved account for an external action or leave it blank for an invoice")
        return ledger.propose(project, data.key, data.account, data.operation)

    @router.post("/{identifier}/approve")
    def approve(project: Project, identifier: Identifier):
        current = record(project, identifier)
        if current["status"] == "approved":
            return current
        return ledger.transition(project, identifier, "proposal", "approved")

    @router.post("/{identifier}/cancel")
    def cancel(project: Project, identifier: Identifier):
        current = record(project, identifier)
        if current["status"] == "cancelled":
            return current
        if current["status"] not in {"proposal", "approved"}:
            raise BusinessError("Only unsent proposals can be cancelled")
        return ledger.transition(project, identifier, current["status"], "cancelled")

    @router.post("/{identifier}/execute")
    async def execute(project: Project, identifier: Identifier):
        current = await run_in_threadpool(record, project, identifier)
        if current["status"] == "completed":
            return current
        if current["status"] != "approved":
            raise BusinessError("This action is unavailable or has not been approved")

        operation = OPERATION.validate_python(current["payload"])
        if isinstance(operation, Invoice):
            return await run_in_threadpool(
                ledger.transition, project, identifier, "approved", "completed", invoice_draft(operation),
            )

        # Validate permissions, account configuration and request before claiming.
        try:
            account, token = await run_in_threadpool(
                authorization, home, config, project, operation.kind, current["account"], credentials,
                read_only=isinstance(operation, IssueList),
            )
            url, payload, headers = provider_request(operation, account, identifier)
        except BusinessError as error:
            raise HTTPException(403, str(error)) from None
        except ValueError:
            raise HTTPException(422, "Provider request is invalid") from None
        await run_in_threadpool(ledger.transition, project, identifier, "approved", "sending")
        if isinstance(credentials, RuntimeVault) and not credentials.unlocked:
            await run_in_threadpool(ledger.transition, project, identifier, "sending", "approved")
            raise HTTPException(403, "The credential vault is locked")
        try:
            result = await call_provider(
                url, payload, headers, token, transport=transport,
                method="GET" if isinstance(operation, IssueList) else "POST",
                repository=account.target if isinstance(operation, IssueList) else None,
            )
        except ProviderRejected:
            return await run_in_threadpool(ledger.transition, project, identifier, "sending", "rejected")
        except ProviderUncertain:
            return await run_in_threadpool(ledger.transition, project, identifier, "sending", "uncertain")
        except asyncio.CancelledError:
            await run_in_threadpool(ledger.transition, project, identifier, "sending", "uncertain")
            raise
        return await run_in_threadpool(ledger.transition, project, identifier, "sending", "completed", result)

    app.include_router(router)
