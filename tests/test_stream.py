"""Exercise /stream through FastAPI with agent execution stubbed out."""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.session import Session


async def fake_stream(*args, **kwargs):
    yield "test chunk"

@pytest.fixture
def stream_client(monkeypatch):
    stream_mock = MagicMock(side_effect=fake_stream)
    monkeypatch.setattr("app.main.stream_agent_execution", stream_mock)

    with TestClient(app) as client:
        yield client, stream_mock

def test_stream_rejects_missing_session(stream_client):
    client, stream_mock = stream_client
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401

def test_stream_rejects_invalid_session(stream_client):
    client, stream_mock = stream_client
    client.cookies.set("session_id", "unknown-session")
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401

class FakeSessionStore:
    def __init__(self, sessions: dict[str, Session]):
        self.sessions = sessions

    async def get_session(self, session_id: str) -> Session | None:
        return self.sessions.get(session_id)
