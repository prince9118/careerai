# 8. Frontend

[← Architecture index](README.md)

`apps/web` is one Next.js 16.4 App Router application (React 19, TypeScript, Tailwind 4, shadcn/ui on Base UI). It serves the landing page, the auth pages and both portals.

## Configuration

`next.config.ts`:

- `output: "standalone"`, for a small Docker image.
- `cacheComponents: true`: dynamic data must be read inside `<Suspense>`, so session-dependent parts of each page stream in, while the static shell renders immediately.
- `rewrites()`: `/api/*` → `API_URL` (FastAPI). The browser only ever talks to the web origin, so auth cookies are first-party.

## Routing and access

| Layer | Where | Does |
|---|---|---|
| `proxy.ts` | Next.js 16 "proxy" (formerly middleware) | If the access cookie is missing but a refresh cookie exists, calls `/auth/refresh` and forwards the new cookies **before** rendering. If the refresh fails, clears cookies. Sends visitors with no session on a protected route to `/login?next=…` |
| `PortalGate` | `components/portal/portal-gate.tsx`, in each portal layout | Server-side check of `/auth/me`: candidates only in `/candidate/*`; company members with a company only in `/company/*`; others are redirected to their own portal or onboarding |
| `safe-redirect.ts` | Login and onboarding | Only same-site relative `next=` targets are followed |

The API is the security boundary. These layers only route people to the right place.

### Routes

| Public and auth | Candidate portal | Company portal |
|---|---|---|
| `/` landing | `/candidate/dashboard` | `/company/dashboard` |
| `/login`, `/register` | `/candidate/profile` | `/company/jobs`, `/company/jobs/new`, `/company/jobs/[id]` |
| `/onboarding` | `/candidate/resume` | `/company/talent` |
| `/verify-email`, `/forgot-password`, `/reset-password` | `/candidate/jobs`, `/candidate/jobs/[id]` | `/company/candidates/[id]` |
| `/invite/[token]` | `/candidate/recommendations` | `/company/applications`, `/company/applications/[id]` |
| | `/candidate/applications` | `/company/analytics` |
| | `/candidate/assistant` | `/company/assistant` |
| | `/candidate/settings` | `/company/profile`, `/company/settings` |

## App shell

Both portals share `PortalShell`: a quiet sidebar on the page tone (logo, icon navigation with a white active pill, and a user card holding the account menu and theme toggle), beside the work in a lighter, rounded panel. The panel's top bar carries a context chip (the candidate's search or the company), notifications and one primary action ("Browse jobs" or "Post a job"). Below `lg` the sidebar folds into a menu button in the top bar, so navigation works on phones.

**Dashboards** follow one pattern in both portals: a one-line status, then a **Needs you** list of the things to act on, then context.
- **Candidates:** the list holds upcoming interviews, email verification, a missing resume, unfinished profile items and a private profile. Context is the top three picks with their match, applications by status, and saved jobs.
- **Recruiters:** the list holds new applications to review, upcoming interviews, drafts to publish and inviting the team. Context is the pipeline by stage and open jobs with applicant counts.

## Data fetching

- **Server Components** fetch through `serverApi()` (`lib/api/server.ts`). It forwards the visitor's cookies, and also echoes the CSRF cookie as `X-CSRF-Token`, because some reads are POSTs (talent search).
- **Client Components** use `api` (`lib/api/client.ts`). It runs in the browser on the same origin and adds `X-CSRF-Token` from the cookie to every unsafe request. If the access token expires mid-session, a `401` triggers a single shared `/auth/refresh`, which concurrent requests wait on, and then the request is retried once.
- **Mutations** go through `useAction()` (`lib/use-action.ts`): a pending flag, a toast with the server's `detail` on error, then `router.refresh()` so Server Components re-render with fresh data. The design draft planned TanStack Query; refresh-after-mutation turned out to be enough.
- **Polling** is used where work is asynchronous: the resume page polls until parsing finishes.
- **Streaming chat:** `components/assistant/chat.tsx` reads the SSE stream with `fetch` and renders `tool.completed` cards and `action.proposed` confirmation cards.

## Typed API contract

