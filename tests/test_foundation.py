import asyncio
import json
from pathlib import Path

import httpx
import pytest

from indus.config import RuntimeConfig, load_config, resolve_home
from indus.main import create_app


def test_health():
    async def get_health():
        transport = httpx.ASGITransport(app=create_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/health")

    response = asyncio.run(get_health())
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_checkout_defaults_match_packaged_defaults(monkeypatch, tmp_path):
    monkeypatch.delenv("INDUS_HOME", raising=False)
    monkeypatch.chdir(tmp_path)
    checkout = resolve_home()
    assert checkout == Path(__file__).resolve().parents[1]
    assert load_config(checkout) == RuntimeConfig()


def test_explicit_home_overrides_environment(monkeypatch, tmp_path):
    env_home = tmp_path / "environment"
    explicit = tmp_path / "portable home"
    monkeypatch.setenv("INDUS_HOME", str(env_home))
    assert resolve_home() == env_home
    assert resolve_home(explicit) == explicit
    assert load_config(explicit).data_path(explicit) == explicit / "runtime-data"


def test_configured_paths(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    config_file = config_dir / "runtime-defaults.json"
    config_file.write_text(json.dumps({"data_root": "data/shared", "port": 9876}))
    config = load_config(tmp_path)
    assert config.port == 9876
    assert config.data_path(tmp_path) == tmp_path / "data" / "shared"
    absolute = tmp_path / "external"
    config_file.write_text(json.dumps({"data_root": str(absolute)}))
    assert load_config(tmp_path).data_path(tmp_path) == absolute


@pytest.mark.parametrize("contents", [
    "{", '{"bind":"0.0.0.0"}', '{"bind":"::"}', '{"port":0}',
    '{"port":"8765"}', '{"unknown":true}', '{"data_root":""}',
])
def test_invalid_config_fails_closed(tmp_path, contents):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "runtime-defaults.json").write_text(contents)
    with pytest.raises(ValueError, match="Invalid runtime config"):
        load_config(tmp_path)
