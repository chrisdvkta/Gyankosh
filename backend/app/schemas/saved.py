"""
Schemas for saved papers (bookmarks).
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class SavePaperRequest(BaseModel):
    """Request to save a paper."""
    paper_id: str


class SavedPaperResponse(BaseModel):
    """Response for a saved paper."""
    id: int
    paper_id: str
    saved_at: datetime

    # Paper details
    title: str
    abstract: str
    published: Optional[datetime] = None
    primary_category: Optional[str] = None

    class Config:
        from_attributes = True


class SavedPaperStatus(BaseModel):
    """Check if a paper is saved."""
    paper_id: str
    is_saved: bool
