"""
Schemas for chat sessions and messages.
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class ChatMessageCreate(BaseModel):
    """Create a new chat message."""
    role: str  # "user" or "assistant"
    content: str
    metadata: Optional[str] = None  # JSON string for sources


class ChatMessageResponse(BaseModel):
    """Response for a chat message."""
    id: int
    role: str
    content: str
    metadata: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatSessionCreate(BaseModel):
    """Create a new chat session."""
    paper_id: Optional[str] = None
    title: Optional[str] = None


class ChatSessionResponse(BaseModel):
    """Response for a chat session (without messages)."""
    id: str
    paper_id: Optional[str] = None
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    class Config:
        from_attributes = True


class ChatSessionWithMessages(BaseModel):
    """Response for a chat session with messages."""
    id: str
    paper_id: Optional[str] = None
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessageResponse]

    class Config:
        from_attributes = True


class AddMessageRequest(BaseModel):
    """Request to add a message to a session."""
    role: str
    content: str
    metadata: Optional[str] = None
