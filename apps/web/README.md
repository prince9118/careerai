# CareerPilot web

Next.js 16 (App Router, Cache Components) + Tailwind 4 + shadcn/ui (Base UI).

```bash
npm install
npm run dev            # http://localhost:3000, proxies /api to API_URL (default http://localhost:8000)
npm run api:types      # regenerate lib/api/schema.d.ts from the running API's OpenAPI spec
npm run lint && npm run typecheck && npm run format:check
npm run e2e            # Playwright; needs `docker compose up -d api mailpit`
```

Key files:

- `proxy.ts`: renews expired access tokens from the refresh cookie and redirects anonymous visitors. Optimistic only: the API is the security boundary.
- `lib/api/client.ts`: browser client (CSRF header, one shared refresh-and-retry on 401).
- `lib/api/server.ts`: Server Component client that forwards cookies; `getMe()` is deduplicated per request.
- `components/portal/`: portal shell. Session reads stream in behind `<Suspense>`, as Cache Components requires.
