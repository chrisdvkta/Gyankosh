// API client for backend communication

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Types matching backend schemas
export interface SearchRequest {
  query: string;
  top_k?: number;
}

export interface SearchResult {
  paper_id: string;
  title: string;
  abstract: string;
  score: number;
}

export interface SearchResponse {
  results: SearchResult[];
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

class APIClient {
  private baseUrl: string;

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;
    const config: RequestInit = {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    };

    const response = await fetch(url, config);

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
}

export const api = new APIClient();
export default api;
