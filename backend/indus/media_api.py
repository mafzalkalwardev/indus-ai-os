"""Opt-in single-slot media workflows."""

import asyncio
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from indus.media import MAX_MEDIA, MAX_OUTPUT, MediaError, MediaStudio, extract_text, valid_media
from indus.voice import while_connected


class GenerationInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


def install_media(app: FastAPI, studio: MediaStudio):
    slot = asyncio.Lock()

    @app.exception_handler(MediaError)
    async def media_error(_request: Request, error: MediaError):
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.get("/api/media/capabilities")
    async def caps():
        return await studio.capabilities()

    @app.post("/api/media/transform/{operation}")
    async def transform(request: Request, operation: Literal["thumbnail", "audio", "clip", "document", "ocr", "describe"],
                        prompt: Annotated[str, Query(max_length=4000)] = "Describe the visible content."):
        if slot.locked():
            raise HTTPException(409, "A media operation is already running")
        async with slot:
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > MAX_MEDIA:
                    raise HTTPException(413, "Media uploads are limited to 8 MiB")
                data.extend(chunk)
            content = bytes(data)
            kind = request.headers.get("content-type", "").split(";", 1)[0]
            if operation == "document":
                return {"text": await run_in_threadpool(extract_text, content, kind)}
            if operation == "ocr":
                return {"text": await while_connected(request, studio.ocr(content, kind))}
            if operation == "describe":
                if studio.vision is None:
                    raise HTTPException(503, "A vision provider is unavailable")
                if kind not in {"image/png", "image/jpeg"}:
                    raise MediaError("Vision input must be PNG or JPEG")
                normalized, mime = await while_connected(request, studio.transform("thumbnail", content, kind))
                try:
                    text = await while_connected(
                        request, asyncio.wait_for(studio.vision.describe(normalized, mime, prompt), timeout=60),
                    )
                except TimeoutError as error:
                    raise MediaError("Vision processing timed out") from error
                return {"text": text[:10000]}
            processed, media_type = await while_connected(request, studio.transform(operation, content, kind))
            return Response(processed, media_type=media_type)

    @app.post("/api/media/generate")
    async def generate(request: Request, data: GenerationInput):
        if studio.generation is None:
            raise HTTPException(503, "A generation provider is unavailable")
        if slot.locked():
            raise HTTPException(409, "A media operation is already running")
        async with slot:
            try:
                image = await while_connected(
                    request, asyncio.wait_for(studio.generation.generate(data.prompt), timeout=60),
                )
            except TimeoutError as error:
                raise MediaError("Media generation timed out") from error
            if len(image) > MAX_OUTPUT:
                raise MediaError("Generated image exceeded the output limit")
            valid_media(image, "image/png")
            return Response(image, media_type="image/png")
