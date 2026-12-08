# PLA-AI

PLA-AI (Personal Life Intelligence Assistant) is a personal intelligence
platform. This repository contains a pnpm monorepo, shared design tokens,
platform-specific UI component libraries, responsive Android and web application
shells, a FastAPI/Supabase authentication foundation, private PDF/TXT ingestion,
and multilingual semantic retrieval with cited conversational RAG.

## Technology stack

- pnpm workspaces
- React Native, Expo, Expo Router, and TypeScript for Android
- Next.js App Router, React, TypeScript, and Tailwind CSS for web
- `@pla-ai/design-tokens` for shared TypeScript design values
- FastAPI, Pydantic, PyJWT, and HTTPX for the backend API
- PyMuPDF and Sentence Transformers (`intfloat/multilingual-e5-small`) for
  document extraction and CPU embeddings; pgvector for vector storage
- Groq as the configurable hosted LLM provider, with optional Ollama support
- Supabase Auth/PostgreSQL with Row Level Security for authentication, profiles,
  and personal documents
- Expo SecureStore on mobile and Supabase SSR cookies on web
- ESLint and Prettier

## Repository structure

```text
apps/
  mobile/                 Expo Android app, navigation, UI components, and playgrounds
  web/                    Next.js app shell, routes, UI components, and playgrounds
backend/                  FastAPI API, JWT/profile services, and PDF/TXT ingestion
packages/
  design-tokens/          Shared colors, typography, spacing, and radius
infrastructure/
  database/migrations/    Supabase schema, RLS/pgvector, and security migrations
docs/
  architecture.md         Workspace and application-shell architecture
  design-system.md        Component and icon usage guidance
  authentication.md       Supabase setup, migration, and manual test instructions
  document-ingestion.md   Document ingestion setup, processing, and verification
  conversational-rag.md   Retrieval, provider, conversation, migration, and evaluation guide
```

## Application routes

Both apps provide Home, Assistant, Memory, Documents, Productivity, Settings,
and Profile navigation. Memory and Productivity remain planned features. The
Assistant supports authenticated conversations with semantic retrieval,
optional hybrid retrieval, and source citations. Documents supports authenticated PDF/TXT upload, status,
details, and deletion. The existing component showcase remains at
`/design-system`, and the original token preview is available at
`/design-foundation`.

- Android: four Expo Router bottom tabs; Productivity, Settings, and Profile
  are available from the profile menu.
- Web: responsive sidebar, collapsible desktop navigation, mobile navigation
  drawer, and profile menu.
- Login and registration routes: `/login` and `/register`.
- Backend: `/api/v1/health`, `/api/v1/auth/me`, `/api/v1/auth/validate`,
  `/api/v1/profile` (GET/PATCH), and `/api/v1/documents` upload/list/detail/
  status/delete endpoints, plus `/api/v1/conversations` CRUD and message APIs.

## Prerequisites

- Node.js 20.19+, 22.13+, or 24+
- pnpm 9 or newer (the workspace pins pnpm 10.12.4)
- Android Studio and an Android emulator or device to run the mobile app
- Expo Go or a development build compatible with the project's Expo SDK

## Install

```sh
pnpm install
```

## Run the web application

```sh
pnpm dev:web
```

Open the local URL printed by Next.js (normally `http://localhost:3000`).
Create a production build with `pnpm --filter @pla-ai/web build`.

## Run the Android application

```sh
pnpm dev:mobile
```

Use the Expo CLI to open the project on an Android emulator or device. You can
also run `pnpm --filter @pla-ai/mobile android` when an Android emulator is
available.

## Run the backend

Create `backend/.venv`, install `backend/requirements.txt` into it, and copy
`backend/.env.example` to `backend/.env`, then run:

```sh
pnpm dev:backend
```

The root backend start and test commands explicitly use `backend/.venv`, so
activating it is optional. Configure Supabase and apply the SQL migrations before testing real
authentication, document, or conversation access. See
[docs/authentication.md](docs/authentication.md) for auth setup and
[docs/document-ingestion.md](docs/document-ingestion.md) for private document
storage. The existing project already has the profile, document, and original
conversational migrations applied; apply only the forward corrective
`202612060003_harden_conversational_rag_security.sql` migration. Configure the
backend-only service-role key and an LLM provider as described in
[docs/conversational-rag.md](docs/conversational-rag.md). The retrieval
evaluation uses a synthetic multilingual dataset and loads the configured
embedding model. Task 07 adds optional PostgreSQL keyword retrieval with RRF,
metadata filters, configurable conversation-aware query reformulation, and
opt-in CPU cross-encoder reranking. Review and apply the new
`202612080001_hybrid_retrieval.sql` migration before enabling hybrid modes.

## Shared design tokens

Both applications import tokens from `@pla-ai/design-tokens`:

```ts
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
```

The package exports immutable token objects and corresponding key types from
`packages/design-tokens/src/index.ts`. To add a token, edit the relevant module
in `packages/design-tokens/src/` (or add a focused module), export it from
`src/index.ts`, and then import it in each consumer. Keep token values in this
package rather than defining duplicates in an app. Semantic colors are
success `#34D399`, warning `#FBBF24`, error `#F87171`, and information `#60A5FA`.

See [docs/architecture.md](docs/architecture.md) for workspace dependencies.
See [docs/design-system.md](docs/design-system.md) for component and icon usage.

## Root commands

- `pnpm lint`
- `pnpm typecheck`
- `pnpm format` (write formatting)
- `pnpm format:check`
- `pnpm test:backend` (with the backend virtual environment active)
