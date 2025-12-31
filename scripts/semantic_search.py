from pathlib import Path
import sqlite3
import faiss
from sentence_transformers import SentenceTransformer
import yaml
import numpy as np

CONFIG = yaml.safe_load(open("config.yaml"))

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


DB_PATH = Path(CONFIG["storage"]["db_path"])

INDEX_PATH = f"{Path(CONFIG['storage']['processed_dir'])}/faiss.index"
IDS_PATH = f"{Path(CONFIG['storage']['processed_dir'])}/paper_ids.npy"


def load_metadata(paper_ids):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    results = []
    for pid in paper_ids:
        cur.execute(
            """
            SELECT title, abstract, published
            FROM papers WHERE paper_id=?
        """,
            (pid,),
        )
        row = cur.fetchone()
        if row:
            results.append(
                {
                    "paper_id": pid,
                    "title": row[0],
                    "abstract": row[1][:500] + "....",
                    "published": row[2],
                }
            )
        conn.close()
        return results


def search(query, top_k=10):
    model = SentenceTransformer(MODEL_NAME)

    query_vec = model.encode([query], normalize_embeddings=True)
    index = faiss.read_index(INDEX_PATH)
    paper_ids = np.load(IDS_PATH)

    scores, indices = index.search(query_vec, top_k)
    matched_ids = [paper_ids[i] for i in indices[0]]

    results = load_metadata(matched_ids)
    return results


if __name__ == "__main__":
    query = input("Enter query: ")
    results = search(query)

    for i, r in enumerate(results, 1):
        print(f"\n{i} , {r['title']} ({r['published']})")
        print(r["abstract"])
