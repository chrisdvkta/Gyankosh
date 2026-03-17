"""
Topic Clustering Service - Discover research topics using embedding clustering.
"""

import json
import faiss
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional
from collections import Counter
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer

from app.config import FAISS_INDEX, IDS_PATH, DATA_DIR


class TopicService:
    """Service for discovering and managing research topics via clustering."""

    _instance = None
    _index = None
    _paper_ids = None
    _topics_cache = None
    _cache_path = DATA_DIR / "topics_cache.json"

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._load_index()
            cls._load_cache()
        return cls._instance

    @classmethod
    def _load_index(cls):
        """Load FAISS index and paper ID mapping."""
        if not FAISS_INDEX.exists() or not IDS_PATH.exists():
            print(f"WARNING: FAISS index not found at {FAISS_INDEX}")
            cls._index = None
            cls._paper_ids = None
            return

        cls._index = faiss.read_index(str(FAISS_INDEX))
        cls._paper_ids = np.load(str(IDS_PATH), allow_pickle=True)
        print(f"TopicService: Loaded {len(cls._paper_ids)} papers from FAISS index")

    @classmethod
    def _load_cache(cls):
        """Load cached topics if available."""
        if cls._cache_path.exists():
            try:
                with open(cls._cache_path, "r") as f:
                    cls._topics_cache = json.load(f)
                print(f"TopicService: Loaded {len(cls._topics_cache)} cached topics")
            except Exception as e:
                print(f"TopicService: Failed to load cache: {e}")
                cls._topics_cache = None

    def _save_cache(self, topics: List[Dict]):
        """Save topics to cache."""
        try:
            with open(self._cache_path, "w") as f:
                json.dump(topics, f)
            self._topics_cache = topics
            print(f"TopicService: Saved {len(topics)} topics to cache")
        except Exception as e:
            print(f"TopicService: Failed to save cache: {e}")

    def get_topics(self, use_cache: bool = True) -> List[Dict]:
        """
        Get research topics. Uses cache if available and requested.

        Returns:
            List of topic dicts with id, name, keywords, paperCount, trend
        """
        if use_cache and self._topics_cache is not None:
            return self._topics_cache

        # Generate topics from embeddings
        return self._generate_topics()

    def _generate_topics(
        self,
        n_clusters: int = 12,
        top_keywords: int = 5,
    ) -> List[Dict]:
        """
        Generate topics by clustering paper embeddings.

        Args:
            n_clusters: Number of topic clusters
            top_keywords: Keywords per topic

        Returns:
            List of topic dictionaries
        """
        if self._index is None or self._paper_ids is None:
            return self._get_fallback_topics()

        print(f"TopicService: Generating {n_clusters} topics from {len(self._paper_ids)} papers...")

        # Extract all embeddings from FAISS
        n_papers = len(self._paper_ids)
        embeddings = np.zeros((n_papers, self._index.d), dtype=np.float32)

        for i in range(n_papers):
            embeddings[i] = self._index.reconstruct(i)

        # Cluster embeddings
        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        cluster_labels = kmeans.fit_predict(embeddings)

        # Count papers per cluster
        cluster_counts = Counter(cluster_labels)

        # Get paper abstracts for keyword extraction (from database)
        topics = []

        for cluster_id in range(n_clusters):
            cluster_paper_ids = [
                str(self._paper_ids[i])
                for i in range(n_papers)
                if cluster_labels[i] == cluster_id
            ]

            paper_count = len(cluster_paper_ids)

            # Generate topic name and keywords from cluster
            keywords = self._extract_keywords_for_cluster(cluster_paper_ids, top_keywords)
            name = self._generate_topic_name(keywords)

            # Determine trend (simplified - could be enhanced with time-based analysis)
            trend = self._determine_trend(cluster_id, paper_count, n_papers)

            topics.append({
                "id": str(cluster_id + 1),
                "name": name,
                "keywords": keywords,
                "paperCount": paper_count,
                "trend": trend,
                "paper_ids": cluster_paper_ids[:100],  # Store sample for drilling down
            })

        # Sort by paper count descending
        topics.sort(key=lambda x: x["paperCount"], reverse=True)

        # Re-assign IDs after sorting
        for i, topic in enumerate(topics):
            topic["id"] = str(i + 1)

        # Cache the results
        self._save_cache(topics)

        return topics

    def _extract_keywords_for_cluster(
        self,
        paper_ids: List[str],
        top_k: int = 5
    ) -> List[str]:
        """
        Extract representative keywords for a cluster using TF-IDF.
        Falls back to category-based keywords if database unavailable.
        """
        # Try to load abstracts from database
        try:
            from app.db.session import SessionLocal
            from app.db.models import Paper

            db = SessionLocal()
            try:
                # Get papers for this cluster
                papers = db.query(Paper).filter(
                    Paper.paper_id.in_(paper_ids[:200])  # Limit for performance
                ).all()

                if not papers:
                    return self._fallback_keywords()

                # Combine title and abstract for each paper
                documents = [
                    f"{p.title} {p.abstract}" for p in papers
                ]

                # Use TF-IDF to find important terms
                vectorizer = TfidfVectorizer(
                    max_features=1000,
                    stop_words='english',
                    ngram_range=(1, 2),
                    min_df=2,
                    max_df=0.8,
                )

                try:
                    tfidf_matrix = vectorizer.fit_transform(documents)
                except ValueError:
                    return self._fallback_keywords()

                # Get feature names and average TF-IDF scores
                feature_names = vectorizer.get_feature_names_out()
                avg_scores = np.array(tfidf_matrix.mean(axis=0)).flatten()

                # Get top keywords
                top_indices = avg_scores.argsort()[-top_k * 2:][::-1]

                # Filter out generic terms and select best
                keywords = []
                generic_terms = {'method', 'paper', 'approach', 'model', 'result', 'using', 'based', 'propose', 'proposed', 'show', 'work'}

                for idx in top_indices:
                    term = feature_names[idx]
                    # Skip very short terms or generic ones
                    if len(term) > 2 and term.lower() not in generic_terms:
                        keywords.append(term)
                        if len(keywords) >= top_k:
                            break

                return keywords if keywords else self._fallback_keywords()

            finally:
                db.close()

        except Exception as e:
            print(f"TopicService: Keyword extraction failed: {e}")
            return self._fallback_keywords()

    def _fallback_keywords(self) -> List[str]:
        """Return generic ML keywords as fallback."""
        import random
        all_keywords = [
            "neural network", "deep learning", "transformer", "attention",
            "classification", "detection", "segmentation", "generation",
            "representation", "embedding", "optimization", "training",
            "reinforcement", "supervised", "unsupervised", "self-supervised",
        ]
        return random.sample(all_keywords, 5)

    def _generate_topic_name(self, keywords: List[str]) -> str:
        """Generate a topic name from keywords."""
        if not keywords:
            return "General Machine Learning"

        # Use first keyword as base, capitalize properly
        name = keywords[0].title()

        # Map common terms to better names
        name_mappings = {
            "Language Model": "Large Language Models",
            "Neural Network": "Neural Networks",
            "Deep Learning": "Deep Learning",
            "Reinforcement Learning": "Reinforcement Learning",
            "Computer Vision": "Computer Vision",
            "Natural Language": "Natural Language Processing",
            "Graph Neural": "Graph Neural Networks",
            "Object Detection": "Object Detection",
            "Image Classification": "Image Classification",
            "Speech Recognition": "Speech Recognition",
            "Recommendation System": "Recommendation Systems",
            "Generative Model": "Generative Models",
            "Transformer": "Transformer Architectures",
            "Attention Mechanism": "Attention Mechanisms",
            "Federated Learning": "Federated Learning",
            "Transfer Learning": "Transfer Learning",
        }

        for key, mapped_name in name_mappings.items():
            if key.lower() in name.lower():
                return mapped_name

        return name

    def _determine_trend(
        self,
        cluster_id: int,
        paper_count: int,
        total_papers: int
    ) -> str:
        """
        Determine trend for a topic.
        In a real implementation, this would analyze publication dates.
        """
        # Simple heuristic based on relative size
        percentage = paper_count / total_papers

        if percentage > 0.15:
            return "up"
        elif percentage < 0.05:
            return "down"
        else:
            return "stable"

    def _get_fallback_topics(self) -> List[Dict]:
        """Return predefined topics when clustering is unavailable."""
        return [
            {
                "id": "1",
                "name": "Large Language Models",
                "keywords": ["GPT", "LLM", "language model", "pre-training", "fine-tuning"],
                "paperCount": 0,
                "trend": "up",
            },
            {
                "id": "2",
                "name": "Computer Vision",
                "keywords": ["image", "vision", "CNN", "detection", "segmentation"],
                "paperCount": 0,
                "trend": "stable",
            },
            {
                "id": "3",
                "name": "Reinforcement Learning",
                "keywords": ["RL", "policy", "reward", "agent", "Q-learning"],
                "paperCount": 0,
                "trend": "stable",
            },
            {
                "id": "4",
                "name": "Graph Neural Networks",
                "keywords": ["GNN", "graph", "node", "message passing", "GCN"],
                "paperCount": 0,
                "trend": "up",
            },
            {
                "id": "5",
                "name": "Natural Language Processing",
                "keywords": ["NLP", "text", "sentiment", "parsing", "NER"],
                "paperCount": 0,
                "trend": "stable",
            },
        ]

    def get_papers_for_topic(self, topic_id: str, limit: int = 20) -> List[str]:
        """Get paper IDs belonging to a specific topic."""
        topics = self.get_topics()

        for topic in topics:
            if topic["id"] == topic_id:
                return topic.get("paper_ids", [])[:limit]

        return []

    def refresh_topics(self) -> List[Dict]:
        """Force regenerate topics (bypass cache)."""
        return self._generate_topics()

    def is_available(self) -> bool:
        """Check if the service is properly initialized."""
        return self._index is not None and self._paper_ids is not None


# Singleton instance
topic_service = TopicService()
