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
