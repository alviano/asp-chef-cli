import json

import pytest
from fastapi.testclient import TestClient

from asp_chef_cli.server.main import app
from asp_chef_cli.server.routers import dumbo, opa

client = TestClient(app)
SOLVERS = [("casper", "Casper"), ("pyqasp", "PyQASP")]


def script(path, code):
    path.write_text(f"#!/bin/bash\n{code}\n")
    path.chmod(0o755)
    return str(path)


def solve(name):
    return client.post(f"/dumbo/{name}/", json={"uuid": "test", "program": "a.", "enumerate": False, "timeout": 5}).json()


@pytest.fixture
def sdl(tmp_path, monkeypatch):
    """A server started in a folder next to that of SDL, whose compiler runs the given code."""
    (tmp_path / "SDL").mkdir()
    (tmp_path / "server").mkdir()
    monkeypatch.chdir(tmp_path / "server")

    def run(code):
        script(tmp_path / "SDL" / "run.sh", code)
        return client.post("/dumbo/sdl/", json={"program": "record A: id: int;", "minizinc": False}).json()
    return run


@pytest.mark.parametrize("name, label", SOLVERS)
def test_solver_models(name, label, tmp_path, monkeypatch):
    monkeypatch.setattr(dumbo, f"{name}_path", script(tmp_path / name, """echo '{"literals": ["a", "not b"]}'; exit 10"""))
    assert solve(name) == {"models": [["a"]]}


@pytest.mark.parametrize("name, label", SOLVERS)
def test_no_models_is_not_an_error(name, label, tmp_path, monkeypatch):
    monkeypatch.setattr(dumbo, f"{name}_path", script(tmp_path / name, "exit 20"))
    assert solve(name) == {"models": []}


@pytest.mark.parametrize("name, label", SOLVERS)
def test_solver_that_cannot_start(name, label, tmp_path, monkeypatch):
    path = tmp_path / name
    path.write_text("#!/no/such/python\n")
    path.chmod(0o755)
    monkeypatch.setattr(dumbo, f"{name}_path", str(path))
    assert solve(name)["error"].startswith(f"{label} cannot start on the server")

    monkeypatch.setattr(dumbo, f"{name}_path", script(path, "echo 'no module' >&2; exit 1"))
    assert solve(name) == {"error": f"{label} failed (exit code 1): no module"}

    for before, expected in (("", "KeyError: 1"), ("line 3: syntax error\\n", "line 3: syntax error")):
        monkeypatch.setattr(dumbo, f"{name}_path", script(path, f"printf '{before}Traceback (most recent call last):\\n  File x\\nKeyError: 1\\n[PYI] failed\\n' >&2; exit 1"))
        assert solve(name) == {"error": f"{label} failed (exit code 1): {expected}"}

    monkeypatch.setattr(dumbo, f"{name}_path", None)
    assert solve(name) == {"error": f"{label} is not installed on the server"}


def test_sdl_translation(sdl):
    assert sdl("echo 'a(1).'") == {"program": "a(1).\n"}


def test_sdl_errors(sdl):
    assert sdl("echo 'Parsing error: Unexpected token at line 1'") == {"error": "Parsing error: Unexpected token at line 1"}
    assert sdl("printf 'Unexpected error: bad\\nTraceback (most recent call last):\\n  File x\\n'") == {"error": "Unexpected error: bad"}
    assert sdl("echo 'no poetry' >&2; exit 1") == {"error": "SDL failed (exit code 1): no poetry"}


@pytest.mark.parametrize("allow, expected", [
    (True, [{"user": "Niccolò", "method": "GET", "action": "/x", "allow": True}]),
    (False, [{"user": "Maria", "method": "POST", "action": "/y", "allow": False}]),
])
def test_opa_result_is_json(allow, expected, monkeypatch):
    class Client:
        def save_document(self, *_): pass
        def save_policy(self, *_): pass
        def check_policy(self, *_, **__): return [{"user": "Niccolò", "method": "GET", "action": "/x", "allow": True}]
    monkeypatch.setattr(opa, "client", Client())
    data = [{"user": {"name": user}, "request": {"method": method, "path": path}}
            for user, method, path in [("Niccolò", "GET", "/x"), ("Maria", "POST", "/y")]]
    result = client.post("/opa/opa-eval/", json={
        "uuid": "test", "policy": "package policy", "policy_name": "decisions", "json": json.dumps(data), "allow": allow,
    }).json()["result"]
    assert json.loads(result) == expected
