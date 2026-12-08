"""Reviewed business actions and provider adapters."""

import asyncio
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
import json
import os
from pathlib import Path
import re
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit
from uuid import uuid4

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, model_validator

EMAIL = r"^[^@\s,;<>]+@[^@\s,;<>.]+(?:\.[^@\s,;<>.]+)+$"
MAX_RESPONSE = 128 * 1024


class BusinessError(ValueError):
    pass


class ProviderRejected(BusinessError):
    pass


class ProviderUncertain(BusinessError):
    pass


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Mail(Fields):
    kind: Literal["email.send"]
    recipient: str = Field(pattern=EMAIL, max_length=254)
    subject: str = Field(min_length=1, max_length=150, pattern=r"^[^\r\n]+$")
    text: str = Field(min_length=1, max_length=10000)


class Calendar(Fields):
    kind: Literal["calendar.create"]
    title: str = Field(min_length=1, max_length=150)
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def check_order(self):
        if self.end <= self.start:
            raise ValueError("End must follow start")
        return self


class Publish(Fields):
    kind: Literal["social.publish"]
    text: str = Field(min_length=1, max_length=500)
    visibility: Literal["public", "unlisted", "private"] = "private"
    scheduled_at: AwareDatetime | None = None
    in_reply_to_id: str | None = Field(default=None, pattern=r"^[0-9]{1,32}$")


class Contact(Fields):
    kind: Literal["crm.create_contact"]
    email: str = Field(pattern=EMAIL, max_length=254)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)


class Issue(Fields):
    kind: Literal["projects.create_issue"]
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(default="", max_length=10000)


class InvoiceLine(Fields):
    description: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=1, le=10000, strict=True)
    unit_minor: int = Field(ge=0, le=100_000_000, strict=True)


class Invoice(Fields):
    kind: Literal["invoice.draft"]
    customer: str = Field(min_length=1, max_length=120)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    items: list[InvoiceLine] = Field(min_length=1, max_length=25)


Operation = Annotated[Mail | Calendar | Publish | Contact | Issue | Invoice, Field(discriminator="kind")]
OPERATION = TypeAdapter(Operation)


class Account(Fields):
    kind: Literal["gmail", "google-calendar", "mastodon", "hubspot", "github"]
    credential_env: str = Field(pattern=r"^INDUS_INTEGRATION_[A-Z0-9_]+$")
    target: str = Field(default="", max_length=240)
    projects: list[str] = Field(default_factory=list, max_length=50)


PROVIDERS = {"email.send": "gmail", "calendar.create": "google-calendar", "social.publish": "mastodon",
             "crm.create_contact": "hubspot", "projects.create_issue": "github"}
ACCOUNTS = TypeAdapter(dict[str, Account])


def load_accounts(home: Path):
    try:
        path = home / "config" / "integration-policy.json"
        if path.stat().st_size > 65536:
            raise ValueError
        return ACCOUNTS.validate_json(path.read_bytes())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise BusinessError("Integration policy is invalid") from error


def authorization(home, config, project, kind, account_id, credentials=None):
    if not config.network_tools_enabled or not config.external_publish_enabled:
        raise BusinessError("External integration actions are disabled")
    account = load_accounts(home).get(account_id)
    if account is None or account.kind != PROVIDERS[kind] or project not in account.projects:
        raise BusinessError("Account is not approved for this project and operation")
    token = (os.environ if credentials is None else credentials).get(account.credential_env)
    if not token or not token.isascii() or any(character.isspace() for character in token):
        raise BusinessError("Approved account credentials are unavailable")
    return account, token


def invoice_draft(operation: Invoice):
    lines = [{**item.model_dump(), "total_minor": item.quantity * item.unit_minor} for item in operation.items]
    return {"customer": operation.customer, "currency": operation.currency, "items": lines,
            "total_minor": sum(item["total_minor"] for item in lines), "status": "draft"}


