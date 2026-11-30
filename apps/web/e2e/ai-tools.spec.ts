import { expect, test, type APIRequestContext } from "@playwright/test";

import { register, uniqueEmail } from "./helpers";

async function apiCall(
  request: APIRequestContext,
  method: "POST" | "PUT" | "PATCH",
  url: string,
  data: unknown,
) {
  const csrf = (await request.storageState()).cookies.find((c) => c.name === "cp_csrf")?.value ?? "";
  const res = await request.fetch(url, { method, data, headers: { "X-CSRF-Token": csrf } });
  expect(res.ok(), `${method} ${url}: ${res.status()} ${await res.text()}`).toBeTruthy();
  return res.json().catch(() => null);
}

// Runs against whatever provider the stack has. In CI there is no API key, so every feature
// must work end to end on its offline (template) version.
test("AI writing tools: explanation, cover letter, tailoring, note draft, recruiter brief and questions", async ({
  page,
  browser,
}) => {
  const stamp = Date.now();
  const title = `Platform Engineer ${stamp}`;

  await register(page, { type: "company", name: "Riley Recruits", email: uniqueEmail("ai-admin") });
  await page.getByLabel("Company name").fill(`Toolco ${stamp}`);
  await page.getByRole("button", { name: "Create company" }).click();
  await expect(page).toHaveURL(/\/company\/dashboard/);
  const job = await apiCall(page.request, "POST", "/api/v1/company/jobs", {
    title,
    work_mode: "remote",
    description_md: "Run our Python services and PostgreSQL databases on Kubernetes.",
  });
  await apiCall(page.request, "PUT", `/api/v1/company/jobs/${job.id}/requirements`, {
    skills: [{ name: "Python" }, { name: "PostgreSQL" }, { name: "Kubernetes", importance: "preferred" }],
  });
  await apiCall(page.request, "POST", `/api/v1/company/jobs/${job.id}/publish`, {});

  const ctx = await browser.newContext();
  const cand = await ctx.newPage();
  await register(cand, { type: "candidate", name: "Sam Writer", email: uniqueEmail("ai-tools-cand") });
  await expect(cand).toHaveURL(/\/candidate\/dashboard/);
  await apiCall(cand.request, "POST", "/api/v1/candidates/me/experiences", {
    title: "Backend Engineer",
    company_name: "Previous Co",
    start_date: "2019-01-01",
    is_current: true,
  });
  await apiCall(cand.request, "PUT", "/api/v1/candidates/me/skills", [
    { name: "Python", years: 6 },
    { name: "PostgreSQL", years: 4 },
  ]);

  // Candidate: plain-language explanation, cover letter, resume tailoring
  await cand.goto(`/candidate/jobs/${job.id}`);
  await cand.getByRole("button", { name: "Explain in plain words" }).click();
  await expect(cand.getByText(new RegExp(`match for ${title}`))).toBeVisible();

  await cand.getByRole("button", { name: "Draft a cover letter" }).click();
  const letter = cand.getByRole("region", { name: "Cover letter draft" });
  await expect(letter.getByText(/Dear hiring team/)).toBeVisible();
  await expect(letter.getByText(/Sam/).first()).toBeVisible();

  await cand.getByRole("button", { name: "Tailor my resume" }).click();
  const tips = cand.getByRole("region", { name: "Resume suggestions" });
  await expect(tips.getByText("Kubernetes")).toBeVisible(); // listed as a gap
  await expect(tips.getByText("Python", { exact: true })).toBeVisible(); // lead with

  // Before/after review: accept the headline edit and apply it to the profile
  const review = cand.getByRole("region", { name: "Review each change" });
  await expect(review.getByText("1. Headline")).toBeVisible();
  await review.getByRole("button", { name: "Accept", exact: true }).first().click();
  await review.getByRole("button", { name: "Approve and apply" }).click();
  await expect(cand.getByText(/Applied 1 change to your profile/)).toBeVisible();

  // Apply with an AI-drafted note
  await cand.getByRole("button", { name: "Apply now" }).click();
  await cand.getByRole("button", { name: "Draft with AI" }).click();
  await expect(cand.getByLabel("Note to the hiring team (optional)")).toHaveValue(new RegExp(title));
  await cand.getByRole("button", { name: "Send application" }).click();
  await expect(cand.getByText("You applied to this job.")).toBeVisible();

  // Recruiter: summary and interview questions on the application
  await page.goto("/company/applications");
  await page.getByRole("link", { name: "Sam Writer" }).click();
  await expect(page.getByRole("heading", { name: "Sam Writer" })).toBeVisible();
  await page.getByRole("button", { name: "Summarise" }).click();
  const summary = page.getByRole("region", { name: "Application summary" });
  await expect(summary.getByText(/years of experience/)).toBeVisible();
  await page.getByRole("button", { name: "Interview questions" }).click();
  const questions = page.getByRole("region", { name: "Interview questions" });
  await expect(questions.getByText(/This role uses Kubernetes/)).toBeVisible();
  await ctx.close();
});
