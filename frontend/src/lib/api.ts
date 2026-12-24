import { getPref, setPref } from "./prefs";
import { getProfileId } from "./profile";
import { createSseParser } from "./sse";
import type { AskDone, Collection, Config, Doc, DocPage, Health, Job, Message, Profile, SearchPage, Session, Source, Summary, TopicList } from "./types";

export class ApiError extends Error {
  constructor(public code: string, message: string, public status = 0) {
    super(message);
    this.name = "ApiError";
  }
}

async function send(path: string, init: RequestInit = {}, profileId = getProfileId()): Promise<Response> {
  const headers = new Headers(init.headers);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  if (profileId) headers.set("X-Profile-Id", profileId);
  const token = getPref("adminToken");
  // Header values are Latin-1 only; anything else would make fetch throw a misleading network error.
  if (token) headers.set("X-Admin-Token", token.replace(/[^\x20-\x7e]/g, "?"));

  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("offline", "The server did not answer");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const code = typeof body?.code === "string" ? body.code : response.status === 404 ? "not_found" : "internal";
    if (code === "admin_required") setPref("adminToken", null);
    throw new ApiError(code, typeof body?.detail === "string" ? body.detail : "", response.status);
  }
  return response;
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init);
  try {
    return (await response.json()) as T;
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new ApiError("internal", "", response.status);
  }
}

const post = (body: unknown, signal?: AbortSignal): RequestInit => ({ method: "POST", body: JSON.stringify(body), signal });
const seg = encodeURIComponent;

export const api = {
  health: () => json<Health>("/health"),
  config: () => json<Config>("/config"),

  profiles: () => json<{ profiles: Profile[] }>("/profiles").then((r) => r.profiles),
  createProfile: (name: string) => json<Profile>("/profiles", post({ name })),
  deleteProfile: (id: string) => send(`/profiles/${seg(id)}`, { method: "DELETE" }, id),

  collections: () => json<{ collections: Collection[] }>("/collections").then((r) => r.collections),
  createCollection: (body: { name: string; description: string; language?: string }) => json<Collection>("/collections", post(body)),
  deleteCollection: (id: string) => send(`/collections/${seg(id)}`, { method: "DELETE" }),

  documents: (collectionId: string, page: number) => json<DocPage>(`/collections/${seg(collectionId)}/documents?page=${page}&limit=20`),
  document: (id: string) => json<Doc>(`/documents/${seg(id)}`),
  deleteDocument: (id: string) => send(`/documents/${seg(id)}`, { method: "DELETE" }),
  related: (id: string) => json<{ documents: Doc[] }>(`/documents/${seg(id)}/related?limit=5`).then((r) => r.documents),
  summary: (id: string, language: string, refresh: boolean) => json<Summary>(`/documents/${seg(id)}/summary`, post({ language, refresh })),

  upload: (collectionId: string, files: File[]) => {
    const body = new FormData();
    files.forEach((file) => body.append("files", file));
    return json<{ job_id: string }>(`/collections/${seg(collectionId)}/upload`, { method: "POST", body });
  },
  importFrom: (collectionId: string, source: string, params: Record<string, unknown>) =>
    json<{ job_id: string }>(`/collections/${seg(collectionId)}/import`, post({ source, params })),
  jobs: (collectionId: string) => json<{ jobs: Job[] }>(`/jobs?collection_id=${seg(collectionId)}`).then((r) => r.jobs),

  search: (query: string, collectionId: string | null, page: number, signal?: AbortSignal) =>
    json<SearchPage>("/search", post({ query, page, limit: 10, ...(collectionId && { collection_id: collectionId }) }, signal)),

  topics: (collectionId: string) => json<TopicList>(`/collections/${seg(collectionId)}/topics`),
  refreshTopics: (collectionId: string) => json<TopicList>(`/collections/${seg(collectionId)}/topics/refresh`, { method: "POST" }),
  topicDocuments: (collectionId: string, topicId: string, page: number) =>
    json<DocPage>(`/collections/${seg(collectionId)}/topics/${seg(topicId)}/documents?page=${page}&limit=20`),

  saved: () => json<{ documents: (Doc & { saved_at: string })[] }>("/saved").then((r) => r.documents),
  save: (id: string) => send(`/saved/${seg(id)}`, { method: "PUT" }),
  unsave: (id: string) => send(`/saved/${seg(id)}`, { method: "DELETE" }),

  sessions: () => json<{ sessions: Session[] }>("/sessions").then((r) => r.sessions),
  session: (id: string) => json<Session & { messages: Message[] }>(`/sessions/${seg(id)}`),
  deleteSession: (id: string) => send(`/sessions/${seg(id)}`, { method: "DELETE" }),
};

export interface AskRequest { question: string; collection_id?: string; document_id?: string; session_id?: string; language?: string }
export interface AskHandlers { onSources: (sources: Source[]) => void; onToken: (text: string) => void }

/** Streams one answer. Resolves with the final event, rejects with ApiError (or AbortError when stopped). */
export async function ask(request: AskRequest, handlers: AskHandlers, signal: AbortSignal): Promise<AskDone> {
  const response = await send("/ask", post(request, signal));
  if (!response.body) throw new ApiError("interrupted", "");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parse = createSseParser();
  try {
    for (;;) {
      let chunk;
      try {
        chunk = await reader.read();
      } catch (error) {
        if (signal.aborted) throw error;
        throw new ApiError("interrupted", "");
      }
      if (chunk.done) throw new ApiError("interrupted", "");
      let text = "";
      for (const { event, data } of parse(decoder.decode(chunk.value, { stream: true }))) {
        let payload;
        try {
          payload = JSON.parse(data);
        } catch {
          throw new ApiError("interrupted", "");
        }
        if (event === "token") text += payload.text ?? "";
        else if (event === "sources") handlers.onSources(payload.sources ?? []);
        else if (event === "done") return payload as AskDone;
        else if (event === "error") {
          if (text) handlers.onToken(text);
          throw new ApiError(payload.code ?? "internal", payload.message ?? "");
        }
      }
      if (text) handlers.onToken(text);
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}
