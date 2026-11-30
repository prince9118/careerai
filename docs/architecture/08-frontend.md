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

### Matches, shortlist and resume review

Adapted, with the author's permission, from anand9125/elip.yc:

- **Matches** (`components/matching/matches-view.tsx`): Matches / Set aside tabs, fit filters (Strong fit, Fit, Stretch), and cards that open to three columns: why it fits, what might be missing, and what to check before applying. Every point cites its evidence ("From your profile: …", "From the job posting: …"). The Set aside tab groups jobs by the dealbreaker they broke.
- **Shortlist** (`app/company/jobs/[id]/top-matches.tsx`): anonymised candidate cards with why they fit, what to check, and why the role might appeal to them.
- **Resume review** (`components/ai/change-review.tsx`): each proposed edit as before → after with a word-level diff, Accept or Reject per change, and "Approve and apply" to write the accepted ones to the profile.

### AI in the UI

AI is always something the user **asks for**: a button such as "Explain in plain words", "Draft a cover letter", "Tailor my resume", "Draft with AI", "Summarise", "Interview questions", or "AI re-rank". Results appear inline and are editable, and `ProviderNote` labels each one as written by AI or as a template. Candidates are told that allowing AI processing in Settings gets them the AI version. The re-rank toggles are links (`?rank=ai`), so the server renders them and the state is shareable.

## Next.js 16 specifics worth knowing

- **`<Activity>` keeps hidden routes mounted** during client navigation. Form fields use `useId()` for unique ids, and E2E locators filter with `{ visible: true }` where two instances of a page can exist.
- `usePathname()` and other dynamic reads sit inside `<Suspense>` on dynamic routes, as `cacheComponents` requires.
- `PageProps<"/route/[id]">` types come from `next typegen`, which `npm run typecheck` runs first.

## Design system

A monochrome system adapted, with the author's permission, from [anand9125/elip.yc](https://github.com/anand9125/elip.yc). All decisions are tokens in `app/globals.css`, so components never hard-code colours.

| Element | Choice |
|---|---|
| Colour | Black and white. Hierarchy comes from weight, size and greys; the only hues are red and green, where the app must signal an error or a success. The older accent tokens (`--brand`, `--brand-soft`) map to ink and a grey fill |
| Type | **Geist** for UI text and **Fraunces** (soft display serif with true italics) for headings, both self-hosted by `next/font`. The logo is the lowercase wordmark "careerpilot." in Fraunces, or a black "c." tile when compact |
| Shape | Pill buttons that press in, 24 px cards with one hairline border, round badges |
| Shell | Grey sidebar (collapses to icons, remembered per device) beside the work in a white, bordered panel. Phones get a top bar and a bottom tab bar with the five main sections; the rest sit in the account menu |
| Motion | One authored moment per page (the landing diagram draws in; app pages fade up once). All motion is disabled under `prefers-reduced-motion` |
| Dark mode | Light by default; a sun/moon toggle switches to dark and remembers the choice |

## Accessibility

Semantic landmarks and headings, labelled form controls, `aria-live` regions for AI results, keyboard-reachable dialogs (Base UI), and a visible amber focus ring. The analytics chart uses one validated series colour in each theme and always has a table alternative.

`scripts/screens.mjs` takes light and dark screenshots of the key screens against a running stack with demo data (`node scripts/screens.mjs <outDir>`), for visual review.
