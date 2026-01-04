import sys
from pathlib import Path
import faiss
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(PROJECT_ROOT))

from backend.app.config import CHUNK_FAISS_INDEX

DATA_DIR = Path("data/processed")


def main():
    print("Loading chunk embeddings...")
    emb_path = DATA_DIR / "chunk_embeddings.npy"
    if not emb_path.exists():
        print(f"Error: {emb_path} not found. Run scripts/embed_chunks.py first.")
        return

    embeddings = np.load(emb_path)

    print(f"Building index for {len(embeddings)} chunks...")
    dim = embeddings.shape[1]

    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)

    CHUNK_FAISS_INDEX.parent.mkdir(parents=True, exist_ok=True)

    faiss.write_index(index, str(CHUNK_FAISS_INDEX))
    print(f"Index saved to {CHUNK_FAISS_INDEX}")


if __name__ == "__main__":
    main()
