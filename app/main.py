import importlib.metadata
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agent import stream_agent_execution
from app.config import settings
from app.conversation import ConversationStore
from app.session import SessionStore
from app.tools.registry import registry

try:
    APP_VERSION = importlib.metadata.version("luca-agent-core")
except importlib.metadata.PackageNotFoundError:
    APP_VERSION = "0.2.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Validate critical configuration at startup
    settings.validate_api_keys()
    # Discover all tools dynamically on startup
    registry.auto_discover()
    yield


app = FastAPI(
    title="Luca Agent Core",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StreamRequest(BaseModel):
    model_config = {"extra": "allow"}
    message: str = ""
    thread_id: str | None = None
    tools: list[str] | None = None


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "app": "luca-agent-core",
        "model": settings.model_name,
    }


@app.get("/tools")
def get_tools():
    """Return manifest of all registered tools and their parameter schemas."""
    return registry.get_manifest()

async def get_session_store() -> SessionStore:
    """Dependency to provide a session store."""
    raise HTTPException(
        status_code=503,
        detail="Session store not implemented. Please provide a SessionStore implementation."
    )

async def get_conversation_store() -> ConversationStore:
    """Dependency to provide a conversation store."""
    raise HTTPException(
        status_code=503,
        detail="Conversation store not implemented. Please provide a ConversationStore implementation."
    )

async def get_current_caller_id(
    session_store: Annotated[SessionStore, Depends(get_session_store)],
    session_id: Annotated[str | None, Cookie()] = None
) -> str:
    """Get the caller ID from the session, or raise 401 if not present, invalid or expired."""
    if not session_id:
        raise HTTPException(status_code=401, detail="Missing session cookie")
    session = await session_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    if session.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=401, detail="Session expired")
    return session.caller_id

@app.post("/stream")
async def run_pipeline(
    payload: StreamRequest,
    caller_id: Annotated[str, Depends(get_current_caller_id)],
    conversation_store: Annotated[ConversationStore, Depends(get_conversation_store)],
):
    """
    Stream agent execution via SSE.
    Strict opt-in: tools must be explicitly requested in `payload.tools`.
    Validates that all requested tools exist in registry, returning 400 on unknown tools.
    """
    if payload.tools:
        for tool_name in payload.tools:
            if not registry.has_tool(tool_name):
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown tool requested: '{tool_name}'",
                )

    # Normalize thread ID to None if empty or without any non-whitespace characters
    if payload.thread_id is not None and not payload.thread_id.strip():
        payload.thread_id = None
    # Create a new conversation if no thread ID is provided
    thread_id = payload.thread_id or await conversation_store.create_conversation(caller_id)

    async def event_generator():
        try:
            async for chunk in stream_agent_execution(
                payload.message,
                thread_id=thread_id,
                tools=payload.tools,
            ):
                yield f"data: {chunk}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:  # noqa: BLE001
            # Keep failures from the streaming boundary in the SSE response.
            import traceback
            traceback.print_exc()
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"X-Thread-ID": thread_id},
    )
