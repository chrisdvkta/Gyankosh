# HTTP API (v1)

All routes are under `/api`. Bodies are JSON (UTF-8) unless stated otherwise. IDs are UUID strings, except
where noted. Times are ISO 8601 in UTC. An interactive reference is served at `/api/docs`.

## Conventions

**Headers**

| Header | When |
| --- | --- |
| `X-Profile-Id` | Identifies the local profile. Required for `/api/saved*` and `/api/sessions*` (400 without it, 404 if the profile no longer exists). Optional on `/api/ask`: without it nothing is stored. It is a convenience, not a login: there is no password. |
| `X-Admin-Token` | Needed on routes marked **admin** when `GET /api/config` says `admin_required: true`. |

**Errors** are always `{"detail": "<text safe to show>", "code": "<stable_code>"}` with a 4xx/5xx status.
Codes: `bad_request`, `invalid_input` (422), `not_found`, `conflict` (409), `admin_required` (401),
`admin_disabled` (403), `forbidden_origin` (403), `too_large` (413), `busy` (429), `model_unavailable` (503),
`db_unavailable` (503), `internal` (500).

`forbidden_origin` means the server was called under a name it does not know (`Host`), or by another web site
(`Origin`). See `server.allowed_hosts` and `server.cors_origins`.

Unknown fields in a JSON body are refused with `invalid_input`, so typing mistakes do not pass unnoticed. When the
embedding model was changed without `learnlib reindex`, search, ask, upload and import answer 409 `conflict`.

**Paging**: `page` starts at 1, `limit` is 1 to 100 (default 20).

`language` is a two-letter code from `GET /api/config` (`en`, `ne` by default).

## Status and configuration

### `GET /api/health`
Always 200. `status` is `ok` or `degraded`.
```json
{"status":"ok","db":true,"ollama_ok":true,"chat_model":"…","embed_model":"…","problems":[]}
```
`problems` are short sentences saying what to fix. `ollama_ok` means "the model server answers", whichever
provider is configured.

### `GET /api/config`
```json
{
  "app_name":"…", "version":"1.0.0", "admin_required":false,
  "languages":[{"code":"en","name":"English"},{"code":"ne","name":"नेपाली"}],
  "upload":{"extensions":[".pdf",".docx"],"max_file_mb":50,"max_files":20},
  "sources":[{"id":"arxiv","name":"arXiv","description":"…","needs_network":true,"importable":true,
    "params":[{"name":"query","label":"Search words","type":"string","required":false,"default":"","help":"…"}]}]
}
```
Build the import form from `sources[].params`; `type` is `string`, `integer` or `string_list`. Do not hardcode
sources: new ones appear here by themselves. Show only those with `importable: true`.

## Profiles

- `GET /api/profiles` → `{"profiles":[{"id","name","created_at"}]}`
- `POST /api/profiles` `{"name"}` (1 to 60 characters) → 201 profile; 409 if the name is taken
- `DELETE /api/profiles/{id}` → 204. Send the same id in `X-Profile-Id`, or an admin token. Deletes its saved
  documents and sessions.

## Collections

A collection is one body of study material.

- `GET /api/collections` → `{"collections":[Collection]}`
- `POST /api/collections` **admin** `{"name","description"?,"language"?}` → 201 `Collection`; 409 if the name is taken
- `DELETE /api/collections/{id}` **admin** → 204, deletes its documents too; 409 `busy` while
  material is being added to it

`Collection`: `{"id","name","description","language":string|null,"document_count","created_at"}`

## Documents

- `GET /api/collections/{id}/documents?page&limit` → `{"documents":[Document],"total","page","limit","has_more"}`
- `GET /api/documents/{id}` → `Document`
- `DELETE /api/documents/{id}` **admin** → 204
- `GET /api/documents/{id}/related?limit=5` → `{"documents":[Document & {"score"}]}` (same collection; may be empty)

`Document`:
```json
{"id":"…","collection_id":"…","title":"…","source":"folder","filename":"book.pdf","language":"ne",
 "page_count":12,"chunk_count":40,"excerpt":"first ~300 characters",
 "metadata":{"authors":["…"],"published":"2024-01-31","url":"https://…","categories":["…"]},
 "warnings":["…"],"created_at":"…","updated_at":"…"}
```
`source` is `upload` for files added in the browser, otherwise the id of a source from `GET /api/config`.
`filename`, `language` and `page_count` can be null (DOCX has no fixed pages). Every `metadata` key is optional.

## Ingestion

