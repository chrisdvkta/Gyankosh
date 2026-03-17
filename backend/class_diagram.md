```mermaid
classDiagram
    direction LR

    package "Database Models" {
        class Paper {
            +String paper_id
            +String title
            +String abstract
            +Date published
            +String primary_category
            +List~PaperChunk~ chunks
        }

        class PaperChunk {
            +Integer id
            +String paper_id
            +String section
            +String content
        }

        class User {
            +String id
            +String email
            +String hashed_password
            +String name
            +Boolean is_active
        }

        class SavedPaper {
            +Integer id
            +String user_id
            +String paper_id
            +DateTime saved_at
        }

        class ChatSession {
            +String id
            +String user_id
            +String? paper_id
            +String title
            +DateTime created_at
            +DateTime updated_at
        }

        class ChatMessage {
            +Integer id
            +String session_id
            +String role
            +String content
            +DateTime created_at
        }
    }

    package "API Schemas" {
        class QARequest {
            +String question
            +String paper_id
        }
        class SearchRequest {
            +String query
        }
        class QAResponse {
            +String answer
            +List~Citation~ citations
        }
        class SearchResponse {
            +List~SearchResult~ results
        }
    }

    package "API Endpoints" {
        class auth_api {
            +register(UserCreate)
            +login(UserLogin)
            +get_me()
        }
        class papers_api {
            +get_paper(paper_id)
            +get_related(paper_id)
        }
        class search_api {
            +semantic_search(SearchRequest) SearchResponse
        }
        class qa_api {
            +answer_question(QARequest) QAResponse
            +summarize_paper(paper_id)
            +answer_with_pdf(PDFQARequest)
            +pdf_status(PDFStatusRequest)
        }
        class topics_api {
            +get_topics()
            +get_topic(topic_id)
            +get_topic_papers(topic_id)
        }
        class user_api {
            +get_saved_papers()
            +save_paper(SavePaperRequest)
            +unsave_paper(paper_id)
        }
        class chat_api {
            +get_sessions()
            +create_session(ChatSessionCreate)
            +add_message(session_id, AddMessageRequest)
        }
    }

    package "Services" {
        class QAService {
            -RerankerService reranker
            -LocalQAModel model
            +answer(question, db, paper_id)
            +summarize(paper_id, db)
            +answer_with_pdf(question, paper_id)
            +get_pdf_status(paper_id)
        }

        class SemanticSearchService {
            -faiss.Index index
            +search(query, top_k) List~Hit~
        }

        class PDFService {
            +get_paper_text(paper_id) String
            +chunk_text(text) List~Chunk~
            +get_relevant_chunks(chunks, query) List~Chunk~
        }

        class RerankerService {
            -CrossEncoder model
            +rerank(query, documents) List~Document~
        }

        class EmbeddingService {
            -SentenceTransformer model
            +encode(text) Vector
            +encode_batch(texts) List~Vector~
        }

        class RelatedPapersService {
            -faiss.Index index
            +get_related(paper_id, top_k)
        }

        class TopicService {
            +get_topics()
            +refresh_topics()
            +get_papers_for_topic(topic_id)
        }
    }

    package "Machine Learning Models" {
        class LocalQAModel {
            <<Singleton>>
            +AutoModelForCausalLM model
            +AutoTokenizer tokenizer
        }
        class CrossEncoder {
            <<Model>>
        }
        class SentenceTransformer {
            <<Model>>
        }
    }


    package "Infrastructure / Resources" {
        class FAISSChunkIndex {
            +Index chunk embeddings
        }
        class FAISSPaperIndex {
            +Index paper embeddings
        }
        class PDFCache {
            +Cached PDF text
        }
        class TopicsCache {
            +Cached topic metadata
        }
    }


    ' --- Relationships ---

    ' API to Services
    auth_api --> QAService : uses
    papers_api --> RelatedPapersService : uses
    papers_api --> QAService : uses
    search_api --> SemanticSearchService : uses
    qa_api --> QAService : uses
    topics_api --> TopicService : uses
    user_api --> SavedPaper : uses
    chat_api --> ChatSession : uses

    ' Service to Service
    QAService --> RerankerService : uses
    QAService --> EmbeddingService : uses
    QAService --> PDFService : uses
    SemanticSearchService --> EmbeddingService : uses
    PDFService --> EmbeddingService : uses

    RelatedPapersService --> EmbeddingService : uses
    TopicService --> EmbeddingService : uses

    ' Service to DB Models
    QAService ..> Paper : uses
    QAService ..> PaperChunk : uses
    SemanticSearchService ..> PaperChunk : uses
    QAService ..> SavedPaper : uses
    RelatedPapersService ..> Paper : uses
    RelatedPapersService ..> PaperChunk : uses
    TopicService ..> Paper : uses
    chat_api ..> ChatMessage : uses

    ' Service to ML Models
    QAService ..> LocalQAModel : uses
    RerankerService ..> CrossEncoder : uses
    EmbeddingService ..> SentenceTransformer : uses

    ' DB Model Relationships
    Paper "1" -- "many" PaperChunk : contains
```

