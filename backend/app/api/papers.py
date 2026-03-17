from typing import List
from app.db.models import Paper
from app.db.session import get_db
from app.schemas.paper import PaperResponse, RelatedPaperResponse
from app.services.related_service import related_service
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select


router = APIRouter()


@router.get("/papers/{paper_id}", response_model=PaperResponse)
async def get_paper(paper_id: str, db: AsyncSession = Depends(get_db)):
    q = await db.execute(select(Paper).where(Paper.paper_id == paper_id))

    paper = q.scalar_one_or_none()
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")

    return paper


@router.get("/papers/{paper_id}/related", response_model=List[RelatedPaperResponse])
async def get_related_papers(
    paper_id: str,
    top_k: int = Query(default=5, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
):
    """
    Get papers similar to the specified paper based on embedding similarity.
    """
    # Check if the paper exists
    q = await db.execute(select(Paper).where(Paper.paper_id == paper_id))
    paper = q.scalar_one_or_none()
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")

    # Get related paper IDs from FAISS
    related_results = related_service.get_related(paper_id, top_k=top_k)

    if not related_results:
        return []

    # Fetch paper details for related papers
    related_ids = [r["paper_id"] for r in related_results]
    q = await db.execute(select(Paper).where(Paper.paper_id.in_(related_ids)))
    papers = {p.paper_id: p for p in q.scalars().all()}

    # Combine with similarity scores
    response = []
    for result in related_results:
        pid = result["paper_id"]
        if pid in papers:
            p = papers[pid]
            response.append(
                RelatedPaperResponse(
                    paper_id=p.paper_id,
                    title=p.title,
                    abstract=p.abstract[:300] + "..." if len(p.abstract) > 300 else p.abstract,
                    published=p.published,
                    primary_category=p.primary_category,
                    similarity_score=result["score"],
                )
            )

    return response
