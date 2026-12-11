"""Versioned, text-only disposable workspaces with explicit patch approval."""

import ast
from difflib import unified_diff
import json
from pathlib import PurePosixPath
import re
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_WORKSPACE_BYTES = 128 * 1024
MAX_REVISIONS = 64
FieldText = Annotated[str, Field(max_length=32768)]
FieldPath = Annotated[str, Field(min_length=1, max_length=160)]
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


class WorkspaceConflict(ValueError):
    pass


def check_paths(paths):
    for path in paths:
        segments = path.split("/")
        if not all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,48}", part)
                   and not part.endswith(".") and part.split(".")[0].lower() not in RESERVED
                   for part in segments):
            raise ValueError("Workspace paths must be portable relative paths")
        if PurePosixPath(path).suffix not in {".py", ".txt", ".md"}:
            raise ValueError("Workspace supports Python and plain-text documents")
    if len({path.casefold() for path in paths}) != len(paths):
        raise ValueError("Workspace names must be unique across case-insensitive hosts")
    names = {PurePosixPath(path.casefold()) for path in paths}
    if any(parent in names for name in names for parent in name.parents):
        raise ValueError("A file path cannot also be a directory")


class WorkspaceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=80)
    files: dict[FieldPath, FieldText] = Field(min_length=1, max_length=24)
    editable: list[FieldPath] = Field(min_length=1, max_length=24)

    @field_validator("editable")
    @classmethod
    def validate_editable(cls, paths):
        check_paths(paths)
        return paths


class PatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    summary: str = Field(min_length=1, max_length=1000)
    edits: dict[FieldPath, FieldText] = Field(min_length=1, max_length=8)


def check_files(files):
    check_paths(list(files))
    if len(files) > 24 or sum(len(value.encode("utf-8")) for value in files.values()) > MAX_WORKSPACE_BYTES:
        raise WorkspaceConflict("Workspace exceeds its file or byte budget")


class DeveloperWorkspace:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def row(db, project, identifier):
        row = db.execute("SELECT * FROM developer_workspaces WHERE project=? AND id=?",
                         (project, identifier)).fetchone()
        if row is None:
            raise KeyError(identifier)
        return row

    @staticmethod
    def files(db, identifier, revision):
        row = db.execute("SELECT files FROM developer_revisions WHERE workspace=? AND revision=?",
                         (identifier, revision)).fetchone()
        if row is None:
            raise KeyError(revision)
        return json.loads(row["files"])

    @staticmethod
    def write_revision(db, identifier, revision, files, detail):
        if revision >= MAX_REVISIONS:
            raise WorkspaceConflict("Workspace revision limit reached")
        db.execute("INSERT INTO developer_revisions VALUES (?,?,?,?)",
                   (identifier, revision, json.dumps(files), detail))
        db.execute("UPDATE developer_workspaces SET revision=? WHERE id=?", (revision, identifier))

    def create(self, project, data):
        check_files(data.files)
        check_paths(list(set(data.files) | set(data.editable)))
        identifier = uuid4().hex
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO developer_workspaces (id,project,name,editable) VALUES (?,?,?,?)",
                       (identifier, project, data.name, json.dumps(data.editable)))
            self.write_revision(db, identifier, 0, data.files, "imported")
        return self.inspect(project, identifier)

    def list(self, project):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT id,name,revision FROM developer_workspaces WHERE project=? ORDER BY rowid DESC LIMIT 50",
                (project,)
            )]

    def inspect(self, project, identifier):
        with self.store.connect() as db:
            row = self.row(db, project, identifier)
            return dict(row) | {"editable": json.loads(row["editable"]),
                                "files": self.files(db, identifier, row["revision"])}

    def propose(self, project, identifier, base, patch):
        with self.store.connect(write=True) as db:
            row = self.row(db, project, identifier)
            if row["revision"] != base:
                raise WorkspaceConflict("Workspace changed; rebase the proposal")
            files = self.files(db, identifier, base)
            if not patch.edits.keys() <= set(json.loads(row["editable"])):
                raise WorkspaceConflict("Patch refers to an unauthorized path")
            check_files(files | patch.edits)
            diff = self.diff(files, patch.edits)
            if not diff:
                raise WorkspaceConflict("Patch made no changes")
            if db.execute("SELECT count(*) FROM developer_proposals WHERE workspace=?", (identifier,)).fetchone()[0] >= 64:
                raise WorkspaceConflict("Workspace proposal limit reached")
            proposal = uuid4().hex
            db.execute("INSERT INTO developer_proposals (id,workspace,base,edits,summary) VALUES (?,?,?,?,?)",
                       (proposal, identifier, base, json.dumps(patch.edits), patch.summary))
            return {"id": proposal, "base": base, "summary": patch.summary, "diff": diff}

    @staticmethod
    def diff(files, edits):
        return "".join(line for path, body in edits.items()
                       for line in unified_diff(files.get(path, "").splitlines(keepends=True),
                                                body.splitlines(keepends=True), "before/" + path, "after/" + path))

    def pending_patch(self, db, project, identifier, proposal):
        row = self.row(db, project, identifier)
        patch = db.execute("SELECT * FROM developer_proposals WHERE workspace=? AND id=?",
                           (identifier, proposal)).fetchone()
        if patch is None:
            raise KeyError(proposal)
        if patch["applied"] or patch["base"] != row["revision"]:
            raise WorkspaceConflict("Patch was consumed or its base revision changed")
        return patch

    def review(self, project, identifier, proposal):
        with self.store.connect() as db:
            patch = self.pending_patch(db, project, identifier, proposal)
            files = self.files(db, identifier, patch["base"])
            return {"id": proposal, "base": patch["base"], "summary": patch["summary"],
                    "diff": self.diff(files, json.loads(patch["edits"]))}

    def apply(self, project, identifier, proposal):
        with self.store.connect(write=True) as db:
            patch = self.pending_patch(db, project, identifier, proposal)
            base = patch["base"]
            self.write_revision(db, identifier, base + 1,
                                self.files(db, identifier, base) | json.loads(patch["edits"]),
                                f"approved patch {proposal}")
            db.execute("UPDATE developer_proposals SET applied=1 WHERE id=?", (proposal,))
        return self.inspect(project, identifier)

    def restore(self, project, identifier, revision, current):
        with self.store.connect(write=True) as db:
            row = self.row(db, project, identifier)
            if row["revision"] != current:
                raise WorkspaceConflict("Workspace changed before restore")
            self.write_revision(db, identifier, current + 1, self.files(db, identifier, revision),
                                f"restored revision {revision}")
        return self.inspect(project, identifier)

    def check(self, project, identifier):
        current = self.inspect(project, identifier)
        checks = []
        for path, text in current["files"].items():
            if path.endswith(".py"):
                try:
                    tree = ast.parse(text, filename=path)
                    compile(tree, path, "exec", dont_inherit=True)
                except (SyntaxError, ValueError, RecursionError) as error:
                    checks.append({"path": path, "passed": False, "line": getattr(error, "lineno", None),
                                   "message": getattr(error, "msg", "Python parser rejected the file")})
                else:
                    checks.append({"path": path, "passed": True})
        return {"revision": current["revision"], "check": "Python syntax", "files": checks}
