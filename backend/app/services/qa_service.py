import torch
import faiss
import numpy as np
from typing import List, Dict, Optional
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import CHUNK_FAISS_INDEX, CHUNK_IDS_PATH
from app.db.models import Paper, PaperChunk
from app.services.embedding_service import EmbeddingService
from app.services.reranker_service import RerankerService
from app.schemas.qa import ChatMessage

MODEL_NAME = "google/flan-t5-large"


class LocalQAModel:
    _tokenizer = None
    _model = None
    _device = None

    @classmethod
    def load(cls):
        if cls._model is None:
            cls._device = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"Loading QA Model on {cls._device}...")

            cls._tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
            cls._model = AutoModelForSeq2SeqLM.from_pretrained(
                MODEL_NAME,
                dtype=torch.float16 if cls._device == "cuda" else torch.float32,
                device_map="auto" if cls._device == "cuda" else None,
            )
            cls._model.eval()

        return cls._tokenizer, cls._model, cls._device


class QAService:
    def __init__(self):
        # Load Chunk Index
        if not CHUNK_FAISS_INDEX.exists() or not CHUNK_IDS_PATH.exists():
            print(
                f"WARNING: Chunk index or IDs not found at {CHUNK_FAISS_INDEX} / {CHUNK_IDS_PATH}"
            )
            self.index = None
            self.chunk_ids = None
        else:
            print("Loading FAISS index for chunks...")
            self.index = faiss.read_index(str(CHUNK_FAISS_INDEX))
            self.chunk_ids = np.load(str(CHUNK_IDS_PATH))

        self.reranker = RerankerService()
        self.tokenizer, self.model, self.device = LocalQAModel.load()

    async def answer(
        self,
        question: str,
        db: AsyncSession,
        history: Optional[List[ChatMessage]] = None,
        top_k: int = 5,
        paper_id: Optional[str] = None,
    ):
        documents = []

        if paper_id:
            # Paper-Specific QA
            stmt = (
                select(PaperChunk, Paper).join(Paper).where(Paper.paper_id == paper_id)
            )
            result = await db.execute(stmt)
            rows = result.all()

            if not rows:
                return {"answer": "Paper not found or has no content.", "citations": []}

            for chunk, paper in rows:
                documents.append(
                    {
                        "paper_id": paper.paper_id,
                        "title": paper.title,
                        "abstract": chunk.content,
                        "chunk_id": chunk.id,
                    }
                )
        else:
            # Global QA
            if self.index is None:
                return {
                    "answer": "System not initialized (Index missing).",
                    "citations": [],
                }

            # 1. Retrieve Candidates
            query_vec = EmbeddingService.encode(question)
            scores, indices = self.index.search(query_vec, top_k * 3)

            retrieved_ids = []
            for idx in indices[0]:
                if idx != -1 and idx < len(self.chunk_ids):
                    retrieved_ids.append(int(self.chunk_ids[idx]))

            if not retrieved_ids:
                return {"answer": "No relevant information found.", "citations": []}

            stmt = (
                select(PaperChunk, Paper)
                .join(Paper)
                .where(PaperChunk.id.in_(retrieved_ids))
            )
            result = await db.execute(stmt)
            rows = result.all()

            for chunk, paper in rows:
                documents.append(
                    {
                        "paper_id": paper.paper_id,
                        "title": paper.title,
                        "abstract": chunk.content,
                        "chunk_id": chunk.id,
                    }
                )

        # Rerank (Common)
        if not documents:
            return {"answer": "No documents found.", "citations": []}

        reranked = self.reranker.rerank(
            query=question,
            documents=documents,
            top_k=top_k,
        )

        # Build Context
        context_parts = []
        citations = []
        seen_papers = set()

        for d in reranked:
            context_parts.append(f"Title: {d['title']}\nContent: {d['abstract']}")

            if d["paper_id"] not in seen_papers:
                citations.append({"paper_id": d["paper_id"], "title": d["title"]})
                seen_papers.add(d["paper_id"])

        context = "\n\n".join(context_parts)

        history_str = ""
        if history:
            # Limit to last 4 messages to save context window, we have 6k
            for msg in history[-4:]:
                role = "User" if msg.role == "user" else "Assistant"
                history_str += f"{role}: {msg.content}\n"

        prompt = f"""The following is a conversation between a User and an AI Assistant. The Assistant is helpful and uses the provided context to answer questions.

Context:
{context}

{history_str}User: {question}
Assistant:"""

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=2048,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=256,
                temperature=0.3,
                do_sample=True,
                repetition_penalty=1.2,
                top_p=0.9,
            )

        answer_text = self.tokenizer.decode(outputs[0], skip_special_tokens=True)

        return {
            "answer": answer_text.strip(),
            "citations": citations,
        }

    async def summarize(self, paper_id: str, db: AsyncSession):
        # Fetch chunks
        stmt = (
            select(PaperChunk)
            .where(PaperChunk.paper_id == paper_id)
            .order_by(PaperChunk.id)
        )
        result = await db.execute(stmt)
        chunks = result.scalars().all()

        if not chunks:
            return "Paper not found or has no content."

        # First 6000 chars (~1500 tokens)

        text_content = ""
        for chunk in chunks:
            if len(text_content) + len(chunk.content) < 6000:
                text_content += chunk.content + "\n"
            else:
                break

        prompt = f"""Provide a detailed and structured summary of the following academic paper content.
Focus on:
1. Main Contribution: What is the primary goal or innovation?
2. Methodology: How did the authors achieve their results?
3. Key Results: What were the main findings?

Content:
{text_content}

Detailed Summary:"""

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=2048,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=512,
                min_length=150,
                temperature=0.4,
                do_sample=True,
                repetition_penalty=1.5,
                top_p=0.9,
                length_penalty=1.0,
            )

        summary = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
        return summary