def provider_request(operation, account: Account, identifier: str):
    headers = {}
    if isinstance(operation, Mail):
        message = EmailMessage()
        message["To"] = operation.recipient
        message["Subject"] = operation.subject
        message.set_content(operation.text)
        return ("https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                {"raw": urlsafe_b64encode(message.as_bytes()).decode("ascii")}, headers)
    if isinstance(operation, Calendar):
        calendar = quote(account.target or "primary", safe="")
        return (f"https://www.googleapis.com/calendar/v3/calendars/{calendar}/events",
                {"id": identifier, "summary": operation.title, "start": {"dateTime": operation.start.isoformat()},
                 "end": {"dateTime": operation.end.isoformat()}}, headers)
    if isinstance(operation, Publish):
        origin = urlsplit(account.target)
        if origin.scheme != "https" or not origin.hostname or origin.username is not None or (
            origin.path not in ("", "/") or origin.query or origin.fragment or origin.port not in (443, None)
        ):
            raise BusinessError("Mastodon account must specify an HTTPS server origin")
        payload = {"status": operation.text, "visibility": operation.visibility}
        if operation.in_reply_to_id:
            payload["in_reply_to_id"] = operation.in_reply_to_id
        if operation.scheduled_at is not None:
            if operation.scheduled_at <= datetime.now(UTC) + timedelta(minutes=5):
                raise BusinessError("Choose a publishing time more than five minutes ahead")
            payload["scheduled_at"] = operation.scheduled_at.isoformat()
        return (f"https://{origin.netloc}/api/v1/statuses", payload, {"Idempotency-Key": identifier})
    if isinstance(operation, Contact):
        return ("https://api.hubapi.com/crm/v3/objects/contacts",
                {"properties": {"email": operation.email, "firstname": operation.first_name,
                                "lastname": operation.last_name}}, headers)
    if isinstance(operation, Issue):
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", account.target):
            raise BusinessError("GitHub account must specify owner/repository")
        return (f"https://api.github.com/repos/{account.target}/issues",
                {"title": operation.title, "body": operation.body},
                {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"})
    raise BusinessError("Provider operation unavailable")


async def call_provider(url, payload, headers, token, *, transport=None):
    try:
        async with asyncio.timeout(15):
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, transport=transport) as client:
                async with client.stream("POST", url, json=payload, headers={
                    **headers, "Authorization": "Bearer " + token, "Accept-Encoding": "identity",
                }) as response:
                    if response.status_code in {400, 401, 403, 404, 405, 409, 422, 429}:
                        raise ProviderRejected("Provider rejected the request")
                    if not response.is_success:
                        raise ProviderUncertain("Provider outcome needs reconciliation")
                    if response.headers.get("content-encoding", "identity") != "identity":
                        raise ProviderUncertain("Unexpected compressed provider response")
                    body = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        body.extend(chunk)
                        if len(body) > MAX_RESPONSE:
                            raise ProviderUncertain("Provider response exceeded its limit")
        identifier = json.loads(body)["id"]
        if isinstance(identifier, bool) or not isinstance(identifier, (int, str)) or not str(identifier):
            raise ProviderUncertain("Provider identifier needs reconciliation")
        return {"provider_id": str(identifier)[:200]}
    except (httpx.HTTPError, TimeoutError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ProviderUncertain("Provider outcome needs reconciliation") from error


class IntegrationLedger:
    def __init__(self, store):
        self.store = store
        with store.connect(write=True) as db:
            db.execute("UPDATE integrations SET status = 'uncertain' WHERE status = 'sending'")

    @staticmethod
    def decode(row):
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        result["result"] = json.loads(result["result"]) if result["result"] else None
        return result

    @staticmethod
    def row(db, project, identifier):
        row = db.execute("SELECT * FROM integrations WHERE project = ? AND id = ?",
                         (project, identifier)).fetchone()
        if row is None:
            raise KeyError(identifier)
        return row

    def get(self, project, identifier):
        with self.store.connect() as db:
            return self.decode(self.row(db, project, identifier))

    def list(self, project):
        with self.store.connect() as db:
            return [self.decode(row) for row in db.execute(
                "SELECT * FROM integrations WHERE project = ? ORDER BY rowid DESC LIMIT 25", (project,),
            )]

    def report(self, project):
        with self.store.connect() as db:
            rows = db.execute("SELECT kind, status, count(*) AS count FROM integrations WHERE project = ? "
                              "GROUP BY kind, status ORDER BY kind, status", (project,))
            return [dict(row) for row in rows]

    def propose(self, project, key, account, operation):
        data = operation.model_dump_json()
        identifier = uuid4().hex
        with self.store.connect(write=True) as db:
            existing = db.execute("SELECT * FROM integrations WHERE project = ? AND request_key = ?",
                                  (project, key)).fetchone()
            if existing:
                previous = OPERATION.validate_json(existing["payload"])
                if (existing["account"], previous) != (account, operation):
                    raise BusinessError("Idempotency key already belongs to another proposal")
                return self.decode(existing)
            db.execute(
                """INSERT INTO integrations (id, project, request_key, account, kind, payload, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'proposal')""",
                (identifier, project, key, account, operation.kind, data),
            )
            return self.decode(self.row(db, project, identifier))

    def transition(self, project, identifier, before, after, result=None):
        with self.store.connect(write=True) as db:
            row = self.row(db, project, identifier)
            if row["status"] != before:
                raise BusinessError("Action state has already changed")
            db.execute("UPDATE integrations SET status = ?, result = ? WHERE id = ?",
                       (after, json.dumps(result) if result is not None else None, identifier))
            return self.decode(self.row(db, project, identifier))
