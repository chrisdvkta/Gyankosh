import torch
import faiss
import numpy as np
from typing import List, Dict, Optional
from transformers import AutoModelForCausalLM, AutoTokenizer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import CHUNK_FAISS_INDEX, CHUNK_IDS_PATH
from app.db.models import Paper, PaperChunk
from app.services.embedding_service import EmbeddingService
from app.services.reranker_service import RerankerService
from app.services.pdf_service import pdf_service
from app.schemas.qa import ChatMessage

MODEL_NAME = "TinyLlama/TinyLlama-1.1B-Chat-v1.0"


class LocalQAModel:
    _tokenizer = None
    _model = None
    _device = None

    @classmethod
    def load(cls):
        if cls._model is None:
            cls._device = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"Loading QA Model ({MODEL_NAME}) on {cls._device}...")

            cls._tokenizer = AutoTokenizer.from_pretrained(
                MODEL_NAME,
                trust_remote_code=True,
            )
            cls._tokenizer.pad_token = cls._tokenizer.eos_token

            if cls._device == "cuda":
                cls._model = AutoModelForCausalLM.from_pretrained(
                    MODEL_NAME,
                    dtype=torch.float16,
                    device_map="auto",
                    low_cpu_mem_usage=True,
                    trust_remote_code=True,
                )
            else:
                cls._model = AutoModelForCausalLM.from_pretrained(
                    MODEL_NAME,
                    dtype=torch.float32,
                    trust_remote_code=True,
                )

            cls._model.eval()

            # Enable memory efficient attention if available
            if cls._device == "cuda" and hasattr(cls._model.config, "use_cache"):
                cls._model.config.use_cache = True

        return cls._tokenizer, cls._model, cls._device


