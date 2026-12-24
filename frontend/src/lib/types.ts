// Shapes from docs/API.md.
export interface Health { status: string; db: boolean; ollama_ok: boolean; chat_model: string; embed_model: string; problems: string[] }
export interface Language { code: string; name: string }
export interface SourceParam { name: string; label: string; type: "string" | "integer" | "string_list"; required: boolean; default?: unknown; help?: string }
export interface SourcePlugin { id: string; name: string; description: string; needs_network: boolean; importable: boolean; params: SourceParam[] }
export interface Config {
  app_name: string;
  version: string;
  admin_required: boolean;
  languages: Language[];
  upload: { extensions: string[]; max_file_mb: number; max_files: number };
  sources: SourcePlugin[];
}
export interface Profile { id: string; name: string; created_at: string }
export interface Collection { id: string; name: string; description: string | null; language: string | null; document_count: number; created_at: string }
export interface Doc {
  id: string;
  collection_id: string;
  title: string;
  source: string;
  filename: string | null;
  language: string | null;
  page_count: number | null;
  chunk_count: number;
  excerpt: string;
  metadata: { authors?: string[]; published?: string; url?: string; categories?: string[] } | null;
  warnings: string[];
  created_at: string;
}
export interface DocPage { documents: Doc[]; total: number; page: number; limit: number; has_more: boolean }
export interface JobIssue { item: string | null; message: string }
export interface Job {
  id: string;
  kind: string;
  collection_id: string;
  status: "queued" | "running" | "done" | "failed";
  total: number;
  done: number;
  current: string | null;
  added: number;
  updated: number;
  unchanged: number;
  removed: number;
  errors: JobIssue[];
  warnings: JobIssue[];
  created_at: string;
}
export interface SearchHit { document_id: string; collection_id: string; title: string; snippet: string; page: number | null; score: number }
export interface SearchPage { results: SearchHit[]; page: number; limit: number; has_more: boolean }
export interface Source { n: number; document_id: string; title: string; page: number | null; excerpt: string }
export interface AskDone { answer: string; abstained: boolean; reason: string | null; citations: number[]; language: string | null; session_id: string | null }
export interface Topic { id: string; name: string; keywords: string[]; document_count: number }
export interface TopicList { topics: Topic[]; stale: boolean; generated_at: string | null }
export interface Session { id: string; title: string | null; collection_id: string | null; document_id: string | null; message_count: number; updated_at: string }
export interface Message { id: number; role: "user" | "assistant"; content: string; sources: Source[] | null; citations: number[] | null; abstained: boolean | null }
export interface Summary { summary: string; language: string; cached: boolean; partial: boolean }