---

## 2. Object Diagrams

### 2.1 QA Service Instance at Runtime

```mermaid
objectDiagram
    qaService : QAService {
        index = FAISS_Index
        chunk_ids = numpy_array[15234]
    }

    rerankerService : RerankerService {
        model = CrossEncoder("ms-marco-MiniLM-L-6-v2")
    }

    localQAModel : LocalQAModel {
        model = Qwen2-0.5B-Instruct
        tokenizer = AutoTokenizer
        device = "cuda"
    }

    embeddingService : EmbeddingService {
        model = all-MiniLM-L6-v2
    }

    pdfService : PDFService {
        cache_dir = "/data/pdf_cache"
        _text_cache = {"2401.12345": "full_text..."}
    }

    qaService --> rerankerService : uses
    qaService --> localQAModel : uses
    qaService --> embeddingService : uses
    qaService --> pdfService : uses
```

### 2.2 Search Service Instance at Runtime

```mermaid
objectDiagram
    searchService : SemanticSearchService {
        index = FAISS_Index
        chunk_ids = numpy_array[15234]
    }

    embeddingService : EmbeddingService {
        model = all-MiniLM-L6-v2
    }

    searchService --> embeddingService : uses
```

### 2.3 Active QA Request Processing

```mermaid
objectDiagram
    request : QARequest {
        question = "What is attention mechanism?"
        paper_id = "1706.03762"
        history = [...]
        top_k = 5
    }

    paper1 : Paper {
        paper_id = "1706.03762"
        title = "Attention is All You Need"
        published = "2017-06-12"
    }

    chunk1 : PaperChunk {
        id = 1523
        paper_id = "1706.03762"
        content = "The dominant sequence..."
    }

    chunk2 : PaperChunk {
        id = 1524
        paper_id = "1706.03762"
        content = "We propose a new..."
    }

    response : QAResponse {
        answer = "The attention mechanism..."
        citations = [{"paper_id": "1706.03762", "title": "Attention is All You Need"}]
    }

    request --> paper1 : targets
    paper1 --> chunk1 : contains
    paper1 --> chunk2 : contains
    chunk1 --> response : used in
    chunk2 --> response : used in
```

---

## 3. Sequence Diagrams

### 3.1 Semantic Search Flow

```mermaid
sequenceDiagram
    actor User
    participant API as search_api
    participant SearchService
    participant EmbeddingService
    participant FAISS as FAISS Index
    participant DB as Database

    User->>API: POST /search {query, top_k}
    activate API

    API->>SearchService: search(query, top_k)
    activate SearchService

    SearchService->>EmbeddingService: encode(query)
    activate EmbeddingService
    EmbeddingService-->>SearchService: query_vector
    deactivate EmbeddingService

    SearchService->>FAISS: search(query_vector, top_k)
    activate FAISS
    FAISS-->>SearchService: [chunk_indices, scores]
    deactivate FAISS

    SearchService-->>API: hits[{chunk_id, score}]
    deactivate SearchService

    API->>DB: SELECT chunks WHERE id IN (...)
    activate DB
    DB-->>API: [chunks + papers]
    deactivate DB

    API-->>User: SearchResponse {results}
    deactivate API
```

### 3.2 Question Answering Flow (Paper-Specific)

```mermaid
sequenceDiagram
    actor User
    participant API as qa_api
    participant QAService
    participant DB as Database
    participant RerankerService
    participant LocalQAModel

    User->>API: POST /qa {question, paper_id}
    activate API

    API->>QAService: answer(question, paper_id, db)
    activate QAService

    QAService->>DB: SELECT chunks WHERE paper_id = ?
    activate DB
    DB-->>QAService: [chunks + paper]
    deactivate DB

    QAService->>RerankerService: rerank(question, documents, top_k=5)
    activate RerankerService
    RerankerService-->>QAService: reranked_documents
    deactivate RerankerService

    Note over QAService: Build context from<br/>reranked documents

    QAService->>LocalQAModel: generate(prompt, context)
    activate LocalQAModel
    LocalQAModel-->>QAService: answer_text
    deactivate LocalQAModel

    QAService-->>API: {answer, citations}
    deactivate QAService

    API-->>User: QAResponse
    deactivate API
```

