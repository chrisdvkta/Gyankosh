import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data/processed"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://cs_user:cs_password@localhost:5432/cs_research",
)


FAISS_INDEX = BASE_DIR / "data/processed/faiss.index"
IDS_PATH = BASE_DIR / "data/processed/paper_ids.npy"

CHUNK_FAISS_INDEX = BASE_DIR / "data/processed/chunk_faiss.index"
CHUNK_IDS_PATH = BASE_DIR / "data/processed/chunk_ids.npy"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
