# Frontend

SvelteKit + adapter-static. Landing pages prerendered (SSG), other functional pages (dashboard) routes client-rendered (SPA). 
SSR like Next.js, Nuxt etc, is not needed for my usecase, as far I'm concerned.

## Why Svelte

Well, it seems better overall, from what i researched,

- One framework covers both SSG landing + SPA dashboard. (If not, alternative is split, like Astro / Vite + React)
- Compiles away at build time, no virtual DOM runtime shipped to the browser, smaller bundles than React for the same UI.
- `adapter-static` output is plain static files, no Node server in prod, same CF Pages deploy as everything else here.
- Templates are quite closer to plain HTML/JS than JSX, less framework-specific syntax to hold as a backend dev.
- Also, should i mention? Svelte is Vite-based, which act as both dev server and build tool, it sounds good. 

## Client generation (OpenAPI → TS)

FastAPI serves the full API schema at `/openapi.json`, every route/schema, all generated from your Pydantic models.

[hey-api](https://heyapi.dev) (`@hey-api/openapi-ts`) reads that spec and generates plain typed SDK functions, instead of hand-writing one. 
Plus optional Zod plugin if you want runtime validation at the API boundary later. Config lives in `openapi-ts.config.ts`;
`src/lib/api/client.ts` sets the generated client's singleton once at startup (base URL, cookie credentials, throw-on-error),
and every generated call reuses it.

```bash
npm run generate:api   # regenerate after backend schema changes
```

Runs automatically via `predev`/`prebuild`. Output lands in `src/lib/api/generated/` (gitignored tho), never hand-edited, always regenerated from the current live schema. When any backend schema (pydantic model) changes -> rerun -> TS compiler flags every frontend call site that broke.

## Dev

```bash
cp .env.example .env   # set VITE_API_URL / OPENAPI_URL
npm install
npm run dev
```

`predev` regenerates the API client before the dev server starts, pointed at `OPENAPI_URL`.

## Build

```bash
npm run build
```

Static output goes to `build/`. `prebuild` regenerates the client first, same as dev, pointed at live `OPENAPI_URL` at prod,
so the build always matches whatever schema is currently live on the backend.

Deploy `build/` via Cloudflare Pages (build command `npm run build`, output dir `build`).

## Marking routes

Per-route, in `+page.ts` / `+layout.ts`:

```ts
// landing/marketing pages - prerendered at build time
export const prerender = true;
```

```ts
// dashboard/functional routes - client-only, behaves like a normal SPA, gated by session cookie
export const ssr = false;
export const prerender = false;
```

