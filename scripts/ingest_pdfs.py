import asyncio
import sys
from pathlib import Path
import fitz  # PyMuPDF
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from backend.app.db.session import AsyncSessionLocal
from backend.app.db.models import Paper, PaperChunk

PDF_DIR = Path("data/pdfs")
CHUNK_SIZE = 500
OVERLAP = 50


def chunk_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + size
        chunk = " ".join(words[start:end])
        if chunk:
            chunks.append(chunk)
        start = end - overlap
    return chunks


def extract_text(pdf_path: Path) -> str:
    try:
        doc = fitz.open(pdf_path)
        text = "\n".join(page.get_text() for page in doc)
        return text.replace("\x00", "")
    except Exception as e:
        print(f"Error reading {pdf_path}: {e}")
        return ""


async def ingest_pdf(paper_id: str, pdf_path: Path):
    print(f"Ingesting {paper_id}...")
    async with AsyncSessionLocal() as db:
        # Check if paper exists
        result = await db.execute(select(Paper).where(Paper.paper_id == paper_id))
        paper = result.scalar_one_or_none()

        if not paper:
            print(f"Paper {paper_id} not found in DB. Skipping.")
            return

        text = extract_text(pdf_path)
        if not text:
            return

        chunks = chunk_text(text)
        print(f"  - Found {len(chunks)} chunks")

        for chunk in chunks:
            db.add(
                PaperChunk(
                    paper_id=paper.paper_id,
                    content=chunk,
                )
            )

        await db.commit()


async def main():
    if not PDF_DIR.exists():
        print(f"PDF directory {PDF_DIR} does not exist.")
        return

    tasks = []
    for pdf in PDF_DIR.glob("*.pdf"):
        paper_id = pdf.stem
        tasks.append(ingest_pdf(paper_id, pdf))

    if tasks:
        await asyncio.gather(*tasks)
    else:
        print("No PDFs found.")


if __name__ == "__main__":
    asyncio.run(main())
