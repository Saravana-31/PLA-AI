# Authentication and profiles

Task 04 adds Supabase email/password authentication to both clients, a
FastAPI API that validates Supabase access tokens, and per-user profile records.
Authentication and profile reads/writes require a real Supabase project; no
credentials or live project are included in this repository.

## 1. Create a Supabase project

Create a project in the Supabase dashboard and wait for its database and Auth
services to finish provisioning. Keep the database password and any secret or
service-role keys private. PLA-AI clients use only the publishable key.

## 2. Configure email authentication

In **Authentication → Providers → Email**, enable email/password sign-in and
choose whether users must confirm their email address. Configure email delivery
for your project before testing confirmation links.

Under **Authentication → URL Configuration**, set the local Site URL to
`http://localhost:3000` and add these Redirect URLs:

```text
http://localhost:3000/auth/callback
pla-ai://auth/callback
```

The mobile app already declares the `pla-ai` deep-link scheme. A development
build or installed Android app is needed to verify that native callback; Expo Go
may use a different redirect URL.

## 3. Copy project URL and publishable key

Copy the Project URL and the `sb_publishable_...` key from the project's API
settings. A legacy `anon` key can be used if the project does not yet expose a
publishable key. These keys are intended for client use and are not service-role
secrets.

Create local environment files from the placeholders:

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item apps\web\.env.example apps\web\.env.local
Copy-Item apps\mobile\.env.example apps\mobile\.env
```

Set the following values:

### Backend (`backend/.env`)

- `SUPABASE_URL`: project URL.
- `SUPABASE_PUBLISHABLE_KEY`: publishable (or legacy anon) key.
- `SUPABASE_SERVICE_ROLE_KEY`: legacy `service_role` JWT key, used only by the
  backend append RPC after applying the conversational security correction.
  Keep it only in `backend/.env` or the backend secret manager; never expose it
  to web/mobile configuration, client bundles, or logs.
- `SUPABASE_JWKS_URL`: project JWKS URL (`/auth/v1/.well-known/jwks.json`).
- `SUPABASE_JWT_ISSUER`: project issuer (`<project-url>/auth/v1`).
- `SUPABASE_JWT_AUDIENCE`: normally `authenticated`.
- `CORS_ALLOWED_ORIGINS`: comma-separated allowed development web origins.

For asymmetric signing algorithms (RS256, ES256, or EdDSA), the backend verifies
the JWT signature against the project's cached JWKS. Unknown key IDs trigger a
bounded refresh for key rotation. For legacy HS256 projects, the API asks the
project's Auth `/user` endpoint to validate the token; the backend does not need
or accept the JWT signing secret.

### Web (`apps/web/.env.local`)

- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`
- `API_BASE_URL`, normally `http://127.0.0.1:8000`

The Supabase URL and publishable key are public client configuration. The
backend URL is server-side only; no service-role key belongs in this file.

### Mobile (`apps/mobile/.env`)

- `EXPO_PUBLIC_SUPABASE_URL`
- `EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY`
- `EXPO_PUBLIC_API_BASE_URL`: use `http://10.0.2.2:8000` for the standard
  Android emulator. A physical phone needs a reachable development-machine LAN
  address.
- `EXPO_PUBLIC_AUTH_REDIRECT_URL`: `pla-ai://auth/callback`

Expo public variables are bundled into the application; include only public
configuration values. Restart Expo after changing environment variables.

## 4. Apply the database migration

The migration has **not** been applied to your Supabase project by this change.
In the Supabase dashboard, open **SQL Editor**, create a query, copy the contents
of this file into the query editor, and run it:

```text
infrastructure/database/migrations/202612050001_create_profiles.sql
```

The migration creates `public.profiles`, a trigger that creates a profile for
new Auth users, and an `updated_at` trigger. Missing or blank `display_name`
metadata becomes `NULL`; initial display names are trimmed and limited to 100
characters. The profile primary key is also its `auth.users` foreign key, so it
is the required unique index.

## 5. Verify profile creation and RLS

Register a test user through the web or Android client. With email confirmation
enabled, confirm the email first. In **Table Editor → profiles**, verify that a
row was created with the Auth user's UUID. Do not manually insert a profile.

In **Authentication → Policies** or the SQL Editor, inspect `public.profiles`:

- Row Level Security is enabled.
- Authenticated users can select only where `auth.uid() = id`.
- Authenticated users can update only where `auth.uid() = id`.
- Anonymous users have no grants.
- Authenticated users have no insert/delete grant and can update only
  `display_name` and `avatar_url`.

The FastAPI profile service forwards the verified user's original Bearer token
to Supabase PostgREST along with the publishable key. It never uses a service
role or trusts a profile ID from the caller. The service-role key is restricted
to conversation append persistence and is not part of profile authentication.

## 6. Run and test the API

From the repository root, create and activate a local backend environment:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
pnpm dev:backend
```

The API is available at `http://127.0.0.1:8000`; OpenAPI documentation is at
`http://127.0.0.1:8000/docs`. Public health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

After signing in, use a short-lived access token from the authenticated
application session to test:

```text
GET   /api/v1/auth/me
GET   /api/v1/auth/validate
GET   /api/v1/profile
PATCH /api/v1/profile  {"display_name":"Example","avatar_url":null}
```

Send `Authorization: Bearer <access-token>`. Never paste a real token into
source control, shared logs, issue reports, or screenshots. `/api/v1/auth/me`
and `/api/v1/auth/validate` return the identity from a verified token; they do
not accept an identity from a request body.

## 7. Manually test web authentication

Start the backend and web app after setting the local environment files:

```powershell
pnpm dev:backend
pnpm dev:web
```

Visit `http://localhost:3000/register`, register an email/password account, and
follow the confirmation link if confirmation is enabled. Then sign in at
`/login`, verify that the application routes require a session, open `/profile`,
update the display name or avatar URL, and use **Sign out** in the profile menu.
The profile page calls a same-origin Next.js route; that server route retrieves
the current Supabase user and forwards the session token to FastAPI.

## 8. Manually test Android authentication

With the environment file configured and the backend reachable from the
emulator/device, run:

```powershell
pnpm dev:mobile
```

Open the app in an Android development build. Register, confirm the email if
required, and verify that the `pla-ai://auth/callback` link opens the app. Sign
in, navigate the existing bottom tabs, open Profile, update the profile, close
and reopen the app to verify SecureStore session restoration, then sign out.

## Verification scope

Automated tests mock signing keys and external Supabase calls. They verify
health, JWT validation/rejection, profile field validation, and identity-derived
ownership, but do not validate real Supabase credentials, email delivery,
redirect allowlists, migration application, or device-specific secure storage.
