"""
Related Papers Service - Find similar papers using FAISS embeddings.
"""

from typing import Dict, List, Optional

import faiss
import numpy as np
from app.config import FAISS_INDEX, IDS_PATH


class RelatedPapersService:
    """Service for finding related papers using embedding similarity."""

    _instance = None
    _index = None
    _paper_ids = None
    _id_to_idx = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._load_index()
        return cls._instance

    @classmethod
    def _load_index(cls):
        """Load FAISS index and paper ID mapping."""
        if not FAISS_INDEX.exists() or not IDS_PATH.exists():
            print(f"WARNING: Paper FAISS index not found at {FAISS_INDEX}")
            cls._index = None
            cls._paper_ids = None
            cls._id_to_idx = None
            return

        print("Loading paper FAISS index for related papers...")
        cls._index = faiss.read_index(str(FAISS_INDEX))
        cls._paper_ids = np.load(str(IDS_PATH), allow_pickle=True)

        # Create reverse mapping from paper_id to index
        cls._id_to_idx = {str(pid): idx for idx, pid in enumerate(cls._paper_ids)}
        print(f"Loaded {len(cls._paper_ids)} papers into related papers index")

    def get_related(
        self,
        paper_id: str,
        top_k: int = 5,
    ) -> List[Dict[str, any]]:
        """
        Find papers similar to the given paper using embedding similarity.

        Args:
            paper_id: The paper ID to find related papers for
            top_k: Number of related papers to return

        Returns:
            List of dicts with paper_id and similarity score
        """
        if self._index is None or self._paper_ids is None:
            return []

        # Check if paper exists in index
        if paper_id not in self._id_to_idx:
            return []

        idx = self._id_to_idx[paper_id]

        # Reconstruct the paper's embedding from the index
        try:
            embedding = self._index.reconstruct(int(idx)).reshape(1, -1)
        except Exception as e:
            print(f"Error reconstructing embedding for {paper_id}: {e}")
            return []

        # Search for similar papers (top_k + 1 to exclude self)
        scores, indices = self._index.search(embedding, top_k + 1)

        related = []
        for score, result_idx in zip(scores[0], indices[0]):
            if result_idx >= 0 and result_idx < len(self._paper_ids):
                pid = str(self._paper_ids[result_idx])
                # Exclude the query paper itself
                if pid != paper_id:
                    related.append(
                        {
                            "paper_id": pid,
                            "score": float(score),
                        }
                    )

        return related[:top_k]

    def is_available(self) -> bool:
        """Check if the service is properly initialized."""
        return self._index is not None and self._paper_ids is not None


related_service = RelatedPapersService()
