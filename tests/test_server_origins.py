import logging

import pytest
import uvicorn
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from asp_chef_cli.cli import app as cli
from asp_chef_cli.server.main import app
from asp_chef_cli.server.origins import ENVIRONMENT_VARIABLE, RefuseOtherOrigins, allowed_origins, parse_origin

URL = "/dumbo/template/core-template/"
PREFLIGHT = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize("origin", ["http://localhost:5188", "https://asp-chef.alviano.net"])
def test_pages_of_asp_chef_are_accepted(client, origin):
    preflight = client.options(URL, headers={"Origin": origin, **PREFLIGHT})
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    reply = client.post(URL, json={}, headers={"Origin": origin})
    assert "@dumbo/transitive closure" in reply.json()
    assert reply.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", ["https://example.com", "http://localhost:5200", "null", "https://asp-chef.alviano.net.example.com", ""])
def test_other_pages_are_refused_also_without_a_preflight(client, origin):
    assert client.options(URL, headers={"Origin": origin, **PREFLIGHT}).status_code == 403
    reply = client.post(URL, content="{}", headers={"Origin": origin, "Content-Type": "text/plain"})
    assert reply.status_code == 403
    assert "@dumbo" not in reply.text


def test_requests_without_origin(client):
    assert client.post(URL, json={}).status_code == 200     # not of a web page
    assert client.get("/dumbo/ollama/api/tags", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_refused_pages_are_reported_once(caplog):
    async def nothing(*_):
        pass

    client = TestClient(RefuseOtherOrigins(nothing, []))
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        for origin in ("http://localhost:5200", "http://localhost:5200", "null"):
            client.get("/", headers={"Origin": origin})
    assert [record.getMessage() for record in caplog.records] == [
        "Refused the requests of the page 'http://localhost:5200': if you trust it, restart the server with --allow-origin http://localhost:5200",
        "Refused the requests of the page 'null': it cannot be allowed",
    ]


@pytest.mark.parametrize("text,origin", [
    ("http://localhost:5200/", "http://localhost:5200"), ("HTTPS://Example.com:443", "https://example.com"), ("http://[::1]:5200", "http://[::1]:5200")])
def test_origins_are_written_as_browsers_do(text, origin):
    assert parse_origin(text) == origin


@pytest.mark.parametrize("text", ["*", "http://*", "localhost:5200", "https://example.com/page", "file:///a", "http://a b", ""])
def test_wrong_origins(text):
    with pytest.raises(ValueError):
        parse_origin(text)
    assert CliRunner().invoke(cli, ["server", "--allow-origin", text]).exit_code == 2


def test_option(monkeypatch):
    monkeypatch.setenv(ENVIRONMENT_VARIABLE, "")
    monkeypatch.setattr(uvicorn, "run", lambda *_, **__: None)
    result = CliRunner().invoke(cli, ["server", "--allow-origin", "http://localhost:5200/", "--allow-origin", "http://localhost:3000"])
    assert result.exit_code == 0
    assert allowed_origins()[-2:] == ["http://localhost:5200", "http://localhost:3000"]
