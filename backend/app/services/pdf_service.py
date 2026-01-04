"""
PDF Processing Service for extracting text from arXiv PDFs.

This service handles:
1. Downloading PDFs from arXiv
2. Extracting text using PyMuPDF
3. Chunking text for Q&A context
4. Caching extracted text to avoid re-processing
"""

import hashlib
import io
import re
from pathlib import Path
from typing import Optional, List, Dict
from functools import lru_cache

import httpx
import fitz  # PyMuPDF

from app.config import BASE_DIR

# Cache directory for extracted PDF text
PDF_CACHE_DIR = BASE_DIR / "data" / "pdf_cache"
PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)


class PDFService:
    """Service for processing and caching PDF content from arXiv."""

    def __init__(self):
        self.cache_dir = PDF_CACHE_DIR
        self._text_cache: Dict[str, str] = {}  # In-memory cache

    def _get_pdf_url(self, paper_id: str) -> str:
        """Get arXiv PDF URL from paper ID."""
        # Remove version suffix if present (e.g., 2512.16280v2 -> 2512.16280)
        base_id = re.sub(r"v\d+$", "", paper_id)
        return f"https://arxiv.org/pdf/{base_id}"

    def _get_cache_path(self, paper_id: str) -> Path:
        """Get cache file path for a paper."""
        # Create a safe filename from paper_id
        safe_id = paper_id.replace("/", "_").replace(".", "_")
        return self.cache_dir / f"{safe_id}.txt"

    def _load_from_cache(self, paper_id: str) -> Optional[str]:
        """Load extracted text from cache."""
        # Check in-memory cache first
        if paper_id in self._text_cache:
            return self._text_cache[paper_id]

        # Check file cache
        cache_path = self._get_cache_path(paper_id)
        if cache_path.exists():
            text = cache_path.read_text(encoding="utf-8")
            self._text_cache[paper_id] = text  # Store in memory
            return text

        return None

    def _save_to_cache(self, paper_id: str, text: str) -> None:
        """Save extracted text to cache."""
        self._text_cache[paper_id] = text
        cache_path = self._get_cache_path(paper_id)
        cache_path.write_text(text, encoding="utf-8")

    async def download_pdf(self, paper_id: str) -> bytes:
        """Download PDF from arXiv."""
        url = self._get_pdf_url(paper_id)

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(
                url,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (Research Bot; academic use)"},
            )
            response.raise_for_status()
            return response.content

    def extract_text_from_bytes(self, pdf_bytes: bytes) -> str:
        """Extract text from PDF bytes using PyMuPDF."""
        text_parts = []

        try:
            # Open PDF from bytes
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")

            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text()

                if text.strip():
                    # Add page marker for reference
                    text_parts.append(f"[Page {page_num + 1}]\n{text}")

            doc.close()
        except Exception as e:
            raise ValueError(f"Failed to extract text from PDF: {e}")

        full_text = "\n\n".join(text_parts)

        # Clean up the text
        full_text = self._clean_text(full_text)

        return full_text

    def _clean_text(self, text: str) -> str:
        """Clean extracted PDF text."""
        # Remove excessive whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Remove form feed characters
        text = text.replace("\x0c", "")
        # Remove excessive spaces
        text = re.sub(r" {2,}", " ", text)
        # Fix common OCR issues
        text = text.replace("ﬁ", "fi")
        text = text.replace("ﬂ", "fl")
        text = text.replace("—", "-")
        return text.strip()

    async def get_paper_text(self, paper_id: str, force_refresh: bool = False) -> str:
        """
        Get full text of a paper, using cache if available.

        Args:
            paper_id: arXiv paper ID
            force_refresh: If True, bypass cache and re-download PDF

        Returns:
            Extracted text from the PDF
        """
        # Check cache first (unless forcing refresh)
        if not force_refresh:
            cached = self._load_from_cache(paper_id)
            if cached:
                return cached

        # Download and extract
        print(f"Downloading PDF for paper {paper_id}...")
        pdf_bytes = await self.download_pdf(paper_id)

        print(f"Extracting text from PDF...")
        text = self.extract_text_from_bytes(pdf_bytes)

        # Cache the result
        self._save_to_cache(paper_id, text)

        print(f"Extracted {len(text)} characters from PDF")
        return text

    def chunk_text(
        self,
        text: str,
        chunk_size: int = 1500,
        overlap: int = 200,
    ) -> List[Dict[str, str]]:
        """
        Split text into overlapping chunks for Q&A context.

        Args:
            text: Full text to chunk
            chunk_size: Target size of each chunk in characters
            overlap: Number of characters to overlap between chunks

        Returns:
            List of chunk dictionaries with 'content' and 'metadata'
        """
        chunks = []
        start = 0

        while start < len(text):
            end = start + chunk_size

            # Try to break at paragraph boundary
            if end < len(text):
                # Look for paragraph break near the end
                break_point = text.rfind("\n\n", start, end)
                if break_point > start + chunk_size // 2:
                    end = break_point

            chunk_text = text[start:end].strip()

            if chunk_text:
                # Extract page number if present
                page_match = re.search(r"\[Page (\d+)\]", chunk_text)
                page = page_match.group(1) if page_match else "unknown"

                chunks.append(
                    {
                        "content": chunk_text,
                        "start_char": start,
                        "end_char": end,
                        "page": page,
                    }
                )

            start = end - overlap

        return chunks

    def get_relevant_chunks(
        self,
        chunks: List[Dict[str, str]],
        query: str,
        top_k: int = 5,
    ) -> List[Dict[str, str]]:
        """
        Semantic similarity-based chunk retrieval using embeddings.

        Args:
            chunks: List of text chunks
            query: User question
            top_k: Number of chunks to return

        Returns:
            Top-k most relevant chunks based on semantic similarity
        """
        from app.services.embedding_service import EmbeddingService
        import numpy as np

        if not chunks:
            return []

        # Generate query embedding
        query_embedding = EmbeddingService.encode(query)

        # Generate embeddings for all chunks
        chunk_texts = [chunk["content"] for chunk in chunks]
        chunk_embeddings = EmbeddingService.encode_batch(chunk_texts)

        # Calculate cosine similarity
        # Normalize vectors
        query_norm = query_embedding / np.linalg.norm(query_embedding)
        chunk_norms = chunk_embeddings / np.linalg.norm(chunk_embeddings, axis=1, keepdims=True)

        # Compute similarities
        similarities = np.dot(chunk_norms, query_norm.T).flatten()

        # Get top-k indices
        top_indices = np.argsort(similarities)[::-1][:top_k]

        # Return top chunks with their similarity scores
        relevant_chunks = []
        for idx in top_indices:
            chunk = chunks[idx].copy()
            chunk["similarity_score"] = float(similarities[idx])
            relevant_chunks.append(chunk)

        return relevant_chunks

    def is_cached(self, paper_id: str) -> bool:
        """Check if paper text is already cached."""
        return paper_id in self._text_cache or self._get_cache_path(paper_id).exists()

    def clear_cache(self, paper_id: Optional[str] = None) -> None:
        """Clear cache for a specific paper or all papers."""
        if paper_id:
            self._text_cache.pop(paper_id, None)
            cache_path = self._get_cache_path(paper_id)
            if cache_path.exists():
                cache_path.unlink()
        else:
            self._text_cache.clear()
            for cache_file in self.cache_dir.glob("*.txt"):
                cache_file.unlink()


# Singleton instance
pdf_service = PDFService()
