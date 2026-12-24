# Running Learning Library

This guide takes a computer from nothing to asking questions about your own files. It has been followed on Linux.
Windows and macOS have not been tested.

**Internet is needed for the set-up only.** After that the library runs offline.

- [Set up (once)](#set-up-once)
- [Start and stop (every day)](#start-and-stop-every-day)
- [Use it](#use-it)
- [Share it with a classroom](#share-it-with-a-classroom)
- [Back up, reset and update](#back-up-reset-and-update)
- [When something goes wrong](#when-something-goes-wrong)

## Set up (once)

You need 8 GB of memory or more and about 10 GB of free disk space.

### 1. Install the tools

| Tool | What it is for | Check it is there |
| --- | --- | --- |
| [Git](https://git-scm.com/downloads) | downloading the code | `git --version` |
| [Docker](https://docs.docker.com/engine/install/) with Compose | running the database | `docker compose version` |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | running the program; it fetches Python itself | `uv --version` |
| [Ollama](https://ollama.com/download) | running the models | `ollama --version` |
| [Node.js](https://nodejs.org/en/download) 20.9 or newer | building the web page, once | `node --version` |

On Linux, if `docker` says *permission denied*, follow Docker's
[post-installation steps](https://docs.docker.com/engine/install/linux-postinstall/) and log in again.

### 2. Get the code

```bash
git clone https://github.com/chrisdvkta/CS-reasearch-AI.git learning-library
cd learning-library
```

Run every command below from this folder.

### 3. Start the database

```bash
docker compose up -d --wait
```

**If it says the port is already in use**, this computer already has a PostgreSQL on port 5432. Use another port:

1. `echo "LEARNLIB_DB_PORT=5434" > .env` and run the command above again.
2. In `config.yaml`, change `5432` to `5434` in `database.url`.

### 4. Download the models

```bash
ollama pull gemma4:e2b-it-qat              # writes the answers, about 4.3 GB
ollama pull embeddinggemma:300m-qat-q8_0   # finds the passages, about 340 MB
```

### 5. Install the program and build the web page

```bash
uv sync
cd frontend
npm ci
npm run build
cd ..
```

### 6. Check, then start

```bash
uv run learnlib doctor
```

A good result looks like this:

```
database       ok
model server   ok
chat model     gemma4:e2b-it-qat
embedding      embeddinggemma:300m-qat-q8_0
test vector    ok, 768 numbers
```

If anything says `PROBLEM`, the line under it says what to do. Then:

```bash
uv run learnlib serve
```

Open <http://127.0.0.1:8000>.

## Start and stop (every day)

**Start**, from the project folder:

```bash
docker compose up -d --wait
uv run learnlib serve
```

Ollama normally starts with the computer. If `doctor` says the model server is not answering, run `ollama serve` in
another terminal.

**Stop:** press <kbd>Ctrl</kbd>+<kbd>C</kbd> in the terminal running the library, then:

```bash
docker compose stop
```

This keeps all your collections. The models leave memory by themselves after a few minutes; `ollama ps` shows what
is loaded and `ollama stop <model>` frees it at once.

## Use it

1. Choose a name. It keeps your saved documents and history apart from other people's. There is no password.
2. Create a **collection**, for example *Science, class 8*.
3. Add PDF or DOCX files, up to 50 MB each and 20 at a time. A corrected version of a file is added next to the old
   one, even under the same name; delete the old one yourself.
4. When they are done, open **Ask** and type a question in English or Nepali.

The first answer after starting takes longer, because the model has to be loaded.

**Keep your original files.** The library stores the text it read from them, not the files.

### Many files at once

Put them in a folder and run:

```bash
uv run learnlib ingest ~/books/science-8 --collection "Science, class 8" --language ne
```

Run it again after changing the folder. Only new and changed files are read, and documents whose file is gone are
removed.

### Papers from arXiv

This needs internet. Use the **arXiv** tab of a collection, or:

```bash
uv run learnlib ingest --source arxiv --collection Physics -p query="solar energy" -p max_results=10
```

If a paper's PDF cannot be downloaded at that moment, only its abstract is added. Import it again later to get the rest.

## Share it with a classroom

Stop the library, then start it like this:

```bash
LEARNLIB_SERVER__ADMIN_TOKEN='choose-a-long-secret' uv run learnlib serve --host 0.0.0.0
```

Other computers open `http://<this computer's address>:8000`. On Linux, `hostname -I` shows the address. A firewall
may need to allow port 8000.

The address and the computer's own name (also with `.local` after it) work without any settings. If people use another
name, such as one set in your router, list every name and address they will use, without the port:

```bash
LEARNLIB_SERVER__ALLOWED_HOSTS='["library.lan", "192.168.1.5", "localhost"]'
```

The token (at least 8 characters) is asked for when someone adds or deletes material. Profiles have no passwords and
traffic is not encrypted, so use this only on a network you trust and never on the internet.

## Back up, reset and update

**Back up** all collections, profiles and history, with the database running:

```bash
docker compose exec -T db pg_dump -U learnlib learnlib > backup.sql
```

**Restore** a backup. This **replaces everything** in the database. Stop the library first, and do not start it again
until the last command has finished:

```bash
docker compose down -v
docker compose up -d --wait
docker compose exec -T db psql -U learnlib -q learnlib < backup.sql
```

**Start over** with an empty library. This **deletes everything** and cannot be undone:

```bash
docker compose down -v
```

**Update** to a newer version:

```bash
git pull
uv sync
cd frontend && npm ci && npm run build && cd ..
```

If `git pull` refuses because you edited `config.yaml`, run `git stash`, then `git pull`, then `git stash pop`.

## When something goes wrong

Start with `uv run learnlib doctor`. For the full details of an error, add `-v`: `uv run learnlib -v doctor`.

| Message or symptom | What to do |
| --- | --- |
| *The database is not answering* | `docker compose up -d --wait`. Check the port in `database.url` |
| *The database refused the user name or password* | You are probably talking to another PostgreSQL. See the port steps in [step 3](#3-start-the-database) |
| *The database named in database.url does not exist* | Correct `database.url`, or create that database |
| *This PostgreSQL server has no pgvector extension* | Use `docker compose`, or install pgvector (below) |
| *The model server … is not answering* | Run `ollama serve`, or check `base_url` in `config.yaml` |
| *The … model … is not installed* | Run the `ollama pull` command that the message shows |
| *This address is not allowed* | Open the library by its IP address, or add the name to [`allowed_hosts`](#share-it-with-a-classroom) |
| *address already in use* when starting | Another program has port 8000: `uv run learnlib serve --port 8010` |
| The page says the web interface has not been built | Run step 5 again |
| A file is refused or adds nothing | Scanned pages, photos and `.doc` files are not supported. Save `.doc` as `.docx` |
| Answers are very slow, or the computer freezes | Close other programs, especially the browser's extra tabs |
| *Not in your materials*, but it is there | Try other words, or name the thing you mean. This happens more often in Nepali |

### Without Docker

You can use a PostgreSQL you installed yourself, with [pgvector](https://github.com/pgvector/pgvector#installation)
0.7 or newer. These commands have not been tested as part of this guide:

```bash
sudo -u postgres psql -c "CREATE USER learnlib PASSWORD 'choose-a-password';"
sudo -u postgres createdb -O learnlib learnlib
sudo -u postgres psql -d learnlib -c "CREATE EXTENSION vector;"
```

Then set `database.url` in `config.yaml`, or the variable `LEARNLIB_DATABASE__URL`, to match.
