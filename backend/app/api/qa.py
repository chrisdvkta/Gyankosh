from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.schemas.qa import QARequest, QAResponse, SummaryRequest, SummaryResponse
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
