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
