"""Exercise /stream through FastAPI with agent execution stubbed out."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.conversation import Conversation
from app.main import (
    app,
    get_conversation_store,
    get_current_caller_id,
    get_session_store,
)
from app.session import Session


class FakeSessionStore:
    def __init__(self, sessions: dict[str, Session]):
        self.sessions = sessions

    async def get_session(self, session_id: str) -> Session | None:
        return self.sessions.get(session_id)

async def fake_stream(*args, **kwargs):
    yield "test chunk"

class FakeConversationStore:
    def __init__(self, conversations: dict[str, Conversation]):
        self.conversations = conversations

    async def create_conversation(self, caller_id: str) -> str:
        conversation_id = f"conv-{uuid.uuid4()}"
        self.conversations[conversation_id] = Conversation(
            id=conversation_id,
            caller_id=caller_id
        )
        return conversation_id

@pytest.fixture
def stream_client(monkeypatch):
    stream_mock = MagicMock(side_effect=fake_stream)
    session_store = FakeSessionStore({})
    conversation_store = FakeConversationStore({})

    monkeypatch.setattr("app.main.stream_agent_execution", stream_mock)
    monkeypatch.setitem(
        app.dependency_overrides,
        get_session_store,
        lambda: session_store
    )
    monkeypatch.setitem(
        app.dependency_overrides,
        get_conversation_store,
        lambda: conversation_store
    )

    with TestClient(app) as client:
        yield client, stream_mock, session_store, conversation_store

def test_stream_rejects_missing_session(stream_client):
    client, stream_mock, _, _ = stream_client
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401

def test_stream_rejects_invalid_session(stream_client):
    client, stream_mock, _, _ = stream_client
    client.cookies.set("session_id", "unknown-session")
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401

def test_stream_rejects_expired_session(stream_client):
    client, stream_mock, session_store, _ = stream_client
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
    client, stream_mock, session_store, _ = stream_client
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

@pytest.mark.parametrize("other_params", [
    {},
    {"thread_id": None},
    {"thread_id": ""},
    {"thread_id": " "},
    {"thread_id": "\t\n"},
], ids=[
    "no_thread_id",
    "thread_id_none",
    "thread_id_empty_string",
    "thread_id_whitespace",
    "thread_id_whitespace_chars",
])
def test_stream_creates_new_conversation_when_thread_id_is_missing_or_blank(other_params, stream_client):
    client, stream_mock, session_store, conversation_store = stream_client

    caller_id = "test-caller"

    # Create a valid session for the test
    valid_session_id = "valid-session"
    valid_session = Session(
        id=valid_session_id,
        caller_id=caller_id,
        expires_at=datetime.now(UTC) + timedelta(minutes=5)
    )
    session_store.sessions[valid_session_id] = valid_session

    # create a conversation for the caller to ensure that the conversation store is working
    conversation_id = asyncio.run(conversation_store.create_conversation(caller_id))

    # Set the session cookie in the test client
    client.cookies.set("session_id", valid_session_id)
    response_1 = client.post("/stream", json={"message": "Hello", **other_params})
    response_2 = client.post("/stream", json={"message": "Hello", **other_params})

    assert response_1.status_code == 200
    assert response_2.status_code == 200

    # 3 stored conversations in total: 1 created before the test, and 2 created during the test
    assert len(conversation_store.conversations) == 3

    # 2 distinct non-empty conversation IDs
    conversation_id_1 = response_1.headers["X-Thread-ID"]
    conversation_id_2 = response_2.headers["X-Thread-ID"]
    assert conversation_id_1 != conversation_id_2
    assert conversation_id_1
    assert conversation_id_2

    # Neither of the new conversation IDs should match the pre-existing conversation ID
    assert conversation_id_1 != conversation_id
    assert conversation_id_2 != conversation_id

    # Both new conversations belong to the authenticated caller ID
    conversation_1 = conversation_store.conversations[conversation_id_1]
    conversation_2 = conversation_store.conversations[conversation_id_2]
    assert conversation_1.caller_id == caller_id
    assert conversation_2.caller_id == caller_id

    # Both agent calls receive their respective response IDs.
    assert stream_mock.call_args_list[0].kwargs["thread_id"] == conversation_id_1
    assert stream_mock.call_args_list[1].kwargs["thread_id"] == conversation_id_2
    assert stream_mock.call_count == 2

def test_stream_preserves_nonblank_thread_id(stream_client):
    client, stream_mock, session_store, conversation_store = stream_client

    caller_id = "test-caller"

    # Create a valid session for the test
    valid_session_id = "valid-session"
    valid_session = Session(
        id=valid_session_id,
        caller_id=caller_id,
        expires_at=datetime.now(UTC) + timedelta(minutes=5)
    )
    session_store.sessions[valid_session_id] = valid_session

    # Provide a non-blank thread ID
    provided_thread_id = " abc "

    # store a conversation with the provided thread ID to ensure that the conversation store is working
    conversation_store.conversations[provided_thread_id] = Conversation(
        id=provided_thread_id,
        caller_id=caller_id,
    )

    # Set the session cookie in the test client
    client.cookies.set("session_id", valid_session_id)

    # Make a request to /stream with the provided thread ID
    response = client.post("/stream", json={"message": "Hello", "thread_id": provided_thread_id})

    assert response.status_code == 200

    # The conversation store should not create a new conversation since a thread ID was provided
    assert len(conversation_store.conversations) == 1

    # The provided thread ID should be preserved in the response headers
    assert response.headers["X-Thread-ID"] == provided_thread_id

    # The agent call should receive the provided thread ID
    assert stream_mock.call_args.kwargs["thread_id"] == provided_thread_id