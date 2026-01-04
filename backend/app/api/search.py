from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List

from app.db.models import Paper, PaperChunk
from app.db.session import get_db
from app.services import search_service
from app.schemas.search import SearchRequest, SearchResponse, SearchResult

router = APIRouter()

search_service_instance = search_service.SemanticSearchService()


@router.post("/search", response_model=SearchResponse)
async def semantic_search(req: SearchRequest, db: AsyncSession = Depends(get_db)):
    hits = search_service_instance.search(req.query, req.top_k)

    if not hits:
        return {"results": []}

    chunk_ids = [h["chunk_id"] for h in hits]

    # Fetch chunks and papers
    stmt = select(PaperChunk, Paper).join(Paper).where(PaperChunk.id.in_(chunk_ids))
    result = await db.execute(stmt)
    rows = result.all()

    # Map results back to hits order
    data_map = {chunk.id: (chunk, paper) for chunk, paper in rows}

    results = []
    for h in hits:
        cid = h["chunk_id"]
        if cid in data_map:
            chunk, paper = data_map[cid]
            results.append(
                SearchResult(
                    paper_id=paper.paper_id,
                    title=paper.title,
                    abstract=chunk.content,
                    score=h["score"],
                )
            )

    return {"results": results}
