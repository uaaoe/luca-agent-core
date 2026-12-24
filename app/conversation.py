from typing import Protocol

from pydantic import BaseModel


class Conversation(BaseModel):
    id: str
    caller_id: str

class ConversationStore(Protocol):
    """Protocol for conversation storage and retrieval."""

    async def create_conversation(self, caller_id: str) -> str:
        """Create a new conversation owned by the given caller ID and return its ID."""
        ...
