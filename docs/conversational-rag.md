# Conversational RAG

The Assistant retrieves relevant passages from the signed-in user's completed
PDF/TXT documents, asks a configured backend LLM for a grounded answer, and
displays only validated source references. It supports English, Tamil, and
mixed-language questions through the existing `intfloat/multilingual-e5-small`
embedding model.

## Database setup

The first three migrations were applied for the existing installation. Do not
re-run them or edit their history. To apply this security correction, run only
`202612060003_harden_conversational_rag_security.sql` once in the Supabase SQL
Editor, as described in [Safe corrective migration procedure](#safe-corrective-migration-procedure).

For a fresh Supabase project, apply migrations in filename order:

1. `202612050001_create_profiles.sql`
2. `202612060001_create_personal_documents.sql`
3. `202612060002_create_conversational_rag.sql`
4. `202612060003_harden_conversational_rag_security.sql`
5. `202612080001_hybrid_retrieval.sql`
6. `202612080002_intelligent_retrieval_upgrade.sql`

The original conversational migration creates `conversations` and `messages`
with owner-only RLS. The forward-only correction removes direct message INSERT
privileges and the insert policy, without dropping tables or changing existing
rows, IDs, metadata, or uploaded documents. It keeps:

- `search_document_chunks` performs cosine similarity in PostgreSQL and filters
  by `auth.uid()` and completed document status. It remains `SECURITY INVOKER`
  and rejects NULL embeddings, match counts, and similarity thresholds.
- `append_conversation_exchange` writes the user and assistant messages in one
  transaction. It remains `SECURITY INVOKER`, is owned by `postgres`, has an
  empty `search_path`, and is executable only by `service_role`. The RPC
  requires `p_user_id`, checks that it owns the locked conversation before any
  write, and retains request-ID idempotency.

Normal API reads and document search still use the verified user's access
token and RLS. FastAPI verifies each user JWT and obtains the owner ID from its
verified authentication context; it never accepts ownership or message roles
from the request body. The backend's separate `SupabaseServiceRoleClient`
exposes only the fixed append RPC. The service-role key must exist only in the
backend environment; never put it in web/mobile environment variables, client
bundles, logs, or source control. Deleting a conversation deletes its messages
but does not delete documents.

Task 07 adds the forward-only `202612080001_hybrid_retrieval.sql` migration.
It adds a generated `simple`-configuration full-text vector and GIN index, plus
owner-scoped keyword and metadata-filtered vector RPCs. The `simple`
configuration avoids English stemming; PostgreSQL full-text search does not
provide Tamil morphology or language-specific phrase understanding. The
migration runs a Unicode smoke test on the target PostgreSQL version, but
tokenization of representative Tamil and mixed-language terms should still be
checked after applying it. Before keyword search, the backend removes a small
set of English question stop words while leaving Tamil and other Unicode
tokens untouched. The RPC OR-matches remaining `simple` tokens and ranks chunks
by term coverage; it is a lexical candidate generator, not a relevance
guarantee. Search operators and token parsing remain PostgreSQL's configured
text-search behavior.

This migration has **not** been applied automatically. Review the SQL and back
up the target project, then run only this file once in Supabase SQL Editor.
Run its whole transaction so the built-in checks can abort on a security
invariant failure. Confirm both retrieval functions are `SECURITY INVOKER`,
only `authenticated` can execute them, `auth.uid()`/document ownership
conditions and RLS remain enabled, and the GIN index exists before setting
`RETRIEVAL_MODE=hybrid` or `hybrid_with_reranking`. The original migrations
must not be edited or rerun. Rollback should be a separately reviewed forward
migration; do not manually drop the generated column or indexes.

The intelligent retrieval upgrade adds the forward-only
`202612080002_intelligent_retrieval_upgrade.sql` migration. It enables `pg_trgm`,
adds `detected_languages`, `tags`, and `extraction_warnings` to
`public.documents`, adds a `pg_trgm` GIN index on `document_chunks.content`,
introduces `public.document_identifiers` (storing `TEXT` values with leading
zeros preserved and owner-only RLS), upgrades `search_document_chunks_keyword`
with exact-substring and trigram support, and adds `SECURITY INVOKER`
`search_document_identifiers`, `get_chunk_context_window`, and
`list_documents_metadata` RPCs (all `set search_path = ''`, granted only to
`authenticated`). Like `202612080001_hybrid_retrieval.sql`, apply this
migration manually in the Supabase SQL Editor before enabling full production
identifier/metadata/keyword database queries.

## Safe corrective migration procedure

1. In Supabase Dashboard, open **SQL Editor** and confirm the project is the
   intended PLA-AI project.
2. Make a database backup or point-in-time recovery checkpoint according to
   your Supabase plan.
3. Open `infrastructure/database/migrations/202612060003_harden_conversational_rag_security.sql`
   from this repository. Run only this new file. Do not re-run
   `202612060002_create_conversational_rag.sql`; it has already been applied.
4. Have the updated backend code ready and add the legacy `service_role` JWT
   key to the backend secret store. Pause conversation sends for the brief
   database/backend cutover.
5. Run the whole script in one SQL Editor execution. It starts a transaction,
   applies only grants/policy/function changes, checks security invariants, and
   commits. Any failed assertion aborts the transaction; inspect the error and
   do not manually commit partial changes.
6. Confirm the verification query results printed at the end:
   - `authenticated_can_insert_messages`, `anon_can_insert_messages`,
     and `no_client_column_insert_grants` are `false`, `false`, and `true`,
     respectively.
   - The messages policies include owner-scoped SELECT and DELETE policies,
     with no INSERT/ALL policy. Conversation and document owner policies remain.
   - `append_conversation_exchange` has the new signature containing
     `p_user_id`, is owned by `postgres`, `is_security_definer` is `false`,
     `authenticated_can_execute`, `anon_can_execute`, and `public_can_execute`
     are all `false`, and `service_role_can_execute` is `true`. The old
     six-argument signature must be absent and `function_settings` must contain
     `search_path=""`.
   - `search_document_chunks` has `is_security_definer = false` and remains
     executable by `authenticated`.
   - RLS remains enabled for conversations, messages, documents, chunks, and
     storage objects; the `personal-documents` bucket reports `public = false`.
7. Set `SUPABASE_SERVICE_ROLE_KEY` in `backend/.env` only and restart FastAPI
   with the updated code. Resume conversation sends and verify an authenticated
   user can send a message. Keep using the existing publishable key and user
   JWT for ordinary API calls. Also verify direct `authenticated` INSERT on
   `public.messages` and execution of either append-RPC signature are denied.
   The append RPC must reject a `p_user_id` that does not own its conversation.

Do not paste the service-role key into the SQL Editor or share it with clients.
If the transaction fails, the correction is rolled back; the already-applied
original migration and user data remain untouched.

## Backend provider configuration

Copy/update `backend/.env` from `backend/.env.example`. Provider and privileged
Supabase credentials in this section are server-side only; never put them in
web or mobile environment files.

The backend also requires `SUPABASE_SERVICE_ROLE_KEY` for trusted assistant
message persistence after the corrective migration. Use the legacy `service_role`
JWT key from the Supabase project API settings; do not use the publishable key.
Store it only in `backend/.env` or the backend hosting secret manager. It is
not needed by either client and must not be renamed to a `NEXT_PUBLIC_` or
`EXPO_PUBLIC_` variable. The backend REST wrapper permits this credential only
for `POST /rest/v1/rpc/append_conversation_exchange`; all ordinary database and
document operations continue to use the verified user's JWT. A missing key
fails closed rather than falling back to a user-executable RPC.

### Groq (default)

Set `LLM_PROVIDER=groq`, `GROQ_API_KEY` to a private Groq API key, and
`GROQ_MODEL` to a model available in your Groq account. The application does
not hardcode a model identifier.

### Optional Ollama

Set `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL` to an endpoint reachable from the
backend, and `OLLAMA_MODEL` to a locally installed model that supports
structured JSON chat output. No API key is used by this provider.

The remaining backend settings control retrieval and resource limits:

- `RETRIEVAL_TOP_K` defaults to 5 and is bounded to 1–20.
- `RETRIEVAL_MODE` selects `semantic_only` (default), `hybrid`, or
  `hybrid_with_reranking`. The legacy `HYBRID_RETRIEVAL_ENABLED=true` remains
  supported as an alias for `hybrid`.
- Semantic and keyword candidate counts default to 20 each; both are bounded
  to the SQL RPC's 1–20 limit. `RETRIEVAL_RRF_CONSTANT` defaults to 60.
- `RERANKER_MODEL_NAME` defaults to `BAAI/bge-reranker-v2-m3`, a multilingual
  cross-encoder. It is not downloaded or loaded unless
  `RETRIEVAL_MODE=hybrid_with_reranking`. The CPU-only model is reused by the
  backend process; candidate count is bounded and model errors leave the RRF
  order intact. CPU latency and memory use must be benchmarked on the target
  host before enabling.
- `QUERY_REFORMULATION_ENABLED` defaults to false. When enabled, the configured
  LLM may rewrite a context-dependent follow-up for retrieval; history is
  bounded, treated as untrusted input, and failures fall back to the original
  query. The original question is still persisted and answered.
- Optional message filters are `document_ids`, `mime_type`,
  `created_after`, and `created_before`. Dates must be timezone-aware. They
  apply to both retrieval legs and never replace JWT/RLS ownership checks.
- Context defaults to at most 5 chunks and 2 chunks per document;
  `RAG_MAX_CONTEXT_TOKENS` remains the hard token budget. Near-duplicate
  filtering uses `RAG_NEAR_DUPLICATE_THRESHOLD` (0.9 by default).
- `RETRIEVAL_SIMILARITY_THRESHOLD` defaults to 0.79. This initial value was
  selected against the small synthetic evaluation set and should be calibrated
  with representative private-document questions before production use.
- `RAG_MAX_CONTEXT_TOKENS` defaults to 6000.
- `MAX_CHAT_MESSAGE_CHARS` defaults to 8000.
- `CONVERSATION_HISTORY_MESSAGES` defaults to 8.
- `LLM_TIMEOUT_SECONDS` defaults to 60.

The default query embedding has the `query: ` prefix; existing stored passage
vectors keep their `passage: ` prefix and 384 dimensions. Inference reuses the
same lazy CPU model instance as ingestion. Context text is token-limited,
de-duplicated, diversified across documents, kept in Unicode, and given
internal source IDs. The system prompt
marks retrieved text and prior chat history as untrusted. Invalid provider JSON
or citations outside the returned context are rejected instead of being
silently repaired.

## APIs

All endpoints require a valid Supabase bearer token:

- `POST /api/v1/conversations` — create a conversation.
- `GET /api/v1/conversations` — list the caller's conversations.
- `GET /api/v1/conversations/{conversation_id}` — get owned conversation and
  message history.
- `POST /api/v1/conversations/{conversation_id}/messages` — send
  `{"content":"...","request_id":"<client-generated UUID>"}` and receive the
  persisted user/assistant messages, citations, and retrieval metadata. Retrying
  the same pending message with its original request ID returns the saved
  exchange rather than generating or persisting a duplicate.
- `DELETE /api/v1/conversations/{conversation_id}` — delete the conversation
  and its messages.

Web requests use the same-origin authenticated Next.js proxy. Android sends
requests directly to FastAPI using the current Supabase session token.

## Local checks and evaluation

Run the app clients and backend in separate terminals:

```powershell
pnpm dev:backend
pnpm dev:web
pnpm dev:mobile
```

Run backend tests from the repository root with the backend environment active:

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

The synthetic multilingual retrieval dataset is in
`backend/app/evaluation/retrieval_dataset.json`. Expected source IDs are
manually labeled fixture IDs, not IDs from user documents. It covers English,
Tamil, mixed-language, follow-up, exact-term, multi-source, unsupported, and
document-filter cases. Run the reproducible semantic-vs-RRF benchmark with the
configured real embedding model (network access may be required to download
it):

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.evaluation.retrieval_evaluation
```

The benchmark reports Recall@5, Precision@5, MRR, nDCG@5, and average latency
for semantic-only and RRF rankings. Its keyword leg is a Unicode token-overlap
emulation, not an actual PostgreSQL RPC. Reported fixture latency excludes
Supabase/network time. When reranking mode is enabled, the script additionally
loads and measures the configured CPU cross-encoder. Unsupported-question
cases are reported separately from positive-case retrieval metrics. This
fixture is not an LLM answer-quality benchmark and does not replace
account-isolation checks.

### Historical Task 06 baseline

The earlier Task 06-only fixture had nine synthetic passages and seven positive
questions. Its semantic-only baseline (top_k=5, threshold 0.79) measured
Recall@5 **1.000**, Precision@5 **0.343**, and MRR **0.857**. The fixture has
since been extended, so these historical results are not directly comparable
to the current Task 07 run. Neither synthetic benchmark is a production quality
guarantee; measure representative, manually verified owned-document queries
before enabling hybrid retrieval or reranking in production.

### Task 07 fixture comparison

The Task 07 evaluator was run with the real
`intfloat/multilingual-e5-small` model on the current 13-case fixture
(11 positive and 2 unsupported cases), `top_k=5`, and the default 0.79
similarity threshold:

| Mode          | Recall@5 | Precision@5 |    MRR | nDCG@5 | Average local latency |
| ------------- | -------: | ----------: | -----: | -----: | --------------------: |
| Semantic-only |   1.0000 |      0.3455 | 0.9091 | 0.9234 |              35.67 ms |
| Hybrid + RRF  |   1.0000 |      0.3455 | 1.0000 | 0.9927 |              36.53 ms |

Neither mode returned a result for the two unsupported cases. On this fixture,
RRF improved MRR and nDCG without changing recall or precision; measured
additional local latency was about 0.86 ms/query. This is not a PostgreSQL
benchmark: the keyword leg is a Unicode token-overlap emulation, and measured
latency excludes Supabase RPC/network time. The fixture is synthetic, so the
result cannot establish production retrieval quality. Reranking remained
disabled and its latency was not measured.

## Manual Supabase/provider verification

After applying migrations and configuring a real provider:

1. Sign in, ensure at least one PDF/TXT document has `completed` status, and ask
   an answerable question in `/assistant` on web and Android.
2. Verify each citation shows the actual document title and stored page
   metadata. Ask an unrelated question and verify the assistant marks evidence
   insufficient without citing a source.
3. Create another Supabase account. Verify it cannot list, read, search, or
   delete the first account's conversations, messages, chunks, or documents.
4. Delete a conversation and verify its messages disappear while its source
   document remains in Documents.

Automated provider/API tests use mocks. They do not prove that a live Supabase
migration, RLS policy, provider key, provider model, or Android device network
configuration is correct. The semantic evaluation loads the real embedding
model but uses a local synthetic corpus; it does not call Supabase or an LLM.
