import asyncio

from fastapi.testclient import TestClient
import httpx
import pytest

from indus.knowledge import KnowledgeError
from indus.main import create_app
from indus.research import fetch_document


class VectorFixture:
    identifier = "fixture-vector"

    def embed(self, text):
        return [1.0, .1] if "ocean" in text else [.1, 1.0]


def test_index_search_cite_restart_and_project_isolation(tmp_path):
    options = {"base_url": "http://127.0.0.1:8765"}
    client = TestClient(create_app(tmp_path, embedding_provider=VectorFixture()), **options)
    local = "/api/projects/local/knowledge"
    other = "/api/projects/private/knowledge"
    assert client.put("/api/projects/private", json={"name": "Private"}).status_code == 200
    document = {"title": "Tide reference", "text": "The ocean tide varies with the moon.",
                "source": "https://example.invalid/tides", "filename": "tides.md"}
    created = client.post(local, json=document)
    assert created.status_code == 201, created.text
    item = created.json()
    assert client.post(local, json=document).json()["id"] == item["id"]
    duplicate = client.post(local, json={**document, "source": "https://example.invalid/alternate"}).json()
    assert duplicate["id"] != item["id"]
    assert client.post(other, json={"title": "Private note", "text": "Secret tide forecast"}).status_code == 201
    assert client.get(other + "/" + item["id"]).status_code == 404
    assert client.delete(other + "/" + item["id"]).status_code == 404
    assert client.post(local, json={**document, "source": "javascript:alert(1)"}).status_code == 422
    assert client.post(local, json={**document, "filename": "../unsafe"}).status_code == 422
    assert client.post(local + "/web", json={"title":"Blocked", "url":"https://example.invalid"}).status_code == 403
    client = TestClient(create_app(tmp_path, embedding_provider=VectorFixture()), **options)
    result = client.get(local + "/report", params={"q": 'ocean tide'}).json()["citations"]
    assert len(result) == 2 and {x["citation"] for x in result} == {1, 2}
    assert result[0]["sha256"] == item["sha256"]
    assert all("ocean tide" in match["excerpt"] for match in result)
    assert client.get(local + "/search", params={"q": 'Secret OR tide*'}).json() == []
    assert client.delete(local + "/" + item["id"]).status_code == 204
    assert len(client.get(local + "/search", params={"q": "tide"}).json()) == 1


class Body(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'<section>Evidence for tides.</section><script>hidden()</script><p>Additional measurements.</p>'


def test_research_resolves_public_ip_pins_sni_and_rejects_redirects():
    async def run():
        hits = []

        async def public(host):
            assert host == "research.example"
            return ["93.184.216.34"]

        async def private(_host):
            return ["93.184.216.34", "127.0.0.1"]

        def response(request):
            hits.append(request.url)
            assert request.url.host == "93.184.216.34"
            assert request.headers["host"] == "research.example"
            assert request.extensions["sni_hostname"] == "research.example"
            if request.url.path == "/redirect":
                return httpx.Response(302, headers={"Location": "https://private.example/"})
            return httpx.Response(200, headers={"Content-Type":"text/html"}, stream=Body())

        origin = "https://research.example"
        transport = httpx.MockTransport(response)
        extracted = await fetch_document(origin + "/tides", [origin], resolver=public, transport=transport)
        assert extracted == "Evidence for tides.\nAdditional measurements."
        with pytest.raises(KnowledgeError, match="exclusively"):
            await fetch_document(origin + "/private", [origin], resolver=private, transport=transport)
        with pytest.raises(KnowledgeError, match="could not be read"):
            await fetch_document(origin + "/redirect", [origin], resolver=public, transport=transport)
        with pytest.raises(KnowledgeError, match="approved"):
            await fetch_document(origin, [], resolver=public, transport=transport)
        assert len(hits) == 2

    asyncio.run(run())