`npm run api:types` runs `openapi-typescript` against the running API's `/api/v1/openapi.json` and writes `lib/api/schema.d.ts`. Both clients are `openapi-fetch` instances typed with it. Paths, parameters, bodies and responses are all type-checked, so a backend contract change becomes a frontend compile error. `lib/api/types.ts` re-exports common schema types and holds `problemMessage()`.

## Components

| Folder | Contents |
|---|---|
| `components/ui/` | shadcn/ui primitives (Base UI): button, card, dialog, dropdown, input, select, table, tabs… |
| `components/portal/` | Shell, navigation, account menu, `PortalGate` |
| `components/jobs/` | Job card, metadata, save button |
| `components/matching/` | Match badge, explanation with score breakdown, talent card |
| `components/applications/` | Stage badges, labels, rejection reasons |
| `components/assistant/` | Chat with streaming, tool cards and confirmation cards |
| `components/ai/` | AI widgets: `AiExplanation`, `WritingTools`, `ApplicationAiCard`, note and outreach draft hooks, `ProviderNote` |
| `components/charts/` | Single-series bar chart with a table view (analytics) |
| `components/notifications-bell.tsx` | Unread count and dropdown |

### AI in the UI

AI is always something the user **asks for**: a button such as "Explain in plain words", "Draft a cover letter", "Tailor my resume", "Draft with AI", "Summarise", "Interview questions", or "AI re-rank". Results appear inline and are editable, and `ProviderNote` labels each one as written by AI or as a template. Candidates are told that allowing AI processing in Settings gets them the AI version. The re-rank toggles are links (`?rank=ai`), so the server renders them and the state is shareable.

## Next.js 16 specifics worth knowing

- **`<Activity>` keeps hidden routes mounted** during client navigation. Form fields use `useId()` for unique ids, and E2E locators filter with `{ visible: true }` where two instances of a page can exist.
- `usePathname()` and other dynamic reads sit inside `<Suspense>` on dynamic routes, as `cacheComponents` requires.
- `PageProps<"/route/[id]">` types come from `next typegen`, which `npm run typecheck` runs first.

## Design system

An editorial, warm look: calm surfaces, a serif voice for headings, and one amber accent. All design decisions are tokens in `app/globals.css`, so components never hard-code colours.

| Element | Choice |
|---|---|
| Type | **Newsreader** (an editorial serif with true italics) for headings and **Geist** for UI text, both variable fonts self-hosted by `next/font`. Geist Mono for code. An `<em>` inside a heading renders as an amber italic ("Matched *both* ways") |
| Colour | Warm cream page (`--background`), lighter cream cards, ink-brown text and primary buttons, and an amber brand (`--brand`, `--brand-soft`). Amber is a fill, glow and focus colour; accent text uses `--brand-ink`, which passes contrast |
| Elevation | Declared once: cards use a hairline border only (no border-plus-shadow "ghost card"); primary buttons carry a soft, offset amber shadow |
| Shape and rhythm | 12 px base radius, 16 px cards, hairline dividers between rows, generous whitespace, pill navigation with a quiet card-coloured active state |
| Motion | One authored moment per page: the landing diagram draws in, and app pages fade up once on entry. Beyond that, only a small hover lift on buttons and clickable cards, shimmer skeletons and growing progress bars. All motion is disabled under `prefers-reduced-motion` |
| Dark mode | **Light by default.** A sun/moon toggle (sidebar, landing and auth pages) switches to dark and remembers the choice in `localStorage`; a tiny inline script restores it before first paint, so there is no flash. Surfaces become warm charcoal and the amber stays |

The landing page follows the same language. A clean split hero puts a one-line serif headline, a short paragraph and one primary action beside an exact diagram of the product's mechanism: a profile's skills and a role's requirements, with matched pairs drawing in, the gap marked and the verdict in words. It's pure geometry, labelled as an illustrative example, and it's the page's one motion moment. Below come a three-step sequence on hairline rules, divider-row principles, an FAQ accordion and a closing call to action. There are no section numbers, eyebrow labels, card grids or decorative illustration.

## Accessibility

Semantic landmarks and headings, labelled form controls, `aria-live` regions for AI results, keyboard-reachable dialogs (Base UI), and a visible amber focus ring. The analytics chart uses one validated series colour in each theme and always has a table alternative.

`scripts/screens.mjs` takes light and dark screenshots of the key screens against a running stack with demo data (`node scripts/screens.mjs <outDir>`), for visual review.
