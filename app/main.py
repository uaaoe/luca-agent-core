import importlib.metadata
import json
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agent import stream_agent_execution
from app.config import settings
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
    thread_id: str = "default-session"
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

def get_session(session_id: Annotated[str | None, Cookie()] = None):
    """Get the session ID from the cookie, or raise 401 if not present."""
    if not session_id:
        raise HTTPException(status_code=401, detail="Missing session cookie")
    return session_id

@app.post("/stream")
async def run_pipeline(payload: StreamRequest, caller_id: str = Depends(get_session)):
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

    async def event_generator():
        try:
            async for chunk in stream_agent_execution(
                payload.message,
                thread_id=payload.thread_id,
                tools=payload.tools,
            ):
                yield f"data: {chunk}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:  # noqa: BLE001
            # Keep failures from the streaming boundary in the SSE response.
            import traceback
            traceback.print_exc()
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