class QAService:
    def __init__(self):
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
            # Limit to last 3 exchanges (6 messages) to save context
            for msg in history[-6:]:
                role = "User" if msg.role == "user" else "Assistant"
                history_str += f"{role}: {msg.content}\n"

        system_msg = f"""You are a helpful research assistant. Use the following research paper information to answer questions accurately and conversationally.

Research Papers:
{context}"""

        if history_str:
            user_msg = f"""Previous conversation:
{history_str}

Question: {question}"""
        else:
            user_msg = question

        prompt = f"""<|system|>
{system_msg}</s>
<|user|>
{user_msg}</s>
<|assistant|>
"""

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=1536,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=256,
                min_new_tokens=30,
                temperature=0.7,
                do_sample=True,
                repetition_penalty=1.15,
                top_p=0.9,
                top_k=50,
                pad_token_id=self.tokenizer.eos_token_id,
            )

        # Decode only the new tokens (skip the prompt)
        answer_text = self.tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1] :], skip_special_tokens=True
        )

        return {
            "answer": answer_text.strip(),
            "citations": citations,
        }

    async def summarize(self, paper_id: str, db: AsyncSession):
        """
        Generate a comprehensive summary using the full PDF content.

        This uses the PDF service to extract the complete paper text,
        which provides much better context than just the abstract.
        """
        try:
            full_text = await pdf_service.get_paper_text(paper_id)
        except Exception as e:
            print(f"Failed to get PDF for {paper_id}, falling back to DB chunks: {e}")
            stmt = (
                select(PaperChunk)
                .where(PaperChunk.paper_id == paper_id)
                .order_by(PaperChunk.id)
            )
            result = await db.execute(stmt)
            chunks = result.scalars().all()

            if not chunks:
                return "Paper not found or has no content."

            full_text = "\n".join([chunk.content for chunk in chunks])

        if not full_text or len(full_text) < 100:
            return "Could not extract meaningful content from the paper."

        # Take first 8000 characters for comprehensive summary
        # This captures intro, methodology, and results sections
        text_content = full_text[:8000]

        # TinyLlama chat format for summarization
        system_msg = """You are an expert research assistant specializing in academic paper analysis. Provide clear, structured summaries of research papers."""

        user_msg = f"""Summarize this academic paper in detail. Structure your response with these sections:

1. **Main Contribution**: What is the paper's primary goal or innovation?
2. **Methodology**: How did the authors approach the problem?
3. **Key Results**: What were the main findings or outcomes?

Paper Content:
{text_content}

Provide a detailed summary:"""

        prompt = f"""<|system|>
{system_msg}</s>
<|user|>
{user_msg}</s>
<|assistant|>
"""

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=1536,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=400,
                min_new_tokens=100,
                temperature=0.7,
                do_sample=True,
                repetition_penalty=1.2,
                top_p=0.9,
                top_k=50,
                pad_token_id=self.tokenizer.eos_token_id,
            )

        summary = self.tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1] :], skip_special_tokens=True
        )
        return summary.strip()

    async def answer_with_pdf(
        self,
        question: str,
        paper_id: str,
        history: Optional[List[ChatMessage]] = None,
        top_k: int = 5,
    ):
        """
        Answer a question using the full PDF content of a paper.

        This method:
        1. Downloads and extracts text from the paper's PDF (cached)
        2. Chunks the text into manageable pieces
        3. Retrieves the most relevant chunks for the question
        4. Generates an answer using the LLM

        Args:
            question: User's question
            paper_id: arXiv paper ID
            history: Conversation history
            top_k: Number of chunks to use as context

        Returns:
            Dict with answer, sources, and metadata
        """
        was_cached = pdf_service.is_cached(paper_id)

        try:
            full_text = await pdf_service.get_paper_text(paper_id)
        except Exception as e:
            return {
                "answer": f"Failed to retrieve PDF: {str(e)}",
                "sources": [],
                "paper_id": paper_id,
                "cached": False,
            }

        if not full_text or len(full_text) < 100:
            return {
                "answer": "Could not extract meaningful text from the PDF.",
                "sources": [],
                "paper_id": paper_id,
                "cached": was_cached,
            }

        # Chunk the text
        chunks = pdf_service.chunk_text(full_text, chunk_size=1500, overlap=200)

        if not chunks:
            return {
                "answer": "No content chunks could be created from the PDF.",
                "sources": [],
                "paper_id": paper_id,
                "cached": was_cached,
            }

        # Get relevant chunks for the question
        relevant_chunks = pdf_service.get_relevant_chunks(chunks, question, top_k=top_k)

        # Build context from relevant chunks
        context_parts = []
        sources = []

        for chunk in relevant_chunks:
            # Limit each chunk to 800 characters to prevent context overflow
            chunk_text = chunk["content"][:800]
            context_parts.append(chunk_text)
            sources.append(
                {
                    "page": chunk.get("page", "unknown"),
                    "preview": chunk["content"][:150] + "..."
                    if len(chunk["content"]) > 150
                    else chunk["content"],
                }
            )

        context = "\n\n".join(context_parts)

        # Build conversation history
        history_str = ""
        if history:
            # Keep last 3 exchanges for context
            for msg in history[-6:]:
                role = "User" if msg.role == "user" else "Assistant"
                history_str += f"{role}: {msg.content}\n"

        system_msg = f"""You are a helpful research assistant. Use the following excerpts from an academic paper to answer questions accurately and conversationally.

Paper Content:
{context}"""

        if history_str:
            user_msg = f"""Previous conversation:
{history_str}

Question: {question}"""
        else:
            user_msg = question

        prompt = f"""<|system|>
{system_msg}</s>
<|user|>
{user_msg}</s>
<|assistant|>
"""

        # Generate answer
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=1536,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=256,
                min_new_tokens=30,
                temperature=0.7,
                do_sample=True,
                repetition_penalty=1.15,
                top_p=0.9,
                top_k=50,
                pad_token_id=self.tokenizer.eos_token_id,
            )

        # Decode only the new tokens (skip the prompt)
        answer_text = self.tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1] :], skip_special_tokens=True
        )

        return {
            "answer": answer_text.strip(),
            "sources": sources,
            "paper_id": paper_id,
            "cached": was_cached,
        }

    def get_pdf_status(self, paper_id: str) -> Dict:
        """Check if a paper's PDF has been processed and cached."""
        is_cached = pdf_service.is_cached(paper_id)
        text_length = None

        if is_cached:
            cached_text = pdf_service._load_from_cache(paper_id)
            if cached_text:
                text_length = len(cached_text)

        return {
            "paper_id": paper_id,
            "is_cached": is_cached,
            "text_length": text_length,
        }