### 3.3 PDF-based QA Flow

```mermaid
sequenceDiagram
    actor User
    participant API as qa_api
    participant QAService
    participant PDFService
    participant EmbeddingService
    participant LocalQAModel

    User->>API: POST /qa/pdf {question, paper_id}
    activate API

    API->>QAService: answer_with_pdf(question, paper_id)
    activate QAService

    QAService->>PDFService: get_paper_text(paper_id)
    activate PDFService

    alt Paper cached
        PDFService-->>QAService: cached_text
    else Not cached
        PDFService->>PDFService: download_pdf(paper_id)
        PDFService->>PDFService: extract_text_from_bytes()
        PDFService->>PDFService: save_to_cache()
        PDFService-->>QAService: extracted_text
    end
    deactivate PDFService

    QAService->>PDFService: chunk_text(text, chunk_size=1500)
    activate PDFService
    PDFService-->>QAService: chunks[]
    deactivate PDFService

    QAService->>PDFService: get_relevant_chunks(chunks, question, top_k=5)
    activate PDFService
    PDFService->>EmbeddingService: encode(question)
    activate EmbeddingService
    EmbeddingService-->>PDFService: query_embedding
    deactivate EmbeddingService

    PDFService->>EmbeddingService: encode_batch(chunk_texts)
    activate EmbeddingService
    EmbeddingService-->>PDFService: chunk_embeddings
    deactivate EmbeddingService

    PDFService->>PDFService: calculate cosine similarity
    PDFService-->>QAService: relevant_chunks[]
    deactivate PDFService

    Note over QAService: Build context from<br/>relevant chunks

    QAService->>LocalQAModel: generate(prompt, context)
    activate LocalQAModel
    LocalQAModel-->>QAService: answer_text
    deactivate LocalQAModel

    QAService-->>API: {answer, sources, cached}
    deactivate QAService

    API-->>User: PDFQAResponse
    deactivate API
```

### 3.4 Paper Summarization Flow

```mermaid
sequenceDiagram
    actor User
    participant API as qa_api
    participant QAService
    participant PDFService
    participant DB as Database
    participant LocalQAModel

    User->>API: POST /qa/summarize {paper_id}
    activate API

    API->>QAService: summarize(paper_id, db)
    activate QAService

    QAService->>PDFService: get_paper_text(paper_id)
    activate PDFService

    alt PDF available
        PDFService-->>QAService: full_text
    else PDF failed
        deactivate PDFService
        QAService->>DB: SELECT chunks WHERE paper_id = ?
        activate DB
        DB-->>QAService: chunks[]
        deactivate DB
        Note over QAService: Fallback: concatenate chunks
    end

    Note over QAService: Take first 8000 chars<br/>for summary context

    QAService->>LocalQAModel: generate(summarization_prompt, text)
    activate LocalQAModel
    LocalQAModel-->>QAService: summary_text
    deactivate LocalQAModel

    QAService-->>API: summary
    deactivate QAService

    API-->>User: SummaryResponse {summary}
    deactivate API
```

---

## 4. State Diagrams

### 4.1 LocalQAModel Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Uninitialized

    Uninitialized --> Loading: load() called

    Loading --> CheckingDevice: Check CUDA availability

    CheckingDevice --> LoadingCUDA: CUDA available
    CheckingDevice --> LoadingCPU: CUDA not available

    LoadingCUDA --> LoadingTokenizer: Set device="cuda"
    LoadingCPU --> LoadingTokenizer: Set device="cpu"

    LoadingTokenizer --> LoadingModel: Tokenizer loaded

    LoadingModel --> ConfiguringModel: Model loaded (float16/float32)

    ConfiguringModel --> Ready: Set eval mode + cache config

    Ready --> Generating: generate() called
    Generating --> Ready: Generation complete

    Ready --> [*]: Application shutdown
