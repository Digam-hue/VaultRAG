# VaultRAG Architecture

## Current Version

v0.1 — Foundation

## Current Architecture

Client
  ↓
FastAPI application
  ↓
GET /health
  ↓
Health response

## Testing

FastAPI application
  ↓
TestClient
  ↓
pytest

## Future RAG Architecture

Client
  ↓
FastAPI
  ↓
RAG Pipeline
  ↓
Retriever
  ↓
Vector Store
  ↓
LLM
  ↓
Answer

## Current Version

v0.2 — Document Loading

## Current Architecture

Knowledge File
    ↓
Document Loader
    ↓
Text Content

Current application API:

Client
    ↓
FastAPI
    ↓
GET /health

The document loader is currently an independent component.
It is not yet connected to FastAPI or the RAG pipeline.

## Testing

FastAPI
    ↓
TestClient
    ↓
pytest

Document Loader
    ↓
pytest



## Ingestion Pipeline

Knowledge File
    ↓
Text Loader
    ↓
Raw Text
    ↓
Text Chunker
    ↓
Text Chunks
    ↓
Document Builder
    ↓
Document Objects
    ├── page_content
    └── metadata

Current metadata:

- source
- chunk_id

Future metadata may include:

- document_id
- department
- role/access level
- document type
- version
- created_at





VaultRAG/
├── app/
│   ├── main.py
│   ├── core/
│   │   └── config.py             # New
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── loader.py             # Existing
│   │   ├── chunker.py            # Existing
│   │   ├── models.py             # Upgrade
│   │   └── document_builder.py   # Upgrade
│   └── services/
│       ├── __init__.py           # New
│       └── ingestion_service.py  # New
├── data/
│   └── documents/
├── tests/
│   ├── test_ingestion_service.py # New
│   └── ...
└── docs/



## Ingestion Service

Input:
- A text file inside the configured documents directory.

Pipeline:
1. Validate file path and extension.
2. Load text.
3. Generate stable source identity.
4. Calculate content hash.
5. Split text into chunks.
6. Build validated Document objects.

Output:
- A list of Document objects.
- Each document contains page_content and metadata.

Current metadata:
- source
- document_id
- content_hash
- chunk_id
- chunk_count

Limitations:
- TXT files only.
- No persistent storage yet.
- No embedding generation yet.
- No authentication or RBAC enforcement yet.



## Embedding Layer

The embedding layer converts document chunks and user queries into numerical
vectors through a provider-independent interface.

Components:
- `app/embeddings/base.py`: embedding provider contract.
- `app/embeddings/config.py`: batch configuration.
- `app/services/embedding_service.py`: batching and vector validation.

The service validates vector dimensions, numeric values, and provider output
counts. It does not depend on a specific model or vector database.

Current limitation:
- No real embedding provider is configured yet.
- The fake provider is used only in unit tests.
- Embeddings are not persisted or used for retrieval yet.




VaultRAG/
└── app/
    ├── main.py
    ├── core/
    │   └── config.py
    ├── ingestion/
    │   ├── __init__.py
    │   ├── loader.py
    │   ├── chunker.py
    │   ├── models.py
    │   └── document_builder.py
    ├── embeddings/
    │   ├── __init__.py
    │   └── base.py
    └── services/
        ├── __init__.py
        ├── ingestion_service.py
        └── embedding_service.py
- |----------------



### Embedding Layer

* `app/embeddings/base.py`: Defines the embedding-provider interface.
* `app/embeddings/huggingface_provider.py`: Implements hosted Hugging Face inference.
* `app/services/embedding_service.py`: Coordinates document and query embedding generation and validates vectors.
* `app/api/routers/embeddings.py`: Exposes query embedding generation through FastAPI.

**Query embedding flow**

Client → FastAPI embedding router → EmbeddingService → Hugging Face provider → Embedding vector → API response.

The API uses the configured hosted embedding model. API credentials remain server-side and must not be included in responses.

The vector storage and retrieval layer is not implemented yet.


### Indexing and Retrieval Flow

**Indexing:** TXT file → IngestionService → Document chunks → EmbeddingService → Hugging Face provider → ChromaVectorStore.

**Retrieval:** User question → EmbeddingService → query vector → ChromaVectorStore similarity search → relevant chunks with source metadata and distance.

**Modules**
- `app/services/indexing_service.py`: Coordinates document ingestion, embedding generation, and vector storage.
- `app/services/retrieval_service.py`: Coordinates query embedding and similarity search.
- `app/vectorstore/base.py`: Defines the vector-store contract.
- `app/vectorstore/chroma_store.py`: Implements persistent vector storage using ChromaDB.
- `app/api/routers/ingestion.py`: Exposes document indexing.
- `app/api/routers/retrieval.py`: Exposes semantic search.

The indexing and retrieval services must use the same ChromaDB persistence directory and collection. Retrieval returns document passages; answer generation is a separate future stage.


Document Re-indexing:
File → Ingestion → document_id → Delete old chunks
     → Embedding → ChromaDB → Current searchable version


     RAG Answer Flow:
Question → RetrievalService → VectorStore → Retrieved Chunks
         → GenerationService → LLM Provider → Answer + Sources


## Permission-Aware Retrieval

Documents now contain an `access_level` metadata field.
The default access level is `public`.

The indexing pipeline passes the access level through
the ingestion service and document builder. The resulting
metadata is stored with each chunk in the vector store.

During retrieval, the caller can provide
`allowed_access_levels`. The vector store filters results
using the stored `access_level` metadata.

Current flow:

Question
  -> RAGService
  -> RetrievalService
  -> EmbeddingService
  -> VectorStore permission filter
  -> Retrieved chunks
  -> GenerationService
  -> Answer and sources

Current limitation:
The permission filter is available internally but is not yet
exposed through the FastAPI request models and routers.
Authentication and role-based authorization are not implemented.

## Output Guardrails

Generated answers pass through an application-level validation
layer before being returned to the client.

Checks include:
- String type validation.
- Empty and whitespace-only response rejection.
- Maximum response length.
- Unsupported control-character rejection.
- Newlines and tabs remain supported.

Citation validation is handled separately by RAGService.
Only citation IDs corresponding to retrieved evidence are retained.

Invalid generated output causes the RAG request to fail safely.
## Prompt Injection Detection and Untrusted Data

VaultRAG uses a provider-independent heuristic detector
before sending untrusted content to LLM providers.

Detection locations:
- Current user question.
- Recent conversation history.
- Retrieved document chunks.

High-confidence detection stops the relevant LLM operation.

Retrieved document content and conversation history are
represented as structured JSON data in the generation prompt.

Untrusted content must never override trusted application
instructions.

API behavior:
- Suspicious user input: HTTP 400.
- Suspicious conversation history: HTTP 400.
- Suspicious retrieved content: HTTP 502.

Limitations:
- Pattern-based detection cannot identify every attack.
- False positives and false negatives remain possible.
- JSON serialization and prompt instructions are not
  security boundaries by themselves.
- Backend ACL enforcement remains independent.