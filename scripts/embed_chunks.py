import asyncio
import sys
import numpy as np
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sentence_transformers import SentenceTransformer

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from backend.app.config import DATABASE_URL, MODEL_NAME

DATA_DIR = Path("data/processed")
DATA_DIR.mkdir(parents=True, exist_ok=True)


async def main():
    print("Fetching chunks from DB...")
    engine = create_async_engine(DATABASE_URL)

    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT id, content FROM paper_chunks"))
        chunks = result.fetchall()

    if not chunks:
        print("No chunks found in DB. Run scripts/ingest_pdfs.py first.")
        return

    ids = [c[0] for c in chunks]
    texts = [c[1] for c in chunks]
    print(f"Fetched {len(chunks)} chunks.")

    print(f"Loading model {MODEL_NAME}...")
    model = SentenceTransformer(MODEL_NAME)

    print("Embedding chunks...")
    embeddings = model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        normalize_embeddings=True,
    )

    print("Saving to disk...")
    np.save(DATA_DIR / "chunk_embeddings.npy", embeddings)
    np.save(DATA_DIR / "chunk_ids.npy", np.array(ids))
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
