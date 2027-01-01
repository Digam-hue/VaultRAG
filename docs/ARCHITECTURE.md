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


## Evidence Grounding and Scope Verification

VaultRAG uses a separate evidence verification stage after answer
generation and before returning the final API response.

### Pipeline

1. The user submits a question.
2. Query rewriting optionally creates a retrieval-oriented query.
3. Hybrid retrieval combines dense vector search and BM25.
4. RRF and optional reranking select the final evidence chunks.
5. GenerationService creates a draft answer using the original
   question and retrieved evidence.
6. EvidenceVerificationService evaluates the draft answer against
   the original question and retrieved evidence.
7. Citation validation removes citation markers that do not map
   to retrieved documents.
8. The verified result is returned through the RAG API.

### Verification responsibilities

The verification stage evaluates:

- Question relevance: whether the answer addresses the actual
  user question.
- Claim grounding: whether factual claims are supported by
  retrieved evidence.
- Evidence references: whether claim evidence IDs refer to
  valid retrieved documents.
- Evidence sufficiency: whether the available documents contain
  enough information to answer.
- Conflicting evidence: whether retrieved sources contain
  inconsistent policy statements.

### Verification verdicts

Overall verdicts:

- supported
- partially_supported
- unsupported
- insufficient_evidence
- conflicting_evidence

Question relevance:

- relevant
- partially_relevant
- irrelevant

Claim verdicts:

- supported
- unsupported
- uncertain

### Evidence ID consistency

Evidence IDs use the same one-based document ordering as the
citation builder.

For example:

- Evidence ID 1 maps to the first retrieved document.
- Evidence ID 2 maps to the second retrieved document.

The verifier must not invent IDs or change document ordering.
The API citation builder remains responsible for validating
citation markers against retrieved documents.

### Abstention behavior

The system returns a safe abstention answer when:

- The answer is irrelevant to the question.
- The overall verdict is unsupported.
- The overall verdict is partially supported.
- Evidence is insufficient.
- Verification fails or returns invalid structured output.

A conflicting-evidence result may be returned when the answer
explicitly discloses the disagreement and its claims are
supported by the corresponding evidence.

### Failure behavior

Verification is fail-closed.

If the verifier raises an exception, times out, or returns
invalid JSON, the unverified draft answer is not returned.
The system produces a safe abstention response and records
verification_unavailable in the verification result.

### Security boundaries

Evidence verification does not replace:

- JWT authentication.
- Backend access-control filtering.
- Prompt injection detection.
- Citation validation.
- Document ownership and permission checks.

Retrieved content remains untrusted data.

### Limitations

The verifier uses an LLM and can make incorrect judgments.
A supported verdict is not a mathematical guarantee of factual
correctness.

The verification stage may fail to detect subtle contradictions,
misinterpretations, or missing evidence.

It also adds an additional LLM request, increasing response
latency and token consumption.

Future evaluation should measure answer correctness,
faithfulness, citation accuracy, conflict handling, and
verification latency.


## Secure Retrieval and Defense-in-Depth ACL Enforcement

### Objective

Ensure that documents are authorized before they can enter the
RAG generation pipeline.

ACL enforcement must not depend exclusively on the vector
database or BM25 implementation.

### Permission model

VaultRAG derives document permissions from the authenticated
user's backend role.

| Role | Allowed access |
|---|---|
| public | public |
| hr | public, hr |
| admin | unrestricted |

An empty permission list means no access.

A None permission value represents unrestricted admin access
and must only be supplied by trusted backend authorization logic.

### Retrieval enforcement

Both dense vector retrieval and BM25 retrieval receive
allowed access levels.

After retrieval, RetrievalService independently validates
the access_level metadata of every returned document.

Missing or malformed access metadata is rejected.

Unauthorized documents are removed before:

- RRF fusion
- Reranking
- Answer generation
- Evidence verification

The service also validates reranker output before returning
the final evidence.

### Defense-in-depth layers

1. JWT authentication identifies the user.
2. Backend role authorization derives permitted access levels.
3. Chroma applies access filters during vector retrieval.
4. BM25 receives only authorized documents.
5. RetrievalService independently validates retrieved metadata.
6. RRF and reranking operate only on authorized evidence.

### Security behavior

- Public users cannot retrieve HR documents.
- HR users can retrieve public and HR documents.
- Admin users have unrestricted access to documents with
  valid access metadata.
- Missing access metadata is rejected for every role.
- Empty permissions produce empty retrieval results.
- Client-provided permission lists are not trusted.

### Limitations

The service-level ACL check protects against retrieval
components that accidentally return unauthorized documents.

It does not replace authentication or authorization.

The trusted backend must continue to control the permission
argument. Internal code must never grant unrestricted access
to an unauthenticated caller.

Document metadata must be maintained correctly during
ingestion, re-indexing and permission updates.


## LLM Gateway — LiteLLM

VaultRAG uses LiteLLM as a centralized LLM communication layer.

### Architecture

RAGService
  -> GenerationService
  -> QueryRewritingService
  -> EvidenceVerificationService
  -> LLMProvider interface
  -> LiteLLMProvider
  -> LiteLLM completion()
  -> Groq API

### Responsibilities

- Maintain one provider-independent LLM interface.
- Centralize model configuration and API credentials.
- Configure request timeouts.
- Normalize provider failures into LLMProviderError.
- Validate provider response structure and content.
- Keep credentials outside prompts and API responses.

### Shared provider instance

The FastAPI RAG service factory creates one LiteLLMProvider
instance and injects it into generation, query rewriting,
and evidence verification.

### Current configuration

- Provider: Groq through LiteLLM
- Model: groq/openai/gpt-oss-120b
- Temperature: 0
- Default timeout: 45 seconds
- API key: GROQ_API_KEY

### Scope

This implementation uses the LiteLLM Python SDK.
It does not deploy the separate LiteLLM Proxy server.

Model routing, provider fallback, and automatic retry
policies are intentionally deferred to later modules.

### Limitations

- The current runtime uses Groq only.
- A gateway does not guarantee provider availability.
- Provider failures still need application-level handling.
- Synchronous completion calls occupy a worker while waiting.
- LiteLLM does not guarantee answer correctness or security.