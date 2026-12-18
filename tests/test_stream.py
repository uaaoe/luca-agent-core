"""Exercise /stream through FastAPI with agent execution stubbed out."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_current_caller_id, get_session_store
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

def test_stream_rejects_session_at_exact_expiry(stream_client, monkeypatch):
    client, stream_mock, session_store = stream_client
    exact_expiry_time = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    exact_expiry_session = Session(
        id="exact-expiry-session",
        caller_id="test-caller",
        expires_at=exact_expiry_time
    )
    session_store.sessions["exact-expiry-session"] = exact_expiry_session
    client.cookies.set("session_id", "exact-expiry-session")

    # Patch datetime.now to return the exact expiry time
    mock_datetime = MagicMock()
    mock_datetime.now.return_value = exact_expiry_time
    monkeypatch.setattr("app.main.datetime", mock_datetime)

    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401
    assert response.json()["detail"] == "Session expired"

@pytest.fixture
def session_store():
    expires_at = datetime.now(UTC) + timedelta(minutes=5)
    return FakeSessionStore({
        "session-a": Session(
            id="session-a",
            caller_id="caller-a",
            expires_at=expires_at
        ),
        "session-b": Session(
            id="session-b",
            caller_id="caller-b",
            expires_at=expires_at
        )
    })

@pytest.mark.parametrize("session_id, caller_id", [
    ("session-a", "caller-a"),
    ("session-b", "caller-b"),
])
def test_get_current_caller_id_returns_caller_id_for_valid_session(session_store, session_id, caller_id):
    assert asyncio.run(get_current_caller_id(session_store, session_id)) == caller_id
