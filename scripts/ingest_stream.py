import asyncio
import sys
import aiohttp
import boto3
from botocore import UNSIGNED
from botocore.config import Config
import fitz  # PyMuPDF
from pathlib import Path
from sqlalchemy import select
from tqdm.asyncio import tqdm_asyncio

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from backend.app.db.session import AsyncSessionLocal
from backend.app.db.models import Paper, PaperChunk

S3_BUCKET = "arxiv"
S3_PREFIX = "pdf"
SEMAPHORE = asyncio.Semaphore(30)


def extract_text_from_bytes(pdf_bytes) -> str:
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        text = "\n".join(page.get_text() for page in doc)
        return text.replace("\x00", "")
    except Exception as e:
        return ""


def chunk_text(text, size=500, overlap=50):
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


def parse_arxiv_id(paper_id: str) -> tuple:
    """
    Parse arXiv ID to get S3 path components.
    Examples:
      - '2301.12345' -> ('2301', '2301.12345')
      - 'cs/0501001' -> ('cs/0501', 'cs0501001')
    """
    if "/" in paper_id:
        category, num = paper_id.split("/")
        year_month = f"{category}/{num[:4]}"
        s3_name = f"{category}{num}"
        return (year_month, s3_name)
    else:
        year_month = paper_id[:4]
        return (year_month, paper_id)


async def download_from_s3(s3_client, paper_id: str) -> tuple[bytes, str]:
    """
    Try to download from S3. Returns (pdf_bytes, source).
    Returns (None, 'not_found') if not in S3.
    """
    try:
        parts = parse_arxiv_id(paper_id)

        # Try different S3 path patterns
        possible_keys = [
            f"{S3_PREFIX}/{parts[0]}/{parts[1]}.pdf",
            f"pdf/{paper_id}.pdf",
        ]

        for key in possible_keys:
            try:
                response = await asyncio.to_thread(
                    s3_client.get_object, Bucket=S3_BUCKET, Key=key
                )
                return (response["Body"].read(), "s3")
            except s3_client.exceptions.NoSuchKey:
                continue

        return (None, "not_found")
    except Exception as e:
        return (None, "error")


async def download_from_http(
    session: aiohttp.ClientSession, paper_id: str
) -> tuple[bytes, str]:
    """Download from arXiv HTTP endpoint as fallback"""
    pdf_url = f"https://arxiv.org/pdf/{paper_id}.pdf"

    try:
        async with session.get(
            pdf_url, timeout=aiohttp.ClientTimeout(total=30)
        ) as response:
            if response.status == 200:
                return (await response.read(), "http")
            elif response.status == 403:
                # Rate limited, wait a bit
                await asyncio.sleep(5)
                return (None, "rate_limited")
            else:
                return (None, f"http_{response.status}")
    except asyncio.TimeoutError:
        return (None, "timeout")
    except Exception as e:
        return (None, "error")


async def process_paper(paper, s3_client, http_session, pbar, stats):
    async with SEMAPHORE:
        async with AsyncSessionLocal() as db:
            # Check if already processed
            result = await db.execute(
                select(PaperChunk.id)
                .where(PaperChunk.paper_id == paper.paper_id)
                .limit(1)
            )
            if result.scalar():
                pbar.update(1)
                return

            try:
                # Try S3 first (fast, no rate limits)
                pdf_bytes, source = await download_from_s3(s3_client, paper.paper_id)

                # Fallback to HTTP if not in S3
                if pdf_bytes is None:
                    pdf_bytes, source = await download_from_http(
                        http_session, paper.paper_id
                    )

                if pdf_bytes is None:
                    pbar.write(f"❌ {paper.paper_id}: Failed ({source})")
                    stats["failed"] += 1
                    pbar.update(1)
                    return

                # Track source
                if source == "s3":
                    stats["s3"] += 1
                elif source == "http":
                    stats["http"] += 1

                # Extract and chunk
                text = await asyncio.to_thread(extract_text_from_bytes, pdf_bytes)
                if not text:
                    pbar.write(f"⚠️  {paper.paper_id}: No text extracted")
                    stats["no_text"] += 1
                    pbar.update(1)
                    return

                chunks = await asyncio.to_thread(chunk_text, text)

                # Batch insert
                chunk_objs = [
                    PaperChunk(paper_id=paper.paper_id, content=chunk)
                    for chunk in chunks
                ]
                db.add_all(chunk_objs)
                await db.commit()

                stats["success"] += 1
                source_emoji = "☁️" if source == "s3" else "🌐"
                pbar.write(f"✅ {source_emoji} {paper.paper_id}: {len(chunks)} chunks")
                pbar.update(1)

            except Exception as e:
                pbar.write(f"❌ {paper.paper_id}: {str(e)[:50]}")
                stats["failed"] += 1
                pbar.update(1)


async def process_batch(papers_batch, s3_client, http_session, pbar, stats):
    """Process a batch of papers concurrently"""
    tasks = [
        process_paper(p, s3_client, http_session, pbar, stats) for p in papers_batch
    ]
    await asyncio.gather(*tasks)


async def main():
    # Fetch all papers
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Paper))
        papers = result.scalars().all()

    print(f"Found {len(papers):,} papers to process")
    print(f"Strategy: S3 first (fast), HTTP fallback (rate-limited)")
    print(f"Concurrency: {SEMAPHORE._value}")

    # Initialize S3 client (anonymous access)
    s3_client = boto3.client(
        "s3", region_name="us-east-1", config=Config(signature_version=UNSIGNED)
    )

    # Initialize HTTP session for fallback
    connector = aiohttp.TCPConnector(limit=20, limit_per_host=5)
    timeout = aiohttp.ClientTimeout(total=30)

    # Stats tracking
    stats = {"s3": 0, "http": 0, "success": 0, "failed": 0, "no_text": 0}

    async with aiohttp.ClientSession(
        connector=connector,
        timeout=timeout,
        headers={"User-Agent": "Mozilla/5.0 (compatible; CSResearchPlatform/1.0)"},
    ) as http_session:
        # Process in batches
        batch_size = 150
        with tqdm_asyncio(
            total=len(papers), desc="Ingesting Papers", unit="paper"
        ) as pbar:
            for i in range(0, len(papers), batch_size):
                batch = papers[i : i + batch_size]
                await process_batch(batch, s3_client, http_session, pbar, stats)

    # Print summary
    print("\n" + "=" * 50)
    print(" Processing Summary:")
    print(f" Success: {stats['success']:,}")
    print(f"  From S3: {stats['s3']:,}")
    print(f" From HTTP: {stats['http']:,}")
    print(f"  No text: {stats['no_text']:,}")
    print(f"Failed: {stats['failed']:,}")
    print("=" * 50)


if __name__ == "__main__":
    # Install: pip install boto3 aiohttp pymupdf sqlalchemy tqdm
    asyncio.run(main())
