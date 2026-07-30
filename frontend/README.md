# Frontend

SvelteKit + `adapter-node`. Landing pages prerendered (SSG), dashboard routes client-rendered (SPA), and SSR available per-route as an escape hatch when you need it — without touching the framework.

## Why Svelte

- One framework covers both SSG landing + SPA dashboard
- Compiles away at build time, no virtual DOM runtime in the browser, smaller bundles than React for the same UI
- Templates are closer to plain HTML/JS than JSX, less framework-specific syntax to hold as a backend dev
- Vite-based, both dev server and build tool

## Why adapter-node

Static output is enough for pure SSG + SPA, but it locks us out of SSR entirely, even for one route.
We already run a VPS with Docker + Caddy for the api, so hosting the frontend as another container isn't a big deal, i thought.
`adapter-node` keeps `prerender` and `ssr = false` working exactly as before per-route, but leaves SSR available as an option the moment something actually needs it (e.g. a public shared/user page with SEO), no adapter swap or re-architecture required later.

Trade-off: we lose Cloudflare Pages' free CDN + zero-config auto-deploy for the frontend, meh... we'll keep it minimal: one deploy story instead of two.

## Client generation (OpenAPI → TS)

[hey-api](https://heyapi.dev) (`@hey-api/openapi-ts`) reads `openapi.json` at the repo root and generates typed SDK functions. Config lives in `openapi-ts.config.ts`; `src/lib/api/client.ts` sets the base URL, cookie credentials, and throw-on-error once at startup.

The generated output (`src/lib/api/generated/`) is gitignored and always regenerated from `openapi.json` at dev/build time. `openapi.json` itself is committed, schema changes are visible in PRs too.

When the backend schema changes, `openapi.json` is re-exported and committed (see [backend/README.md](../backend/README.md#schema-export)). The frontend client then regenerates automatically on the next `pnpm run dev` or `pnpm run build` via `predev`/`prebuild`.

```bash
pnpm run generate:api   # regenerate manually if needed
```

## Dev

```bash
cp .env.example .env
pnpm install
pnpm run dev
```

Dev server at `http://localhost:5173`. `predev` regenerates the API client before the dev server starts.

## Build

```bash
pnpm run build
```

`prebuild` regenerates the client first. Output goes to `build/`, run with `node build`.

## Marking routes

Per-route, in `+page.ts` / `+layout.ts`:

```ts
// landing/marketing pages — prerendered at build time
export const prerender = true;
```

```ts
// dashboard/functional routes — client-only SPA, gated by session cookie
export const ssr = false;
export const prerender = false;
```

```ts
// public pages needing SSR (e.g. shared links, public profiles)
// just remove the above exports, as SvelteKit defaults to SSR, adapter-node handles it
```
