"""The XP API (src/serving/xp), without CrewAI."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run_xp_server import app  # noqa: E402  (what uvicorn loads)
from src.serving.xp import crews  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(crews, "CREWAI_AVAILABLE", False)
    monkeypatch.setattr(crews, "TEACHER_AVAILABLE", False)
    with TestClient(app) as client:
        yield client


def test_same_addresses_as_before(client):
    addresses = {(method, route.path) for route in app.routes for method in getattr(route, "methods", None) or ()}
    assert {
        ("GET", "/api/health"),
        ("GET", "/api/crewai/status"),
        ("POST", "/api/debates"),
        ("GET", "/api/debates"),
        ("GET", "/api/debates/{debate_id}"),
        ("DELETE", "/api/debates/{debate_id}"),
        ("POST", "/api/debates/{debate_id}/stop"),
        ("GET", "/api/debates/{debate_id}/stream"),
        ("POST", "/api/debates/{debate_id}/human-turn"),
        ("GET", "/api/settings"),
        ("PUT", "/api/settings"),
        ("GET", "/api/adapters"),
        ("POST", "/api/lessons"),
        ("GET", "/api/lessons"),
        ("GET", "/api/lessons/{lesson_id}"),
        ("GET", "/api/lessons/{lesson_id}/stream"),
    } <= addresses


def test_starts_without_crewai_and_says_so(client):
    assert client.get("/api/health").json()["status"] == "degraded"
    assert client.post("/api/debates", json={"topic": "Test"}).status_code == 503
    assert client.post("/api/lessons", json={"topic": "Test"}).status_code == 503
    assert client.get("/api/debates/unknown").status_code == 404


def test_settings_are_kept(client):
    changed = {**client.get("/api/settings").json(), "default_rounds": 4}
    client.put("/api/settings", json=changed)
    assert client.get("/api/settings").json()["default_rounds"] == 4