```

### 4.2 PDF Cache State

```mermaid
stateDiagram-v2
    [*] --> Uncached

    Uncached --> Downloading: get_paper_text() called

    Downloading --> Extracting: PDF downloaded
    Downloading --> Failed: Download error

    Extracting --> Cleaning: Text extracted via PyMuPDF

    Cleaning --> Saving: Text cleaned

    Saving --> Cached: Saved to file + memory cache

    Cached --> InMemory: Accessed from memory
    Cached --> OnDisk: Accessed from disk

    InMemory --> Cached: Return cached text
    OnDisk --> InMemory: Load into memory

    Cached --> Invalidated: clear_cache() called
    Invalidated --> Uncached: Cache cleared

    Failed --> [*]: Error returned
    Cached --> [*]: Application shutdown
```

### 4.3 QA Request Processing State

```mermaid
stateDiagram-v2
    [*] --> Received

    Received --> ValidatingRequest: Parse QARequest

    ValidatingRequest --> DeterminingMode: Validation successful
    ValidatingRequest --> Error: Invalid request

    DeterminingMode --> PaperSpecificMode: paper_id provided
    DeterminingMode --> GlobalMode: no paper_id

    PaperSpecificMode --> FetchingChunks: Query DB for paper chunks
    GlobalMode --> VectorSearch: Query FAISS index

    FetchingChunks --> Reranking: Chunks retrieved
    VectorSearch --> FetchingChunks: Get chunks by IDs

    Reranking --> BuildingContext: Top-k documents selected

    BuildingContext --> GeneratingAnswer: Context + history prepared

    GeneratingAnswer --> FormattingResponse: LLM generation complete

    FormattingResponse --> Success: Create QAResponse

    Success --> [*]
    Error --> [*]
```

---

## 5. Activity Diagrams

### 5.1 Semantic Search Process

```mermaid
flowchart TD
    Start([User submits search query]) --> ValidateInput{Valid query?}

    ValidateInput -->|No| ReturnError[Return 400 Error]
    ValidateInput -->|Yes| EncodeQuery[Encode query using<br/>SentenceTransformer]

    EncodeQuery --> FAISSSearch[Search FAISS index<br/>with query vector]

    FAISSSearch --> CheckResults{Results found?}

    CheckResults -->|No| ReturnEmpty[Return empty results]
    CheckResults -->|Yes| ExtractIDs[Extract chunk IDs<br/>from search results]

    ExtractIDs --> QueryDB[Query database for<br/>chunks and papers]

    QueryDB --> MapResults[Map DB results<br/>back to hit order]

    MapResults --> BuildResponse[Build SearchResponse<br/>with results + scores]

    BuildResponse --> ReturnResults[Return SearchResponse]

    ReturnError --> End([End])
    ReturnEmpty --> End
    ReturnResults --> End
```

### 5.2 Question Answering Process (Global Mode)

```mermaid
flowchart TD
    Start([User asks question]) --> CheckPaperID{paper_id<br/>provided?}

    CheckPaperID -->|Yes| PaperMode[Go to Paper-Specific Mode]
    CheckPaperID -->|No| CheckIndex{FAISS index<br/>loaded?}

    CheckIndex -->|No| ReturnError[Return initialization error]
    CheckIndex -->|Yes| EncodeQuery[Encode question<br/>using embeddings]

    EncodeQuery --> VectorSearch[Search FAISS for<br/>top_k × 3 candidates]

    VectorSearch --> GetChunkIDs[Get chunk IDs<br/>from indices]

    GetChunkIDs --> QueryDB[Query DB for chunks<br/>and papers]

    QueryDB --> BuildDocs[Build document list<br/>with metadata]

    BuildDocs --> Rerank[Rerank documents<br/>using CrossEncoder]

    Rerank --> SelectTopK[Select top-k<br/>reranked documents]

    SelectTopK --> BuildContext[Build context string<br/>from documents]

    BuildContext --> CheckHistory{Conversation<br/>history exists?}

    CheckHistory -->|Yes| AddHistory[Add last 3 exchanges<br/>to prompt]
    CheckHistory -->|No| BuildPrompt[Build prompt with<br/>context only]

    AddHistory --> BuildPrompt

    BuildPrompt --> TokenizePrompt[Tokenize prompt<br/>max_length=1536]

    TokenizePrompt --> GenerateAnswer[Generate answer using<br/>LocalQAModel]

    GenerateAnswer --> DecodeOutput[Decode generated tokens<br/>skip prompt]

    DecodeOutput --> ExtractCitations[Extract unique paper citations]

    ExtractCitations --> FormatResponse[Format QAResponse with<br/>answer + citations]

    FormatResponse --> ReturnResponse[Return QAResponse]

    PaperMode --> End([End])
    ReturnError --> End
    ReturnResponse --> End
