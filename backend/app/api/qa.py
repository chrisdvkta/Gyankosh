from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.schemas.qa import (
    QARequest,
    QAResponse,
    SummaryRequest,
    SummaryResponse,
    PDFQARequest,
    PDFQAResponse,
    PDFStatusRequest,
    PDFStatusResponse,
)
from app.services.qa_service import QAService

router = APIRouter(prefix="/qa", tags=["qa"])

qa_service = QAService()


@router.post("", response_model=QAResponse)
async def answer_question(
    payload: QARequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await qa_service.answer(
            question=payload.question,
            db=db,
            history=payload.history,
            top_k=payload.top_k,
            paper_id=payload.paper_id,
        )
    except Exception as e:
        print(f"QA Error: {e}")
        raise HTTPException(
            status_code=500, detail="Internal Server Error during QA generation"
        )


@router.post("/summarize", response_model=SummaryResponse)
async def summarize_paper(
    payload: SummaryRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        summary = await qa_service.summarize(payload.paper_id, db)
        return {"summary": summary, "paper_id": payload.paper_id}
    except Exception as e:
        print(f"Summarization Error: {e}")
        raise HTTPException(
            status_code=500, detail="Internal Server Error during summarization"
        )


@router.post("/pdf", response_model=PDFQAResponse)
async def answer_with_pdf(payload: PDFQARequest):
    """
    Answer a question using the full PDF content of a paper.

    This endpoint downloads and processes the PDF from arXiv (if not cached),
    extracts relevant sections, and uses them to generate a comprehensive answer.

    Benefits over regular Q&A:
    - Uses full paper content, not just abstract
    - Better for detailed questions about methodology, results, etc.
    - Provides source citations with page numbers
    """
    try:
        result = await qa_service.answer_with_pdf(
            question=payload.question,
            paper_id=payload.paper_id,
            history=payload.history,
            top_k=payload.top_k,
        )
        return result
    except Exception as e:
        print(f"PDF QA Error: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal Server Error during PDF QA: {str(e)}"
        )


@router.post("/pdf/status", response_model=PDFStatusResponse)
async def check_pdf_status(payload: PDFStatusRequest):
    """
    Check if a paper's PDF has been processed and cached.

    Useful for UI to show loading state or "PDF available" indicator.
    """
    try:
        return qa_service.get_pdf_status(payload.paper_id)
    except Exception as e:
        print(f"PDF Status Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to check PDF status")
