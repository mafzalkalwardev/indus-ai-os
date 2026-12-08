"""Owner-approved, resumable transfers into portable model storage."""

import asyncio
from contextlib import asynccontextmanager
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import shutil
import stat

import httpx

from indus.inference import InferenceError
from indus.inference.managed import MIN_DISK_BYTES
from indus.inference.manifest import DownloadSource, Model
from indus.maintenance import publish
from indus.research import resolve_addresses
from indus.tool_providers import checked_path


CHUNK = 256 * 1024
STRONG_TAG = re.compile(r'"[!#-~]{0,200}"', re.ASCII)
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}", re.ASCII)


def source_url(value: str):
    try:
        url = httpx.URL(value)
    except (httpx.InvalidURL, ValueError) as error:
        raise InferenceError("Model source URL is invalid") from error
    if (url.scheme != "https" or not HOST.fullmatch(url.host) or url.port not in {None, 443}
            or url.userinfo or url.fragment):
        raise InferenceError("Model sources must use HTTPS DNS hosts without credentials")
    return url


@asynccontextmanager
async def upstream(client, source: DownloadSource, headers, resolver):
    url = source_url(source.url)
    allowed = {url.host, *source.redirect_hosts}
    for _ in range(6):
        if url.host not in allowed:
            raise InferenceError("Model download redirect host was not approved")
        addresses = [ipaddress.ip_address(value) for value in await resolver(url.host)]
        if not addresses or any(not value.is_global or value.is_multicast for value in addresses):
            raise InferenceError("Model sources must resolve exclusively to public addresses")
        address = addresses[0]
        pin = url.copy_with(host=f"[{address}]" if address.version == 6 else str(address))
        client.cookies.clear()
        async with client.stream("GET", pin, headers={**headers, "Host": url.host, "Accept-Encoding": "identity"},
                                 extensions={"sni_hostname": url.host}) as response:
            if response.status_code in {301, 302, 303, 307, 308} and "location" in response.headers:
                url = source_url(str(url.join(response.headers["location"])))
                continue
            yield response
            return
    raise InferenceError("Model download exceeded the redirect limit")


