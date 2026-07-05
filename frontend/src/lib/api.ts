// API client for backend communication

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Types matching backend schemas
export interface SearchRequest {
  query: string;
  page?: number;
  limit?: number;
}

export interface SearchResult {
  paper_id: string;
  title: string;
  abstract: string;
  score: number;
}

export interface SearchResponse {
  results: SearchResult[];
  page: number;
  limit: number;
  has_more: boolean;
}

export interface Paper {
  paper_id: string;
  title: string;
  abstract: string;
  published?: string | null;
  primary_category?: string | null;
  // Optional fields for display purposes (populated by frontend)
  score?: number;
  categories?: string[];
  authors?: string[];
}

// Helper to convert SearchResult to Paper
export function searchResultToPaper(result: SearchResult): Paper {
  return {
    paper_id: result.paper_id,
    title: result.title,
    abstract: result.abstract,
    score: result.score,
    categories: [],
    authors: [],
  };
}

// Topic type for topics page
export interface Topic {
  id: string;
  name: string;
  keywords: string[];
  paperCount: number;
  trend: "up" | "down" | "stable";
}

export interface QARequest {
  question: string;
  global_search?: boolean;
  paper_id?: string;
  history?: Array<{ role: string; content: string }>;
  top_k?: number;
}

export interface Citation {
  paper_id: string;
  title: string;
}

export interface QAResponse {
  answer: string;
  citations?: Citation[];
  sources?: Array<{
    paper_id: string;
    title: string;
    snippet: string;
  }>;
}

export interface SummarizeRequest {
  paper_id: string;
}

export interface SummarizeResponse {
  summary: string;
}

// PDF-Enhanced Q&A Types
export interface PDFQARequest {
  question: string;
  paper_id: string;
  history?: Array<{ role: string; content: string }>;
  top_k?: number;
}

export interface PDFChunkSource {
  page: string;
  preview: string;
}

export interface PDFQAResponse {
  answer: string;
  sources: PDFChunkSource[];
  paper_id: string;
  cached: boolean;
}

export interface PDFStatusResponse {
  paper_id: string;
  is_cached: boolean;
  text_length?: number;
}

export interface RelatedPaper {
  paper_id: string;
  title: string;
  abstract: string;
  published?: string | null;
  primary_category?: string | null;
  similarity_score: number;
}

export interface SavedPaper {
  id: number;
  paper_id: string;
  saved_at: string;
  title: string;
  abstract: string;
  published?: string | null;
  primary_category?: string | null;
}

export interface SavedPaperStatus {
  paper_id: string;
  is_saved: boolean;
}

// Chat types
export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  metadata?: string | null;
  created_at: string;
}

export interface ChatSession {
  id: string;
  paper_id?: string | null;
  title?: string | null;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ChatSessionWithMessages extends Omit<ChatSession, "message_count"> {
  messages: ChatMessage[];
}

export interface CreateSessionRequest {
  paper_id?: string | null;
  title?: string | null;
}

export interface AddMessageRequest {
  role: "user" | "assistant";
  content: string;
  metadata?: string | null;
}

// Topic types
export interface Topic {
  id: string;
  name: string;
  keywords: string[];
  paperCount: number;
  trend: "up" | "down" | "stable";
}

export interface TopicsListResponse {
  topics: Topic[];
  total: number;
}

export interface TopicPapersResponse {
  topic_id: string;
  paper_ids: string[];
  total: number;
  page: number;
  limit: number;
  has_more: boolean;
}

class APIClient {
  private baseUrl: string;

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = baseUrl;
  }

