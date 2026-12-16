"""Exercise /stream through FastAPI with agent execution stubbed out."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_session_store
from app.session import Session


class FakeSessionStore:
    def __init__(self, sessions: dict[str, Session]):
        self.sessions = sessions

    async def get_session(self, session_id: str) -> Session | None:
        return self.sessions.get(session_id)

async def fake_stream(*args, **kwargs):
    yield "test chunk"

@pytest.fixture
def stream_client(monkeypatch):
    stream_mock = MagicMock(side_effect=fake_stream)
    session_store = FakeSessionStore({})

    monkeypatch.setattr("app.main.stream_agent_execution", stream_mock)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_session_store,
        lambda: session_store
    )

    with TestClient(app) as client:
        yield client, stream_mock, session_store

def test_stream_rejects_missing_session(stream_client):
    client, stream_mock, _ = stream_client
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401

def test_stream_rejects_invalid_session(stream_client):
    client, stream_mock, _ = stream_client
    client.cookies.set("session_id", "unknown-session")
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401

def test_stream_rejects_expired_session(stream_client):
    client, stream_mock, session_store = stream_client
    expired_session = Session(
        id="expired-session",
        caller_id="test-caller",
        expires_at=datetime.now(UTC) - timedelta(minutes=5)
    )
    session_store.sessions["expired-session"] = expired_session
    client.cookies.set("session_id", "expired-session")
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401
    assert response.json()["detail"] == "Session expired"
