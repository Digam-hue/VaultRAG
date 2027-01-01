# VaultRAG Architecture Decisions

## Decision 001 — Start with a simple architecture

### Decision

VaultRAG will begin with a minimal project structure and gradually become more sophisticated.

### Reason

The goal is to understand each component rather than starting with a production architecture that hides the underlying concepts.

---

## Decision 002 — FastAPI from the beginning

### Decision

FastAPI will be introduced from the first working version.

### Reason

The final system will be an API-based AI application, so API development should be learned alongside the RAG system rather than added only at the end.

---

## Decision 003 — Test components independently

### Decision

Each important component should eventually have its own tests.

### Reason

This allows us to identify whether a problem comes from loading, chunking, embedding, retrieval, generation, or API integration.



## Embedding Provider Abstraction

Decision:
Keep model-specific behavior behind an embedding provider interface.

Reasons:
- Avoid coupling retrieval to one embedding model.
- Permit local and hosted providers to be evaluated separately.
- Test batching and validation without downloading a model.
- Validate vector dimensions before vectors reach storage.

Trade-off:
A provider implementation is still required before real semantic search
can work.



## Decision — Hosted Embedding Provider

**Decision:** Use a provider interface with a Hugging Face hosted inference implementation for the initial embedding integration.

**Reasoning:** Hosted inference avoids requiring model weights and heavy inference dependencies on the development laptop. The provider can be replaced without redesigning the embedding service.

**Trade-offs:** Requires network access, valid credentials, model/provider availability, and compliance with inference quotas or pricing limits.

**Security:** Credentials are supplied through environment configuration and must not be committed or returned by API endpoints.

**Future consideration:** Evaluate a multilingual model if the knowledge base requires multilingual retrieval.
git






## Decision — Initial Vector Store

**Decision:** Use ChromaDB with persistent local storage for the initial VaultRAG retrieval implementation.

**Reasoning:** It provides a straightforward way to store embeddings, text, and metadata while learning and validating the RAG pipeline.

**Trade-offs:** Local persistence is convenient for development but requires careful configuration for deployment, backups, concurrent access, and authorization filtering.

**Future consideration:** Reassess ChromaDB versus Qdrant or PostgreSQL with pgvector when deployment and permission-aware retrieval requirements are implemented.

Document replacement:
Re-indexing uses document_id to remove all previously indexed chunks before
storing the new version. This prevents stale chunks from an older document
version remaining in the vector store.

LLM abstraction:
The application depends on an LLMProvider interface rather than directly
depending on Groq. This allows the LLM provider to be replaced later.

Grounded generation:
The generation service instructs the LLM to answer only from retrieved
context and avoid unsupported claims.

## Decision — Application-Level Output Guardrails

Decision:
Validate generated answers before returning them to clients.

Reasons:
- Prevent malformed or empty model responses.
- Enforce a predictable maximum response size.
- Reject unsupported control characters.
- Keep output validation independent of the LLM provider.

Citation integrity remains a separate responsibility of RAGService.

Trade-offs:
- Invalid responses are rejected rather than automatically repaired.
- Basic validation does not establish factual correctness or faithfulness.
- Semantic verification requires additional evaluation and security layers.



## Decision — Prompt Injection Detection

Decision:
Introduce a provider-independent heuristic detector for
high-confidence prompt injection patterns.

Detection applies to user questions, conversation history,
and retrieved document chunks.

Reasons:
- Prevent known direct injection patterns from reaching LLMs.
- Detect malicious instructions embedded in retrieved documents.
- Keep security checks independent of Groq.
- Avoid broad keyword rules that block ordinary enterprise content.

Enforcement:
- Reject suspicious user input and conversation history.
- Stop generation when retrieved evidence contains a detected attack.
- Do not expose matched content in API errors.

Trade-offs:
- Pattern-based detection has false positives and false negatives.
- Suspicious documents can make otherwise answerable questions fail.
- Detection does not guarantee protection against novel or obfuscated attacks.



## Decision: Add a Separate Evidence Verification Stage

### Context

Citation validation confirms that citation IDs map to retrieved
documents. However, a valid citation does not prove that the
associated document supports the factual claim.

Generation instructions alone also cannot guarantee that an
answer is relevant, grounded, or appropriately abstains when
evidence is insufficient.

### Decision

Introduce EvidenceVerificationService between answer generation
and the final API response.

The service receives:

- Original user question.
- Generated draft answer.
- Retrieved evidence chunks.

It asks the configured LLM provider to evaluate question
relevance, factual claim support, evidence sufficiency, and
conflicting evidence.

The verifier returns structured JSON containing an overall
verdict and individual claim verdicts.

### Design choices

- Reuse the existing LLMProvider abstraction.
- Reuse the configured provider rather than introducing another
  provider dependency.
- Keep verification separate from GenerationService.
- Preserve evidence numbering used by citation validation.
- Validate all evidence IDs returned by the verifier.
- Reject malformed verification responses.
- Fail closed when verification is unavailable.
- Permit explicitly disclosed conflicting evidence.

### Trade-offs

Benefits:

- Adds an independent grounding check.
- Reduces the chance of returning unsupported claims.
- Provides structured verification metadata to API clients.
- Makes abstention decisions explicit.

Costs:

- Adds an additional LLM request.
- Increases latency and token consumption.
- The verifier can make incorrect judgments.
- LLM-based verification is not a formal proof of correctness.

### Alternatives considered

1. Prompt-only grounding:
   Rejected because generation instructions alone cannot
   independently verify the resulting answer.

2. Citation-presence validation:
   Rejected as insufficient because a citation can exist
   without supporting the associated claim.

3. Separate local NLI model:
   Deferred because it adds model installation and resource
   costs, especially on the current development machine.

### Consequences

Answer quality must be evaluated using independent test cases
and representative evidence.

The verifier's supported verdict must not be treated as
guaranteed truth.

Future work should measure false acceptance, false rejection,
citation accuracy, conflict detection, latency, and cost.


## Decision — Defense-in-Depth ACL Enforcement

### Context

VaultRAG already applies access-level filtering in Chroma
and passes permissions to BM25 retrieval.

However, relying exclusively on individual retrieval
components creates a security dependency.

A faulty adapter, future database migration or incorrect
retrieval implementation could return unauthorized documents.

### Decision

Introduce a centralized document authorization helper
and independently validate retrieval results inside
RetrievalService.

### Enforcement

- Vector retrieval results are validated.
- BM25 input documents are validated.
- BM25 output is validated.
- RRF candidates are validated before reranking.
- Reranker output is validated before returning evidence.

Missing or malformed access metadata is rejected.

An empty permission list returns no documents.

None represents unrestricted admin access and must only
originate from trusted backend authorization.

### Alternatives considered

1. Rely exclusively on Chroma filters:
   Rejected because another retrieval implementation might
   ignore or incorrectly apply those filters.

2. Filter only after RRF:
   Rejected because unauthorized content would already have
   entered the fusion stage.

3. Filter only before generation:
   Rejected because unauthorized documents could already
   have reached the reranker.

### Trade-offs

Benefits:
- Adds defense in depth.
- Protects against faulty retrieval adapters.
- Prevents unauthorized evidence from reaching downstream
  ranking and generation components.
- Centralizes document permission validation.

Costs:
- Adds metadata validation at several pipeline stages.
- Requires valid access metadata on indexed documents.
- Adds additional security tests and maintenance.

### Security limitation

This design assumes that the authenticated backend supplies
the correct permission list.

It does not make an untrusted internal caller safe if that
caller can directly pass unrestricted permissions.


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