  private getAuthToken(): string | null {
    if (typeof window === "undefined") return null;
    return localStorage.getItem("auth_token");
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {},
    requiresAuth: boolean = false
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;
    const token = this.getAuthToken();

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string>),
    };

    // Add auth header if token exists
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    } else if (requiresAuth) {
      throw new Error("Authentication required");
    }

    const config: RequestInit = {
      ...options,
      headers,
    };

    const response = await fetch(url, config);

    // Handle 401 Unauthorized
    if (response.status === 401) {
      // Clear invalid token
      if (typeof window !== "undefined") {
        localStorage.removeItem("auth_token");
        localStorage.removeItem("auth_user");
        window.dispatchEvent(new Event("auth-logout"));
      }
      throw new Error("Session expired. Please log in again.");
    }

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.detail || `HTTP error! status: ${response.status}`
      );
    }

    return response.json();
  }

  // Search papers
  async search(params: SearchRequest): Promise<SearchResponse> {
    return this.request<SearchResponse>("/search", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  // Get paper by ID
  async getPaper(paperId: string): Promise<Paper> {
    return this.request<Paper>(`/papers/${paperId}`);
  }

  // Ask a question
  async askQuestion(params: QARequest): Promise<QAResponse> {
    return this.request<QAResponse>("/qa", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  // Get paper summary
  async summarize(params: SummarizeRequest): Promise<SummarizeResponse> {
    return this.request<SummarizeResponse>("/qa/summarize", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  // Health check
  async healthCheck(): Promise<{ status: string }> {
    return this.request<{ status: string }>("/health");
  }

  // Ask a question using full PDF content
  async askQuestionWithPDF(params: PDFQARequest): Promise<PDFQAResponse> {
    return this.request<PDFQAResponse>("/qa/pdf", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  // Check PDF processing status
  async getPDFStatus(paperId: string): Promise<PDFStatusResponse> {
    return this.request<PDFStatusResponse>("/qa/pdf/status", {
      method: "POST",
      body: JSON.stringify({ paper_id: paperId }),
    });
  }

  // Get related papers
  async getRelatedPapers(paperId: string, topK: number = 5): Promise<RelatedPaper[]> {
    return this.request<RelatedPaper[]>(`/papers/${paperId}/related?top_k=${topK}`);
  }

  // Saved papers (requires auth)
  async getSavedPapers(): Promise<SavedPaper[]> {
    return this.request<SavedPaper[]>("/user/papers", {}, true);
  }

  async savePaper(paperId: string): Promise<SavedPaperStatus> {
    return this.request<SavedPaperStatus>(
      "/user/papers",
      {
        method: "POST",
        body: JSON.stringify({ paper_id: paperId }),
      },
      true
    );
  }

  async unsavePaper(paperId: string): Promise<SavedPaperStatus> {
    return this.request<SavedPaperStatus>(
      `/user/papers/${paperId}`,
      { method: "DELETE" },
      true
    );
  }

  async getPaperSavedStatus(paperId: string): Promise<SavedPaperStatus> {
    return this.request<SavedPaperStatus>(
      `/user/papers/${paperId}/status`,
      {},
      true
    );
  }

  // Chat sessions (requires auth)
  async getChatSessions(): Promise<ChatSession[]> {
    return this.request<ChatSession[]>("/chat/sessions", {}, true);
  }

  async createChatSession(params: CreateSessionRequest): Promise<ChatSession> {
    return this.request<ChatSession>(
      "/chat/sessions",
      {
        method: "POST",
        body: JSON.stringify(params),
      },
      true
    );
  }

  async getChatSession(sessionId: string): Promise<ChatSessionWithMessages> {
    return this.request<ChatSessionWithMessages>(
      `/chat/sessions/${sessionId}`,
      {},
      true
    );
  }

  async deleteChatSession(sessionId: string): Promise<{ status: string }> {
    return this.request<{ status: string }>(
      `/chat/sessions/${sessionId}`,
      { method: "DELETE" },
      true
    );
  }

  async addChatMessage(
    sessionId: string,
    params: AddMessageRequest
  ): Promise<ChatMessage> {
    return this.request<ChatMessage>(
      `/chat/sessions/${sessionId}/messages`,
      {
        method: "POST",
        body: JSON.stringify(params),
      },
      true
    );
  }

  // Topics
  async getTopics(refresh: boolean = false): Promise<TopicsListResponse> {
    const query = refresh ? "?refresh=true" : "";
    return this.request<TopicsListResponse>(`/topics${query}`);
  }

  async getTopic(topicId: string): Promise<Topic> {
    return this.request<Topic>(`/topics/${topicId}`);
  }

  async getTopicPapers(
    topicId: string,
    page: number = 1,
    limit: number = 20
  ): Promise<TopicPapersResponse> {
    return this.request<TopicPapersResponse>(
      `/topics/${topicId}/papers?page=${page}&limit=${limit}`
    );
  }
}

export const api = new APIClient();
export default api;
