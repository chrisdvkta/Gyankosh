import faiss
import numpy as np
from app.config import CHUNK_FAISS_INDEX, CHUNK_IDS_PATH
from app.services.embedding_service import EmbeddingService


class SemanticSearchService:
    def __init__(self):
        if CHUNK_FAISS_INDEX.exists() and CHUNK_IDS_PATH.exists():
            self.index = faiss.read_index(str(CHUNK_FAISS_INDEX))
            self.chunk_ids = np.load(str(CHUNK_IDS_PATH))
        else:
            self.index = None
            self.chunk_ids = None

    def search(self, query: str, top_k: int = 10):
        if self.index is None:
            return []

        query_vec = EmbeddingService.encode(query)
        scores, indices = self.index.search(query_vec, top_k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx != -1 and idx < len(self.chunk_ids):
                results.append(
                    {"chunk_id": int(self.chunk_ids[idx]), "score": float(score)}
                )
        return results
