from pydantic import BaseModel
from typing import List, Optional


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class QARequest(BaseModel):
    question: str
    history: Optional[List[ChatMessage]] = []
    top_k: int = 5
    paper_id: Optional[str] = None


class Citation(BaseModel):
    paper_id: str
    title: str


class QAResponse(BaseModel):
    answer: str
    citations: List[Citation]


class SummaryRequest(BaseModel):
    paper_id: str


class SummaryResponse(BaseModel):
    summary: str
    paper_id: str


# PDF-Enhanced Q&A Schemas
class PDFQARequest(BaseModel):
    """Request for PDF-based Q&A with full paper content."""

    question: str
    paper_id: str
    history: Optional[List[ChatMessage]] = []
    top_k: int = 5  # Number of relevant chunks to use


class PDFChunkSource(BaseModel):
    """Source information for a chunk used in the answer."""

    page: str
    preview: str  # First ~100 chars of the chunk


class PDFQAResponse(BaseModel):
    """Response from PDF-based Q&A."""

    answer: str
    sources: List[PDFChunkSource]
    paper_id: str
    cached: bool  # Whether the PDF was already cached


class PDFStatusRequest(BaseModel):
    """Request to check PDF processing status."""

    paper_id: str


class PDFStatusResponse(BaseModel):
    """Response with PDF processing status."""

    paper_id: str
    is_cached: bool
    text_length: Optional[int] = None
