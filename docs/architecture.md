# PLA-AI architecture

PLA-AI is a pnpm workspace containing an Expo Android client, a Next.js web
client, a shared TypeScript design-token package, and a FastAPI backend. Both
clients have platform-appropriate application shells and Supabase email/password
authentication. User profiles, private document knowledge, conversations, and
messages are backed by Supabase PostgreSQL with Row Level Security. The backend
provides multilingual semantic retrieval and provider-configurable grounded
answer generation.

## Workspace dependencies

```text
apps/mobile ──┐
              ├──> packages/design-tokens
apps/web ─────┘
apps/mobile ───────> Supabase Auth
apps/web ──────────> Supabase Auth (SSR cookies)
apps/{mobile,web} ─> FastAPI ─> Supabase PostgREST (verified user JWT)
                         ├────> Supabase private Storage (user JWT)
                         ├────> append_conversation_exchange (backend-only service_role)
                         ├────> CPU Sentence Transformers model
                         └────> Configured Groq or optional Ollama chat provider
```

Both apps declare `@pla-ai/design-tokens` as a `workspace:*` dependency and
consume the package's TypeScript entry point. Expo Metro resolves the workspace
package source, while Next.js transpiles it through `transpilePackages`.

The mobile app uses Expo Router and React Native. The web app uses the Next.js
App Router and Tailwind CSS. TypeScript strictness is shared through the root
`tsconfig.base.json`; application configs add framework-specific settings.
Both assistant experiences use the same authenticated conversation APIs and
render persisted source citations.

## Application shell and routes

The Android app uses an Expo Router root stack with four bottom tabs: Home,
Assistant, Memory, and Documents. Productivity, Settings, and Profile are
secondary stack routes available from the profile menu. The tab navigator uses
history-based back behavior; secondary screens use the native stack back action
and respect the safe area.

The web app places its workspace routes in `apps/web/app/(workspace)/`, where a
shared client shell provides the responsive sidebar, mobile drawer, page title,
and profile menu. The route group maps to `/`, `/assistant`, `/memory`,
`/documents`, `/productivity`, `/settings`, and `/profile`. The component
playground at `/design-system` remains outside the workspace shell; the original
token preview is available at `/design-foundation`.

Both clients reuse their platform-specific Task 02 UI components and the shared
design tokens. The Assistant provides authenticated conversations, configurable
semantic or hybrid document search, and persisted source references. Memory and Productivity
remain presentation-only. Documents uses authenticated upload, status, details,
and delete APIs.

## Authentication and profile security

Supabase Auth handles passwords and issues access tokens. The Expo client
persists its session through `expo-secure-store`; the web client uses
`@supabase/ssr` cookie storage and a Next.js `proxy.ts` refresh/protection layer.
The web profile API route verifies the signed-in Supabase user server-side
before forwarding that user's access token to FastAPI.

FastAPI validates asymmetric Supabase JWT signatures against a TTL-cached JWKS,
including issuer, audience, expiry, issued-at, and subject claims. Legacy HS256
tokens are checked with the Supabase Auth `/user` endpoint rather than trusting
an unverified token or storing the project's signing secret. Profile ownership
comes only from the verified subject. Profile PostgREST requests forward that
user token and the public publishable key, preserving database RLS; there is no
service-role profile access. Document uploads likewise use the authenticated
user's JWT for Storage and PostgREST. The document migration adds owner-only RLS
for documents, chunks, and ingestion jobs plus path-prefix Storage policies.

The ordered database migration under
`infrastructure/database/migrations/` creates the user profile table, signup
trigger, updated timestamp trigger, and owner-only RLS policies. It must be
applied manually to each Supabase project. Local setup and verification steps
are in `docs/authentication.md`. The conversational migrations add owner-scoped
conversation and message tables, an invoker-security vector search function,
and an atomic message-pair RPC. The forward corrective migration revokes
authenticated direct message insertion and restricts the `SECURITY INVOKER`
append RPC to `service_role`; it is owned by `postgres`, has an empty
`search_path`, and checks that the explicitly supplied owner matches the locked
conversation row before writing. FastAPI derives that owner ID only from its
verified user JWT. Its separate service-role credential is constrained in the
backend REST client to this RPC alone and is never sent to either client.
Search, reads, and document access remain user-token/RLS scoped. Deleting a
conversation cascades to messages only; it does not touch uploaded documents.

## Document ingestion

The web and Android Documents screens call the authenticated API. A Next.js
same-origin route forwards web calls to FastAPI; Android calls the configured
backend URL directly. FastAPI validates file type and size, computes a
per-user-deduplication SHA-256, stores the original privately, and schedules
extraction/indexing with in-process `BackgroundTasks`.

