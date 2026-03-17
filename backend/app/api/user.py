"""
User API endpoints for saved papers and user-specific features.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.db.session import get_db
from app.db.models import User, SavedPaper, Paper
from app.schemas.saved import SavePaperRequest, SavedPaperResponse, SavedPaperStatus
from app.api.deps import get_current_user

router = APIRouter(prefix="/user", tags=["user"])


@router.get("/papers", response_model=List[SavedPaperResponse])
async def get_saved_papers(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get all saved papers for the current user.
    """
    result = await db.execute(
        select(SavedPaper, Paper)
        .join(Paper, SavedPaper.paper_id == Paper.paper_id)
        .where(SavedPaper.user_id == current_user.id)
        .order_by(SavedPaper.saved_at.desc())
    )
    rows = result.all()

    return [
        SavedPaperResponse(
            id=saved.id,
            paper_id=saved.paper_id,
            saved_at=saved.saved_at,
            title=paper.title,
            abstract=paper.abstract,
            published=paper.published,
            primary_category=paper.primary_category,
        )
        for saved, paper in rows
    ]


@router.post("/papers", response_model=SavedPaperStatus)
async def save_paper(
    request: SavePaperRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Save a paper to the user's reading list.
    """
    # Check if paper exists
    result = await db.execute(
        select(Paper).where(Paper.paper_id == request.paper_id)
    )
    paper = result.scalar_one_or_none()

    if not paper:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Paper not found",
        )

    # Check if already saved
    result = await db.execute(
        select(SavedPaper).where(
            SavedPaper.user_id == current_user.id,
            SavedPaper.paper_id == request.paper_id,
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        # Already saved
        return SavedPaperStatus(paper_id=request.paper_id, is_saved=True)

    # Save the paper
    saved_paper = SavedPaper(
        user_id=current_user.id,
        paper_id=request.paper_id,
    )
    db.add(saved_paper)
    await db.commit()

    return SavedPaperStatus(paper_id=request.paper_id, is_saved=True)


@router.delete("/papers/{paper_id}", response_model=SavedPaperStatus)
async def unsave_paper(
    paper_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Remove a paper from the user's reading list.
    """
    result = await db.execute(
        delete(SavedPaper).where(
            SavedPaper.user_id == current_user.id,
            SavedPaper.paper_id == paper_id,
        )
    )
    await db.commit()

    return SavedPaperStatus(paper_id=paper_id, is_saved=False)


@router.get("/papers/{paper_id}/status", response_model=SavedPaperStatus)
async def check_paper_status(
    paper_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Check if a paper is saved by the current user.
    """
    result = await db.execute(
        select(SavedPaper).where(
            SavedPaper.user_id == current_user.id,
            SavedPaper.paper_id == paper_id,
        )
    )
    existing = result.scalar_one_or_none()

    return SavedPaperStatus(paper_id=paper_id, is_saved=existing is not None)
