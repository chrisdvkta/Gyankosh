from pathlib import Path

import faiss
import numpy as np


DATA_DIR = Path("data/processed")

embeddings = np.load(DATA_DIR / "embeddings.npy")

dim = embeddings.shape[1]

index = faiss.IndexFlatIP(dim)
index.add(embeddings)

faiss.write_index(index, str(DATA_DIR / "faiss.index"))
