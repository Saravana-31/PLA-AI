# Initial architecture

PLA-AI is a pnpm workspace containing an Expo Android client, a Next.js web
client, a shared TypeScript design-token package, and a FastAPI backend. Both
clients have platform-appropriate application shells and Supabase email/password
authentication. User profile storage is backed by Supabase PostgreSQL with
Row Level Security. There is no RAG or AI product functionality.

## Workspace dependencies

```text
apps/mobile ──┐
              ├──> packages/design-tokens
apps/web ─────┘
apps/mobile ───────> Supabase Auth
apps/web ──────────> Supabase Auth (SSR cookies)
apps/{mobile,web} ─> FastAPI ─> Supabase PostgREST (user JWT)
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
design tokens. Feature pages marked Planned are presentation-only and do not
perform storage, account, chat, upload, or productivity operations.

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
service-role profile access.

The ordered database migration under
`infrastructure/database/migrations/` creates the user profile table, signup
trigger, updated timestamp trigger, and owner-only RLS policies. It must be
applied manually to each Supabase project. Local setup and verification steps
are in `docs/authentication.md`.

## Adding design tokens

Add new constants to the relevant file in
`packages/design-tokens/src/` (or create a focused token module), export its
values and types through `src/index.ts`, and consume the export from either app.
Keep each token value defined only once in the shared package.

Semantic color choices are success `#34D399` (green), warning `#FBBF24`
(amber), error `#F87171` (red), and information `#60A5FA` (blue). These distinct
hues are intended to remain recognizable against the dark surfaces.
