# AI CS Research Platform

An AI-powered research discovery platform for Computer Science papers. The project combines semantic search, topic clustering, retrieval-augmented question answering, paper summarization, related-paper discovery, bookmarks, and authenticated chat history.

The backend is the core of the system. It ingests arXiv metadata, stores paper records in Postgres, builds embedding indexes with FAISS, and serves retrieval and generation APIs through FastAPI. The frontend provides the user experience for searching, exploring topics, reading papers, and asking questions.

## What It Does

- Semantic search over paper chunks using dense embeddings and FAISS.
- Related-paper recommendations based on embedding similarity.
- Topic clustering to discover research themes from the corpus.
- RAG-based Q&A over the corpus or a specific paper.
- PDF-enhanced Q&A that works over full extracted arXiv PDFs.
- AI-generated paper summaries with contribution, methodology, and results.
- User accounts with saved papers and chat session history.

## Core Stack

- Backend: FastAPI, SQLAlchemy, PostgreSQL, FAISS
- ML/NLP: Sentence Transformers, Cross-Encoder reranking, local causal LLM via Transformers
- PDF processing: PyMuPDF, httpx
- Frontend: Next.js, React, Tailwind CSS, Framer Motion

## Project Structure

- `backend/` - FastAPI app, database models, services, and API routes
- `frontend/` - Next.js UI
- `scripts/` - data ingestion, embedding, and index-building scripts
- `config.yaml` - arXiv ingestion configuration
- `data/` - processed artifacts, caches, and indexes

## Main Backend Features

### Semantic Search

Searches paper chunks by meaning rather than exact keywords.

Pipeline:
1. Encode the query with `sentence-transformers/all-MiniLM-L6-v2`
2. Search a FAISS chunk index with inner product similarity
3. Fetch the matching chunk and paper metadata from the database

### Topic Clustering

Discovers research topics from the paper corpus.

Pipeline:
1. Reconstruct paper embeddings from the FAISS paper index
2. Cluster them with KMeans
3. Extract representative keywords with TF-IDF
4. Generate human-readable topic names

### RAG Q&A

Answers questions using retrieved evidence from the corpus.

Pipeline:
1. Retrieve candidate chunks
2. Rerank them with a cross-encoder
3. Build a prompt from the best evidence
4. Generate the answer with a local LLM

### PDF Q&A

Extends RAG to the full extracted PDF of a single paper.

Pipeline:
1. Download the PDF from arXiv if needed
2. Extract and cache text with PyMuPDF
3. Chunk the full paper text
4. Rank the chunks against the question
5. Generate a grounded answer with page sources

## Data Ingestion Flow

1. Read `config.yaml`
2. Fetch paper metadata from the arXiv API
3. Store papers in the database
4. Download and extract PDFs
5. Split PDFs into chunks
6. Create embeddings
7. Build FAISS indexes

This preprocessing pipeline is what powers search, topic discovery, related papers, and Q&A.

## Configuration

### `config.yaml`

Controls arXiv ingestion.

- `categories` - arXiv categories to fetch
- `start_year` - starting year for the dataset
- `max_results` - maximum number of papers to ingest
- `batch_size` - batch size for arXiv API pagination

### Environment Variables

- `DATABASE_URL` - database connection string
- `SECRET_KEY` - JWT signing key
- `NEXT_PUBLIC_API_URL` - frontend API base URL

If `DATABASE_URL` is not set, the backend defaults to:

`postgresql+asyncpg://cs_user:cs_password@localhost:5432/cs_research`

## Running the Project

### 1. Create the database tables

```bash
python scripts/init_db.py
```

### 2. Ingest paper metadata from arXiv

```bash
python scripts/ingest_arxiv.py
```

### 3. Ingest PDFs and create chunks

```bash
python scripts/ingest_pdfs.py
```

### 4. Generate chunk embeddings

```bash
python scripts/embed_chunks.py
```

### 5. Build the FAISS chunk index

```bash
python scripts/build_chunk_index.py
```

### 6. Run the backend

```bash
python backend/run.py
```

The API runs on `http://localhost:8000`.

### 7. Run the frontend

```bash
cd frontend
npm install
npm run dev
```

The UI runs on `http://localhost:3000`.

## Notes

- The search and QA systems depend on the precomputed embedding and FAISS artifacts in `data/processed/`.
- Topic clustering uses embeddings for grouping and TF-IDF for naming topics.
- The app is designed to work as a research assistant for arXiv Computer Science papers.

## Archived Project

This repository contains the final version of the project as submitted and defended.
