from pydantic import BaseModel
from typing import List, Optional


class SearchRequest(BaseModel):
    query: str
    top_k: int = 10


class SearchResult(BaseModel):
    paper_id: str
    title: str
    abstract: str
    score: float


class SearchResponse(BaseModel):
    results: List[SearchResult]
