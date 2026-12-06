# Initial architecture

PLA-AI is a pnpm workspace containing an Expo Android client, a Next.js web
client, a shared TypeScript design-token package, and a FastAPI backend. Both
clients have platform-appropriate application shells and Supabase email/password
authentication. User profiles and private document knowledge storage are backed
by Supabase PostgreSQL with Row Level Security. Conversational RAG and AI
answer-generation functionality are not implemented.

## Workspace dependencies

```text
apps/mobile ──┐
              ├──> packages/design-tokens
apps/web ─────┘
apps/mobile ───────> Supabase Auth
apps/web ──────────> Supabase Auth (SSR cookies)
apps/{mobile,web} ─> FastAPI ─> Supabase PostgREST (user JWT)
                         ├────> Supabase private Storage (user JWT)
                         └────> CPU Sentence Transformers model
```

Both apps declare `@pla-ai/design-tokens` as a `workspace:*` dependency and
consume the package's TypeScript entry point. Expo Metro resolves the workspace
package source, while Next.js transpiles it through `transpilePackages`.

The mobile app uses Expo Router and React Native. The web app uses the Next.js
App Router and Tailwind CSS. TypeScript strictness is shared through the root
`tsconfig.base.json`; application configs add framework-specific settings.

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
design tokens. Assistant, Memory, and Productivity pages remain presentation-only.
The Documents pages use authenticated upload, status, details, and delete APIs.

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
are in `docs/authentication.md`.

## Document ingestion

The web and Android Documents screens call the authenticated API. A Next.js
same-origin route forwards web calls to FastAPI; Android calls the configured
backend URL directly. FastAPI validates file type and size, computes a
per-user-deduplication SHA-256, stores the original privately, and schedules
extraction/indexing with in-process `BackgroundTasks`.

PyMuPDF extracts PDF text page by page; UTF-8 TXT decoding preserves Unicode.
Cleaned text is chunked with the `intfloat/multilingual-e5-small` tokenizer
(500-token target, 80-token overlap by default). A lazy per-process CPU model
manager loads the embedding model once and generates normalized 384-dimensional
`passage: ` embeddings in bounded batches. Chunk rows store primary and spanning
page metadata and use an HNSW cosine index for a later retrieval milestone.
The queue is not durable: process restarts can interrupt an ingestion job.
Setup and limitations are documented in `docs/document-ingestion.md`.

## Adding design tokens

Add new constants to the relevant file in
`packages/design-tokens/src/` (or create a focused token module), export its
values and types through `src/index.ts`, and consume the export from either app.
Keep each token value defined only once in the shared package.

Semantic color choices are success `#34D399` (green), warning `#FBBF24`
(amber), error `#F87171` (red), and information `#60A5FA` (blue). These distinct
hues are intended to remain recognizable against the dark surfaces.
