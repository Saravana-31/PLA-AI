# Initial architecture

PLA-AI is a pnpm workspace containing a minimal Expo Android client, a minimal
Next.js web client, and a shared TypeScript design-token package. This milestone
contains no backend, persistence, authentication, or AI features.

## Workspace dependencies

```text
apps/mobile ──┐
              ├──> packages/design-tokens
apps/web ─────┘
```

Both apps declare `@pla-ai/design-tokens` as a `workspace:*` dependency and
consume the package's TypeScript entry point. Expo Metro resolves the workspace
package source, while Next.js transpiles it through `transpilePackages`.

The mobile app uses Expo Router and React Native. The web app uses the Next.js
App Router and Tailwind CSS. TypeScript strictness is shared through the root
`tsconfig.base.json`; application configs add framework-specific settings.

## Adding design tokens

Add new constants to the relevant file in
`packages/design-tokens/src/` (or create a focused token module), export its
values and types through `src/index.ts`, and consume the export from either app.
Keep each token value defined only once in the shared package.

Semantic color choices are success `#34D399` (green), warning `#FBBF24`
(amber), error `#F87171` (red), and information `#60A5FA` (blue). These distinct
hues are intended to remain recognizable against the dark surfaces.
