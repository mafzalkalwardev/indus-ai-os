"""Opt-in, bounded import from approved HTTPS origins."""

import asyncio
from html.parser import HTMLParser
import ipaddress
import json
from pathlib import Path
import socket
from urllib.parse import urlsplit, urlunsplit

import httpx

from indus.knowledge import KnowledgeError, MAX_DOCUMENT


class VisibleText(HTMLParser):
    hidden = {"script", "style", "template", "noscript", "svg"}

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.hidden and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if self.skip == 0 and data.strip():
            self.parts.append(data.strip())


def allowed_origins(home: Path, project: str):
    try:
        policy = json.loads((home / "config" / "research-policy.json").read_bytes())
        origins = policy["approved_origins"].get(project, [])
        if not isinstance(origins, list) or len(origins) > 20 or not all(isinstance(x, str) for x in origins):
            raise ValueError
        return origins
    except FileNotFoundError:
        return []
    except (OSError, KeyError, AttributeError, ValueError) as error:
        raise KnowledgeError("Research origin policy is invalid") from error


async def resolve_addresses(host):
    loop = asyncio.get_running_loop()
    answers = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return [answer[4][0] for answer in answers]


async def fetch_document(url, origins, *, resolver=resolve_addresses, transport=None):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (
            not host or not host.isascii() or parsed.scheme != "https" or parsed.username is not None
            or parsed.password is not None or parsed.port not in (None, 443)
            or f"https://{host}" not in origins
        ):
            raise KnowledgeError("URL needs an approved HTTPS origin without credentials")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise KnowledgeError("Use an approved DNS hostname for HTTPS")
    except ValueError as error:
        if isinstance(error, KnowledgeError):
            raise
        raise KnowledgeError("Invalid research URL") from error

    try:
        async with asyncio.timeout(12):
            addresses = [ipaddress.ip_address(address) for address in await resolver(host)]
            if not addresses or any(not address.is_global or address.is_multicast for address in addresses):
                raise KnowledgeError("Research host did not resolve exclusively to public addresses")
            address = addresses[0]
            endpoint = f"[{address}]" if address.version == 6 else str(address)
            pinned = urlunsplit(("https", endpoint, parsed.path or "/", parsed.query, ""))
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, transport=transport) as client:
                async with client.stream(
                    "GET", pinned, headers={"Host": host, "Accept-Encoding": "identity"},
                    extensions={"sni_hostname": host},
                ) as response:
                    response.raise_for_status()
                    if response.headers.get("content-encoding", "identity") != "identity":
                        raise KnowledgeError("Compressed research responses are unavailable")
                    kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    if kind not in {"text/plain", "text/html", "text/markdown"}:
                        raise KnowledgeError("Research source must return text or HTML")
                    data = bytearray()
                    async for chunk in response.aiter_raw(chunk_size=8192):
                        data.extend(chunk)
                        if len(data) > MAX_DOCUMENT:
                            raise KnowledgeError("Research source exceeds the document limit")
    except (OSError, TimeoutError, httpx.HTTPError) as error:
        raise KnowledgeError("Research source could not be read within policy") from error
    text = data.decode("utf-8", errors="replace")
    if kind == "text/html":
        parser = VisibleText()
        parser.feed(text)
        return "\n".join(parser.parts)
    return text
