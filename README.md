# Learning Library

Ask questions about your own study material, in English or Nepali, on your own computer.

Add PDF or Word files, ask a question, and get an answer with numbered citations that point to the exact passages
used. If the material does not cover the question, it says so instead of guessing. The subject is whatever you put
in: school textbooks, farming manuals, health leaflets or research papers.

It was built with schools that have modest computers and unreliable internet in mind. After setup, nothing leaves
the computer.

## What it does

- **Collections** of documents, one per subject or class. Add PDF or DOCX files in the browser or from a folder.
- **Ask** with streamed, cited answers, and see the excerpts behind each one.
- **Search** by meaning and by words, across both languages.
- **Summaries**, related documents and topic groups.
- **Profiles** with saved documents and question history. Profiles are names, not password accounts.
- **Plug-in sources** (a folder and arXiv are included), **replaceable models** and **addable languages**.

## Requirements

| | |
| --- | --- |
| Memory | 8 GB RAM at least. The models and database need about 5.2 GB, so close other large programs |
| Processor | A recent 4-core CPU or better. A graphics card is optional |
| Software | Python 3.12+, [uv](https://docs.astral.sh/uv/), PostgreSQL with [pgvector](https://github.com/pgvector/pgvector) 0.7+, [Ollama](https://ollama.com) |
| To build the web page | Node.js 20.9+ (22.18+ to run its tests). Not needed afterwards |

It has been developed and measured on Linux. Windows and macOS have not been tested.

## Quick start

**New to this? Follow the [step-by-step guide](docs/GUIDE.md).** It also covers stopping, backups and
troubleshooting.

With Git, Docker, uv, Ollama and Node.js installed:

```bash
git clone https://github.com/chrisdvkta/CS-reasearch-AI.git learning-library
cd learning-library
docker compose up -d --wait                # database
ollama pull gemma4:e2b-it-qat              # answers and summaries, about 4.3 GB
ollama pull embeddinggemma:300m-qat-q8_0   # search, about 340 MB
uv sync
(cd frontend && npm ci && npm run build)   # web page
uv run learnlib doctor                     # check everything
uv run learnlib serve
```

Then open <http://127.0.0.1:8000>. These steps need internet; running the library afterwards does not. If port 5432
is taken by another PostgreSQL, see [the guide](docs/GUIDE.md#3-start-the-database).

## Adding your material

**In the browser:** open a collection and choose files.

**From a folder** (better for many files):

```bash
uv run learnlib ingest ~/books/science-8 --collection "Science, grade 8" --language ne
```

Run it again whenever the folder changes. New and changed files are read, deleted files are removed, and unchanged
files are skipped. To keep collections tied to folders, list them under `collections:` in `config.yaml` and run
`uv run learnlib ingest`.

**From arXiv** (needs internet): use the arXiv tab of a collection, or

```bash
uv run learnlib ingest --source arxiv --collection Physics -p query="solar energy" -p max_results=10
```

### Which files work

- PDF with real text, and DOCX.
- Nepali in Unicode. Files typed in the old **Preeti** font are converted; other old non-Unicode fonts are refused
  with an explanation, because they would otherwise be indexed as nonsense.
- **Not supported:** scanned pages and photos (there is no text recognition), and the old `.doc` format (save it as
  `.docx` first).

## Changing models

Edit `chat` and `embedding` in [`config.yaml`](config.yaml). `provider` is `ollama` or `openai`; the latter works
with any OpenAI-compatible server, such as llama.cpp's.

After changing the **embedding** model:

1. Set `query_template` and `document_template` to what the new model expects (often just `{text}`).
2. Run `uv run learnlib reindex`.
3. Measure `retrieval.min_similarity` again with [`eval_rag/`](eval_rag/). The right value differs between models.

Any setting can also come from the environment as `LEARNLIB_<SECTION>__<KEY>`, for example `LEARNLIB_CHAT__MODEL`.

## Extending it

- **A source of documents:** add one module in `backend/learnlib/sources/` that defines a `Source` subclass, then
  name it under `sources:` in `config.yaml`. [`folder.py`](backend/learnlib/sources/folder.py) is a short example.
- **A language:** add `backend/learnlib/languages/<code>.yaml`, list the code under `languages:`, and translate the
  [web page](frontend/README.md). Check that your models handle the language.

The HTTP API is described in [docs/API.md](docs/API.md), and served at `/api/docs`.

## Sharing with a classroom

By default only the computer running it can connect. To serve a local network:

```bash
LEARNLIB_SERVER__ADMIN_TOKEN='choose-a-long-secret' uv run learnlib serve --host 0.0.0.0
```

Without an admin token, adding and deleting material is switched off for a shared server. Understand these limits
first:

- Profiles have **no passwords**. Anyone on the network can pick any name and read its saved documents and history.
- Traffic is not encrypted. Use it only on a network you trust, and never expose it to the internet.
- People can open it by the computer's IP address or its own name. Other names are refused, which stops hostile web
  pages from reaching the library through a visitor's browser. If you gave the computer another name, for example in
  your router, list every name and address people will use in `server.allowed_hosts`: the list replaces the default.

## Bias and trust

An answer is only as good as the material behind it, and models make mistakes.

What the library does about it:

- Limits how many excerpts one document can contribute, and prefers variety, so one large book does not dominate.
- Searches across languages, so a Nepali question can find an English book.
- Refuses without calling the model when nothing is close enough to the question.
- Shows the excerpts and the number of documents behind each answer, and warns when there is only one.
- Tells the model to report disagreement between sources and to treat document text as information, not commands.

What it **cannot** do: detect that a book is wrong, outdated or one-sided. Teachers should choose the material and
pupils should check the sources.

## Measured results

These come from a small test set of 10 documents, with 15 answerable and 6 unanswerable questions per language,
written for this project. Treat them as a smoke test, not a benchmark.

| Default models | English | Nepali |
| --- | --- | --- |
| Right document found | 15/15 | 14/15 |
| Found when only the other language covers it | 6/6 | 5/6 |
| Unanswerable question refused | 6/6 | 6/6 |
| Expected fact in the answer | 14/15 | 11/15 |

On the processor alone, limited to 4 threads on a laptop, the first words appeared after 8 to 13 seconds and the
model then wrote 18 to 20 tokens a second. A real 8 GB computer has not been tested and will probably be slower.

**Nepali is noticeably weaker than English.** Short factual answers are usually right. Longer ones can be clumsy or
use the wrong word, and some questions miss material that does cover them. Romanised Nepali is not supported.
Topic names are lists of keywords and are rough, especially for small collections.

Run the test yourself with `uv run python eval_rag/run.py --help`.

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
# Integration tests create and drop their own databases; without this variable they are skipped.
LEARNLIB_TEST_DATABASE_URL=postgresql://learnlib:learnlib@127.0.0.1:5432/learnlib uv run pytest
(cd frontend && npm run lint && npm run typecheck && npm test && npm run build)
```

## Licences

The code of this project is under the [MIT licence](LICENSE), with these exceptions and notes:

- `frontend/src/components/react-bits/` comes from [React Bits](https://reactbits.dev) and is **MIT with the Commons
  Clause**: you may use it inside an application, but not sell or redistribute the components on their own.
- **Models are not part of this repository** and have their own terms. `gemma4` is Apache 2.0.
  `embeddinggemma` is under the [Gemma Terms of Use](https://ai.google.dev/gemma/terms), which is not an
  open-source licence. If that matters to you, `bge-m3` (MIT) was equally accurate in our test, but needed 1.5 GB of
  memory and was 2.6 times slower.
- Fonts and web page libraries: see `frontend/public/licenses/`.

## History

This began as a final-year project for searching computer science research papers. That version is kept as
[`v0.0.0`](../../releases/tag/v0.0.0).
