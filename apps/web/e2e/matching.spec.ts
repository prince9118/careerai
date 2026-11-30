import { expect, test, type APIRequestContext } from "@playwright/test";

import { register, uniqueEmail } from "./helpers";

/** API calls from the browser context so cookies + CSRF behave as in the app. */
async function apiCall(
  request: APIRequestContext,
  method: "POST" | "PUT" | "PATCH",
  url: string,
  data: unknown,
) {
  const state = await request.storageState();
  const csrf = state.cookies.find((c) => c.name === "cp_csrf")?.value ?? "";
  const res = await request.fetch(url, { method, data, headers: { "X-CSRF-Token": csrf } });
  expect(res.ok(), `${method} ${url}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return res.json().catch(() => null);
}

test("two-way matching: candidate sees an explained recommendation, recruiter sees the anonymous candidate", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const jobTitle = `Senior Python Engineer ${stamp}`;

  // --- Company with a published job
  await register(page, { type: "company", name: "Quinn Admin", email: uniqueEmail("match-admin") });
  await page.getByLabel("Company name").fill(`Matchco ${stamp}`);
  await page.getByRole("button", { name: "Create company" }).click();
  await expect(page).toHaveURL(/\/company\/dashboard/);
  const job = await apiCall(page.request, "POST", "/api/v1/company/jobs", {
    title: jobTitle,
    work_mode: "remote",
    seniority: "senior",
    min_years: 4,
    max_years: 10,
    description_md: "Build reliable Python services and PostgreSQL data models for our platform team.",
  });
  await apiCall(page.request, "PUT", `/api/v1/company/jobs/${job.id}/requirements`, {
    skills: [
      { name: "Python", min_years: 3 },
      { name: "PostgreSQL" },
      { name: "Kubernetes", importance: "preferred" },
    ],
  });
  await apiCall(page.request, "POST", `/api/v1/company/jobs/${job.id}/publish`, {});

  // --- Discoverable candidate with a matching profile
  const ctx = await browser.newContext();
  const cand = await ctx.newPage();
  await register(cand, { type: "candidate", name: "Taylor Hidden", email: uniqueEmail("match-cand") });
  await expect(cand).toHaveURL(/\/candidate\/dashboard/);
  await apiCall(cand.request, "PATCH", "/api/v1/candidates/me/profile", {
    headline: "Python backend engineer",
    seniority: "senior",
    location_country: "US",
  });
  await apiCall(cand.request, "POST", "/api/v1/candidates/me/experiences", {
    title: "Senior Python Engineer",
    company_name: "Undisclosed Corp",
    start_date: "2018-01-01",
    is_current: true,
  });
  await apiCall(cand.request, "PUT", "/api/v1/candidates/me/skills", [
    { name: "Python", years: 7 },
    { name: "PostgreSQL", years: 5 },
  ]);
  await apiCall(cand.request, "PUT", "/api/v1/candidates/me/preferences", { work_modes: ["remote"] });
  await apiCall(cand.request, "PUT", "/api/v1/candidates/me/privacy", {
    visibility: "discoverable",
    job_search_status: "active",
    discoverability_consent: true,
  });

  // Candidate: the match opens to show why it fits and what might be missing, with evidence
  await cand.goto("/candidate/recommendations");
  const card = cand
    .getByRole("list", { name: "Matches" })
    .getByRole("listitem")
    .filter({ hasText: jobTitle });
  await expect(card).toBeVisible();
  const toggle = card.getByRole("button", { name: new RegExp(jobTitle) });
  if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
  await expect(card.getByText("You list Python, which the role asks for.")).toBeVisible();
  await expect(card.getByText("“Python, 7 yrs”", { exact: false })).toBeVisible();
  await expect(card.getByText("Kubernetes is a nice-to-have that your profile doesn't list.")).toBeVisible();
  await card.getByRole("button", { name: "Show score breakdown" }).click();
  await expect(card.getByText("Skills ×0.25")).toBeVisible();
  await expect(cand.getByRole("heading", { name: "Skills to grow" })).toBeVisible();

  // Recruiter: ranked, anonymised candidate for the job
  await page.goto(`/company/jobs/${job.id}`);
  await expect(page.getByText("Top matching candidates")).toBeVisible();
  await page.getByRole("link", { name: "See all" }).click();
  await expect(page).toHaveURL(/\/company\/talent\?job=/);
  const talent = page.getByRole("link", { name: "Senior Python Engineer", exact: true }).first();
  await expect(talent).toBeVisible();
  await talent.click();
  await expect(page.getByRole("heading", { name: "Senior Python Engineer" })).toBeVisible();
  await expect(page.getByText(/stay hidden until this candidate applies/)).toBeVisible();
  await expect(page.getByText("Fit", { exact: false }).first()).toBeVisible();
  await expect(page.getByText("Taylor Hidden")).toHaveCount(0);
  await expect(page.getByText("Undisclosed Corp")).toHaveCount(0);

  // Free-text talent search finds them too
  await page.goto("/company/talent?skills=python,postgres");
  await expect(page.getByRole("link", { name: "Senior Python Engineer", exact: true }).first()).toBeVisible();
  await ctx.close();
});
