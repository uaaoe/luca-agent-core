"""Tests the stream contract for the API.

A client can send a requests through FastAPI's /stream endpoint
with an invalid session, the wrong conversation, or a graph that does not exist,
the API should return an error.

| # | Scenario                                          | Expected result                                                                                              |
|---|---                                                |---                                                                                                           |
| 1 | No session                                        | Return 401. The agent is never called.                                                                       |
| 2 | Invalid or expired session                        | Return 401. The agent is never called.                                                                       |
| 3 | Valid session, conversation ID omitted            | Create a conversation owned by the caller, return its server-generated ID, and start the agent with that ID. |
| 4 | Valid session, caller owns the conversation       | Resume the existing conversation with the same ID.                                                           |
| 5 | Valid session, another user owns the conversation | Return 404. No conversation is created and the agent is never called.                                        |
| 6 | Valid session, conversation ID is unknown         | Return the same 404 status and body as case 5. No conversation is created and the agent is never called.     |

Cases 1-2 and 5-6 can each be parameterized in pytest. 
All six can run with a fake graph and zero LLM calls.
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app


async def fake_stream(*args, **kwargs):
    yield "test chunk"

stream_mock = MagicMock(side_effect=fake_stream)

monkeypatch = pytest.MonkeyPatch()
monkeypatch.setattr("app.main.stream_agent_execution", stream_mock)

@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client

def test_no_session(client):
    """Case 1: No session"""
    response = client.post("/stream", json={"message": "Hello"})
    stream_mock.assert_not_called()
    assert response.status_code == 401