def file_size(path: Path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise InferenceError("Model transfer files must be private regular files")
    return info.st_size


def storage_check(path: Path, remaining: int):
    if shutil.disk_usage(path).free - remaining < MIN_DISK_BYTES:
        raise InferenceError("The model download would exceed the 10 GiB free storage floor")


def model_destination(home: Path, data: Path, model: Model):
    artifact = Path(model.artifact)
    if artifact.is_absolute() or artifact.suffix.lower() != ".gguf" or ".." in artifact.parts:
        raise InferenceError("Select a relative GGUF path inside runtime storage")
    try:
        relative = (home / artifact).relative_to(data)
    except ValueError as error:
        raise InferenceError("Select a relative GGUF path inside runtime storage") from error
    return checked_path(data, relative.as_posix())


async def artifact_matches(path: Path, size: int, expected: str):
    if file_size(path) != size:
        return False
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            return False
        digest = hashlib.sha256(b"GGUF")
        while block := stream.read(CHUNK):
            digest.update(block)
            await asyncio.sleep(0)
    return digest.hexdigest() == expected


def saved_validator(path: Path):
    size = file_size(path)
    if size is None or size > 202:
        return ""
    try:
        tag = path.read_bytes().decode("ascii")
    except UnicodeError:
        return ""
    return tag if STRONG_TAG.fullmatch(tag) else ""


async def receive(client, source, part, journal, report, resolver):
    total = source.size_bytes
    current = file_size(part) or 0
    tag = saved_validator(journal)
    offset = current if 0 < current < total and tag else 0
    headers = {"Range": f"bytes={offset}-", "If-Range": tag} if offset else {}
    storage_check(part.parent, max(0, total - current))
    report(offset, "downloading")
    async with upstream(client, source, headers, resolver) as response:
        incoming_tag = response.headers.get("etag", "")
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise InferenceError("Compressed model transfer responses are unavailable")
        if response.status_code == 200:
            offset = 0
            storage_check(part.parent, max(0, total - current))
        elif (response.status_code != 206 or not offset or incoming_tag != tag
              or response.headers.get("content-range") != f"bytes {offset}-{total - 1}/{total}"):
            raise InferenceError("Model source did not return the expected response or byte range")
        length = response.headers.get("content-length")
        if length is not None and length != str(total - offset):
            raise InferenceError("Model source returned an unexpected content length")
        with part.open("ab" if offset else "wb") as output:
            if not offset:
                journal.unlink(missing_ok=True)
                if STRONG_TAG.fullmatch(incoming_tag):
                    publish(journal, incoming_tag.encode("ascii"))
            received = offset
            report(received, "downloading")
            async for chunk in response.aiter_raw(CHUNK):
                if received + len(chunk) > total:
                    raise InferenceError("Model source exceeded the approved byte count")
                storage_check(part.parent, len(chunk))
                output.write(chunk)
                received += len(chunk)
                report(received, "downloading")
            if received != total:
                raise InferenceError("Model download ended before the approved byte count")
            output.flush()
            os.fsync(output.fileno())


async def transfer(home, data, model, report, *, transport=None, resolver=resolve_addresses):
    source = model.download
    if source is None or model.sha256 is None or not model.license:
        raise InferenceError("The model requires an approved source, license and checksum")
    destination = model_destination(home, data, model)
    if file_size(destination) is not None:
        if await artifact_matches(destination, source.size_bytes, model.sha256):
            report(source.size_bytes, "completed")
            return
        raise InferenceError("An existing model artifact failed its approved checks")
    destination.parent.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{destination.name}\0{source.url}\0{model.sha256}".encode()).hexdigest()[:40]
    part = checked_path(destination.parent, f".indus-{key}.part")
    journal = checked_path(destination.parent, f".indus-{key}.etag")
    async with asyncio.timeout(600):
        if file_size(part) != source.size_bytes:
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, transport=transport,
                                         timeout=30, limits=httpx.Limits(max_keepalive_connections=0)) as client:
                await receive(client, source, part, journal, report, resolver)
        report(source.size_bytes, "verifying")
        if not await artifact_matches(part, source.size_bytes, model.sha256):
            part.unlink()
            journal.unlink(missing_ok=True)
            raise InferenceError("Model artifact failed its approved size, signature or checksum")
        if file_size(destination) is not None:
            raise InferenceError("The destination changed while the model downloaded")
        part.replace(destination)
        journal.unlink(missing_ok=True)
        report(source.size_bytes, "completed")


class ModelTransfers:
    def __init__(self, home, data, *, transport=None, resolver=resolve_addresses):
        self.home = home
        self.data = data
        self.transport = transport
        self.resolver = resolver
        self.task: asyncio.Task | None = None
        self.status = {"state": "idle"}

    def start(self, model: Model):
        if self.task is not None and not self.task.done():
            raise InferenceError("A model download is already running")
        if model.download is None or not model.license or not model.sha256:
            raise InferenceError("The model requires an approved source, license and checksum")
        source_url(model.download.url)
        self.status = {"state": "starting", "model": model.id, "received": 0, "total": model.download.size_bytes}
        self.task = asyncio.create_task(self.run(model))
        return self.status

    def report(self, received, state):
        self.status = {**self.status, "received": received, "state": state}

    async def run(self, model: Model):
        try:
            await transfer(self.home, self.data, model, self.report, transport=self.transport, resolver=self.resolver)
        except InferenceError as error:
            self.status = {**self.status, "state": "failed", "error": str(error)}
        except (OSError, ValueError, RuntimeError, httpx.HTTPError):
            self.status = {**self.status, "state": "failed", "error": "Model transfer failed within local storage or network policy"}

    async def stop(self):
        task = self.task
        if task is None or task.done():
            return self.status
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            self.status = {**self.status, "state": "cancelled"}
        return self.status