- `POST /api/collections/{id}/upload` **admin**, `multipart/form-data`, field `files` (repeatable) → 202 `{"job_id"}`.
  Unsupported type → 422 for the whole request, too big → 413. A file whose name was
  used before but whose content differs is added next to the earlier document, which stays; delete that one if it is no
  longer wanted. The same content is not stored twice, whatever its name.
- `POST /api/collections/{id}/import` **admin** `{"source":"arxiv","params":{…}}` → 202 `{"job_id"}`
  Wrong or missing parameters → 422, before a job is made.
- `GET /api/jobs/{id}` → `Job`. Poll about once a second.
- `GET /api/jobs?collection_id=` → `{"jobs":[Job]}`, newest first, at most 20

`Job`: `{"id","kind":"upload|import|reindex","collection_id","status":"queued|running|done|failed","total",
"done","current":string|null,"added","updated","unchanged","removed","errors":[{"item","message"}],
"warnings":[{"item","message"}],"created_at","finished_at"}`

`done` jobs can still have `errors`: one bad file never stops the others. `failed` means nothing could be
processed. A job cut short by a restart becomes `failed`; starting it again continues it. `total` can be 0 until the source has been listed. Jobs run one at a time.

## Search

`POST /api/search` `{"query","collection_id"?,"page"?,"limit"?}` →
```json
{"results":[{"document_id","collection_id","title","snippet","page":3,"score":0.71}],"page":1,"limit":20,"has_more":false}
```
`score` is 0 to 1, cosine similarity; results are ordered by fused rank, so scores need not be descending.
`page` in a result is the page of the document, or null. Paging covers the best `retrieval.max_search_results`
hits. Query: 1 to 500 characters.

## Ask

`POST /api/ask` `{"question","collection_id"?,"document_id"?,"session_id"?,"language"?}` → `text/event-stream`.
Question: 1 to 2000 characters. Without `language` the answer uses the language of the question.
Validation and "not found" errors come back as ordinary JSON errors before the stream starts.
Because this is a POST, read it with `fetch` and a stream reader, not `EventSource`.

Each event is `event: <name>`, one `data: <json>` line, and a blank line. Lines starting with `:` are
keep-alive comments and must be ignored. Order:

1. `sources` `{"sources":[{"n":1,"document_id","title","page":3,"excerpt","score"}],"distinct_documents":2}`
2. `token` `{"text"}`, zero or more
3. exactly one of
   - `done` `{"answer","abstained":false,"reason":null,"citations":[1,3],"language":"ne","session_id":string|null}`
   - `error` `{"message","code"}`

Replace the streamed text with `done.answer`: citation numbers that match no source have been removed from it.
Citations look like `[1]` in the text. `citations` lists the sources really cited; if it is empty and
`abstained` is false, tell the reader the answer is not tied to a source.

`abstained: true` means the material does not support an answer. `reason` is `no_match` (nothing relevant was
found, the model was not called, `sources` is empty) or `model` (the model said the excerpts do not contain it).
`answer` then holds a ready-made sentence in the right language. `reason` is `empty_library` if there are no
documents in scope.

Closing the connection stops generation. One answer is generated at a time by default; others wait, with
keep-alive comments. Too many waiting → 429 `busy`.

## Summary

`POST /api/documents/{id}/summary` `{"language"?,"refresh"?}` → `{"summary","language","cached":bool,"partial":bool}`.
The first call can take minutes on a small CPU; the result is stored. `partial` is true when the document was
too long to read in full and sections spread evenly through it were used.

## Topics

- `GET /api/collections/{id}/topics` → `{"topics":[{"id","name","keywords":["…"],"document_count"}],"stale":bool,"generated_at":string|null}`.
  Empty until the first refresh; ingestion refreshes them automatically. `stale` means documents changed since.
- `POST /api/collections/{id}/topics/refresh` **admin** → same body as the GET
- `GET /api/collections/{id}/topics/{topic_id}/documents?page&limit` → same body as a document list.
  Topic ids change on refresh.

## Saved documents (need `X-Profile-Id`)

- `GET /api/saved` → `{"documents":[Document & {"saved_at"}]}`
- `PUT /api/saved/{document_id}` → 204, may be repeated
- `DELETE /api/saved/{document_id}` → 204, may be repeated

## Sessions (need `X-Profile-Id`)

`/api/ask` creates a session when `X-Profile-Id` is sent without `session_id`, and appends when both are sent.

- `GET /api/sessions` → `{"sessions":[{"id","title","collection_id","document_id","message_count","created_at","updated_at"}]}`
- `GET /api/sessions/{id}` → the same plus `"messages":[{"id":int,"role":"user|assistant","content","sources":[…],"citations":[…],"abstained":bool,"created_at"}]`
- `DELETE /api/sessions/{id}` → 204
