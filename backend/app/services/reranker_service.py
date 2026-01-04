from re import M
from typing import List
from sentence_transformers import CrossEncoder
import torch


MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class RerankerService:
    _model = None
    _device = None

    @classmethod
    def load(cls):
        if cls._model is None:
            cls._device = "cuda" if torch.cuda.is_available() else "cpu"

            cls._model = CrossEncoder(MODEL_NAME, device=cls._device)

        return cls._model

    def rerank(self, query: str, documents: List[dict], top_k: int):
        """
        documents = [
            {
              "paper_id": ...,
              "title": ...,
              "abstract": ...
            }
        ]
        """

        model = self.load()

        pairs = [(query, f"{d['title']} {d['abstract']}") for d in documents]
        scores = model.predict(pairs)
        ranked = sorted(zip(documents, scores), key=lambda x: x[1], reverse=True)

        return [doc for doc, _ in ranked[:top_k]]