PyMuPDF extracts PDF text page by page using `find_tables()` and coordinate-grouped
layout extraction to preserve table-row associations, alongside UTF-8 TXT
decoding and Unicode NFC normalization. Scanned-like pages (image-only with
minimal selectable text) are flagged in document metadata without automatic OCR.
During ingestion, deterministic identifier extraction persists exact numeric and
alphanumeric references (preserving leading zeros as `TEXT`) into
`public.document_identifiers` and records text-derived language codes into
`public.documents`.
Cleaned text is chunked with the `intfloat/multilingual-e5-small` tokenizer
(500-token target, 80-token overlap by default). A lazy per-process CPU model
manager loads the embedding model once and generates normalized 384-dimensional
`passage: ` embeddings in bounded batches. Chunk rows store primary and spanning
page metadata and use an HNSW cosine index. Queries reuse the singleton
embedding model with the `query: ` prefix and invoke database-side cosine
search. Search is restricted to completed documents owned by the authenticated
user and has configurable top-K and similarity thresholds. The forward-only
Task 07 migration adds a `simple`-configuration PostgreSQL `tsvector` GIN index,
owner-scoped keyword and filtered semantic RPCs. `simple` preserves normalized
Unicode tokens without English stemming; it is not Tamil linguistic analysis.
The backend combines independently ranked semantic and keyword candidates with
RRF and may optionally rerank a bounded candidate set with a lazily loaded,
CPU-only multilingual cross-encoder. Metadata filters are limited to existing
document IDs, MIME types, and creation timestamps; database ownership checks
remain independent of user-supplied filters.

For queries, `QueryUnderstandingService` classifies intent (`exact_identifier`,
`metadata`, `keyword`, `semantic`, `conversational_followup`) and routes
requests through `RetrievalService.orchestrate(...)` to exact identifier lookup,
structured document metadata queries, PostgreSQL keyword search (`tsvector` GIN +
`pg_trgm`), or semantic/hybrid RRF retrieval with `EvidenceResolutionService`
(context-window expansion, table-row verification, and ambiguity detection) and
validated `navigation_url` citations (`/documents?documentId=<id>&page=<n>`).

Conversation follow-ups may optionally be reformulated by the configured LLM;
the original user text remains in conversation history and provider failures
fall back to the original query. The conversation service builds a token-limited,
Unicode-preserving context with exact/near-duplicate suppression, per-document
limits, and ranked round-robin coverage, with internal source IDs. It instructs
the selected LLM to treat document content
as untrusted data, validates structured responses, and rejects unknown
citations. Groq is the initial hosted provider; Ollama is optional. Provider
model names and credentials are configured only on the backend. Conversation
exchanges are persisted atomically by the trusted backend RPC; RLS remains
enabled, and the service-role key is never sent to either client. See
`docs/conversational-rag.md` for provider setup, corrective migration steps,
evaluation, and verification. The ingestion queue remains in-process and is
not durable.

## Adding design tokens

Add new constants to the relevant file in
`packages/design-tokens/src/` (or create a focused token module), export its
values and types through `src/index.ts`, and consume the export from either app.
Keep each token value defined only once in the shared package.

Semantic color choices are success `#34D399` (green), warning `#FBBF24`
(amber), error `#F87171` (red), and information `#60A5FA` (blue). These distinct
hues are intended to remain recognizable against the dark surfaces.


## Personal Memory and Structured Knowledge (Task 08)

Task 08 extends the RAG pipeline with a user-controlled structured knowledge layer backed by Supabase PostgreSQL (`202612260001_create_personal_memory.sql`) with Row Level Security enabled on all five tables:

- `knowledge_entities`: Canonical entities (extensible types, Tamil/English Unicode NFC normalization, conservative alias matching).
- `knowledge_facts`: Subject-predicate-object claims (both entity-to-value and entity-to-entity) with verification lifecycle (`pending_review`, `confirmed`, `rejected`, `archived`, `conflicted`), temporal bounds (`valid_from`, `valid_until`, `source_date`), and audit history in `metadata.audit_log`.
- `entity_relationships`: Canonical entity-to-entity links referencing their backing `fact_id` (`on delete cascade`) to avoid divergent duplicate state.
- `memory_sources`: Provenance records linking each fact to its originating document chunk (`document_id`, `chunk_id`, `page_number`) or conversation message (`conversation_id`, `message_id`) and exact `source_excerpt`.
- `memory_extraction_jobs`: Asynchronous extraction tracking with `content_hash` deduplication.

### Backend & UI Integration

- `backend/app/modules/memory/`: `extraction_service.py` (Pydantic-validated LLM extraction reusing `ChatCompletionProvider`), `normalization.py` (conservative entity matching, deterministic duplicate/conflict detection, temporal parsing), and `memory_service.py` (lifecycle CRUD, conflict resolution, bounded RAG retrieval).
- `backend/app/api/v1/memories.py`: Authenticated `/api/v1/memories` endpoints.
- `backend/app/rag/generation/answer_service.py` & `conversation_service.py`: Knowledge-aware RAG that distinguishes `confirmed`, `pending_review`, and `conflicted` memories alongside hybrid document retrieval.
- `apps/web/components/memory/MemoryWorkspace.tsx` & `apps/mobile/app/(tabs)/memory.tsx`: Cross-platform Memory dashboard, list, filters, detail inspection, provenance view, conflict resolution, and lifecycle actions.
