# PLA-AI

PLA-AI (Personal Life Intelligence Assistant) is a personal intelligence
platform. This repository contains a pnpm monorepo, shared design tokens, platform-specific
UI component libraries, and responsive Android and web application shells.
Backend and product capabilities remain out of scope.

## Technology stack

- pnpm workspaces
- React Native, Expo, Expo Router, and TypeScript for Android
- Next.js App Router, React, TypeScript, and Tailwind CSS for web
- `@pla-ai/design-tokens` for shared TypeScript design values
- ESLint and Prettier

## Repository structure

```text
apps/
  mobile/                 Expo Android app, navigation, UI components, and playgrounds
  web/                    Next.js app shell, routes, UI components, and playgrounds
packages/
  design-tokens/          Shared colors, typography, spacing, and radius
docs/
  architecture.md         Workspace and application-shell architecture
  design-system.md        Component and icon usage guidance
```

## Application routes

Both apps provide Home, Assistant, Memory, Documents, Productivity, Settings,
and Profile navigation. Assistant, Memory, Documents, and Productivity are
clearly marked as planned features; no backend, account, storage, or AI behavior
is implemented. The existing component showcase remains at `/design-system`,
and the original token preview is available at `/design-foundation`.

- Android: four Expo Router bottom tabs; Productivity, Settings, and Profile
  are available from the profile menu.
- Web: responsive sidebar, collapsible desktop navigation, mobile navigation
  drawer, and profile menu.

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
