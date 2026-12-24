from typing import Protocol

from pydantic import AwareDatetime, BaseModel


class Session(BaseModel):
    id: str
    caller_id: str
    expires_at: AwareDatetime

class SessionStore(Protocol):
    """Protocol for session storage and retrieval."""

    async def get_session(self, session_id: str) -> Session | None:
        """Retrieve a session by its ID. Returns None if not found."""
        ...