```

### 5.3 PDF Processing Activity

```mermaid
flowchart TD
    Start([Request PDF text]) --> CheckCache{Text in<br/>memory cache?}

    CheckCache -->|Yes| ReturnCached[Return cached text]
    CheckCache -->|No| CheckFileCache{Text in<br/>file cache?}

    CheckFileCache -->|Yes| LoadFromFile[Load from file cache]
    CheckFileCache -->|No| ConstructURL[Construct arXiv PDF URL]

    LoadFromFile --> StoreInMemory[Store in memory cache]
    StoreInMemory --> ReturnCached

    ConstructURL --> DownloadPDF[Download PDF via HTTPX<br/>with 60s timeout]

    DownloadPDF --> CheckDownload{Download<br/>successful?}

    CheckDownload -->|No| RaiseError[Raise download error]
    CheckDownload -->|Yes| OpenPDF[Open PDF with PyMuPDF]

    OpenPDF --> IteratePages[Iterate through pages]

    IteratePages --> ExtractText[Extract text from each page]

    ExtractText --> AddPageMarker[Add page number marker]

    AddPageMarker --> CombinePages[Combine all pages]

    CombinePages --> CleanText[Clean text:<br/>- Remove excess whitespace<br/>- Fix OCR issues<br/>- Normalize characters]

    CleanText --> SaveToFileCache[Save to file cache]

    SaveToFileCache --> StoreInMemory

    RaiseError --> End([End])
    ReturnCached --> End
```

### 5.4 PDF-based QA with Chunking

```mermaid
flowchart TD
    Start([User asks question<br/>about specific paper]) --> GetPDFText[Get full PDF text<br/>via PDFService]

    GetPDFText --> CheckText{Text extracted<br/>successfully?}

    CheckText -->|No| ReturnError[Return error response]
    CheckText -->|Yes| ChunkText[Chunk text:<br/>- 1500 char chunks<br/>- 200 char overlap<br/>- Break at paragraphs]

    ChunkText --> CheckChunks{Chunks<br/>created?}

    CheckChunks -->|No| ReturnError
    CheckChunks -->|Yes| EncodeQuery[Encode question<br/>using embeddings]

    EncodeQuery --> EncodeChunks[Encode all chunks<br/>using batch encoding]

    EncodeChunks --> NormalizeVectors[Normalize query and<br/>chunk vectors]

    NormalizeVectors --> ComputeSimilarity[Compute cosine similarity<br/>scores]

    ComputeSimilarity --> SortByScore[Sort chunks by<br/>similarity score]

    SortByScore --> SelectTopK[Select top-k chunks]

    SelectTopK --> TruncateChunks[Truncate each chunk<br/>to 800 chars]

    TruncateChunks --> BuildSources[Build source references<br/>with page numbers]

    BuildSources --> BuildContext[Combine chunks<br/>into context]

    BuildContext --> CheckHistory{Conversation<br/>history?}

    CheckHistory -->|Yes| AddHistory[Add last 3 exchanges]
    CheckHistory -->|No| BuildPrompt[Build prompt with context]

    AddHistory --> BuildPrompt

    BuildPrompt --> TokenizePrompt[Tokenize prompt<br/>max_length=1536]

    TokenizePrompt --> GenerateAnswer[Generate answer<br/>max_new_tokens=256]

    GenerateAnswer --> DecodeAnswer[Decode generated tokens]

    DecodeAnswer --> FormatResponse[Format PDFQAResponse:<br/>- answer<br/>- sources with pages<br/>- cached status]

    FormatResponse --> ReturnResponse[Return PDFQAResponse]

    ReturnError --> End([End])
    ReturnResponse --> End
```

### 5.5 Reranking Process

```mermaid
flowchart TD
    Start([Receive documents<br/>and query]) --> CheckDocCount{Documents<br/>available?}

    CheckDocCount -->|No| ReturnEmpty[Return empty list]
    CheckDocCount -->|Yes| PrepareTexts[Prepare document texts<br/>for reranking]

    PrepareTexts --> CreatePairs[Create query-document pairs]

    CreatePairs --> ApplyCrossEncoder[Apply CrossEncoder model<br/>to score each pair]

    ApplyCrossEncoder --> GetScores[Get relevance scores]

    GetScores --> SortByRelevance[Sort documents by<br/>relevance score DESC]

    SortByRelevance --> SelectTopK[Select top-k documents]

    SelectTopK --> ReturnReranked[Return reranked documents]

    ReturnEmpty --> End([End])
    ReturnReranked --> End
```
