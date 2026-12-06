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
deduplicated, kept in Unicode, and given internal source IDs. The system prompt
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
`backend/app/evaluation/retrieval_dataset.json`. Expected source IDs are manually
labeled. To measure Recall@5, Precision@5, and MRR with the configured real
embedding model (network access may be required to download it), run:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.evaluation.retrieval_evaluation
```

No metric is implied by the fixture or its tests; use the script output as the
measured result for the current model/configuration. Unsupported-question cases
are reported separately from positive-case retrieval metrics. The evaluation
is not an LLM answer-quality benchmark and does not replace account-isolation
checks.

### Measured synthetic baseline

The evaluation was run with the real `intfloat/multilingual-e5-small` model on
the nine synthetic passages and seven positive questions in the checked-in
dataset, using `top_k=5` and a cosine threshold of `0.79`. The measured metrics
were Recall@5 **1.000**, Precision@5 **0.343**, and MRR **0.857**. Both
unsupported questions returned zero passages above the configured threshold.
The threshold sweep found the same positive recall at `0.78` and `0.79`, with
no unsupported-case hits on this fixture; `0.85` reduced Recall@5 to `0.500`.
This is a small synthetic calibration set, not a production quality guarantee,
and Precision@5 shows that irrelevant passages can still appear among the five
candidates.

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
