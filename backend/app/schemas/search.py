from pydantic import BaseModel
from typing import List, Optional


class SearchRequest(BaseModel):
    query: str
    page: int = 1
    limit: int = 20


class SearchResult(BaseModel):
    paper_id: str
    title: str
    abstract: str
    score: float


class SearchResponse(BaseModel):
    results: List[SearchResult]
    page: int
    limit: int
    has_more: bool
