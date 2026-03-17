from datetime import date
from typing import Optional
from pydantic import BaseModel


class PaperResponse(BaseModel):
    paper_id: str
    title: str
    abstract: str
    published: Optional[date] = None
    primary_category: Optional[str] = None

    class Config:
        from_attributes = True


class RelatedPaperResponse(BaseModel):
    """Response model for related papers with similarity score."""
    paper_id: str
    title: str
    abstract: str
    published: Optional[date] = None
    primary_category: Optional[str] = None
    similarity_score: float

    class Config:
        from_attributes = True
