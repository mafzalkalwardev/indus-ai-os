"""Runtime inspection and execution of approved declarative plugins."""

from typing import Annotated

from fastapi import FastAPI, HTTPException, Path
from pydantic import BaseModel, Field

from indus.maintenance import IDENTIFIER, Maintenance, MaintenanceError


class PluginInput(BaseModel):
    text: str = Field(max_length=4000)


def install_maintenance(app: FastAPI, data_path):
    manager = Maintenance(data_path)

    @app.get("/api/maintenance")
    def registered():
        try:
            return manager.state()
        except (OSError, ValueError):
            raise HTTPException(503, "Maintenance registry is unavailable") from None

    @app.post("/api/maintenance/plugins/{identifier}/run")
    def run_plugin(identifier: Annotated[str, Path(pattern=IDENTIFIER)], data: PluginInput):
        try:
            return {"text": manager.run_plugin(identifier, data.text)}
        except MaintenanceError as error:
            raise HTTPException(422, str(error)) from None
