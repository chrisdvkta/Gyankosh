from sentence_transformers import SentenceTransformer

from app.config import MODEL_NAME


class EmbeddingService:
    _model = None

    @classmethod
    def get_model(cls):
        if cls._model is None:
            cls._model = SentenceTransformer(MODEL_NAME)
        return cls._model

    @classmethod
    def encode(cls, text: str):
        model = cls.get_model()
        return model.encode([text], normalize_embeddings=True)

    @classmethod
    def encode_batch(cls, texts: list[str]):
        """Encode a batch of texts into embeddings."""
        model = cls.get_model()
        return model.encode(texts, normalize_embeddings=True)
