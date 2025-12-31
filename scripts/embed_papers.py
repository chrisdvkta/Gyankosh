from pathlib import Path
import sqlite3
from sentence_transformers import SentenceTransformer
import yaml
import numpy as np

CONFIG = yaml.safe_load(open("config.yaml"))

DB_PATH = CONFIG["storage"]["db_path"]
OUT_DIR = Path(CONFIG["storage"]["processed_dir"])
OUT_DIR.mkdir(exist_ok=True, parents=True)


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def load_papers():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT paper_id, abstract FROM papers")
    rows = cur.fetchall()
    conn.close()
    return rows


def main():
    model = SentenceTransformer(MODEL_NAME)

    papers = load_papers()
    paper_ids = []
    texts = []

    for pid, abs_text in papers:
        paper_ids.append(pid)
        texts.append(abs_text)

    embeddings = model.encode(
        texts, batch_size=32, show_progress_bar=True, normalize_embeddings=True
    )

    np.save(OUT_DIR / "embeddings.npy", embeddings)
    np.save(OUT_DIR / "paper_ids.npy", np.array(paper_ids))

    print(f"generated embeddings for {len(embeddings)} papers")


if __name__ == "__main__":
    main()
