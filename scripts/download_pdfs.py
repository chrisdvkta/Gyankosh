import asyncio
import sys
import urllib.request
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from backend.app.db.session import AsyncSessionLocal
from backend.app.db.models import Paper

PDF_DIR = Path("data/pdfs")
PDF_DIR.mkdir(parents=True, exist_ok=True)

# Concurrency limit (Adjust if arXiv blocks you)
SEMAPHORE = asyncio.Semaphore(5)


async def download_one(paper):
    pdf_path = PDF_DIR / f"{paper.paper_id}.pdf"
    if pdf_path.exists():
        return

    pdf_url = f"https://arxiv.org/pdf/{paper.paper_id}.pdf"

    async with SEMAPHORE:
        print(f"Downloading {paper.paper_id}...")
        try:
            # Run blocking IO in a thread
            await asyncio.to_thread(fetch_and_save, pdf_url, pdf_path)
            # Small delay to be nice
            await asyncio.sleep(1)
        except Exception as e:
            print(f"Failed to download {paper.paper_id}: {e}")


def fetch_and_save(url, path):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; CSResearchPlatform/1.0; +http://example.com)"
        },
    )
    with urllib.request.urlopen(req) as response, open(path, "wb") as out_file:
        out_file.write(response.read())


async def download_pdfs():
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Paper))
        papers = result.scalars().all()

    print(f"Found {len(papers)} papers in DB.")

    tasks = [download_one(p) for p in papers]
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(download_pdfs())
