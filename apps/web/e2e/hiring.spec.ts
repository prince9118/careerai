import { expect, test, type APIRequestContext } from "@playwright/test";

import { register, SAMPLE_RESUME, textPdf, uniqueEmail } from "./helpers";

async function call(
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

test("apply → pipeline → interview → offer, with notifications and analytics", async ({ page, browser }) => {
  const stamp = Date.now();
  const title = `Data Engineer ${stamp}`;

  // Company + published job
  await register(page, { type: "company", name: "Hana Hiring", email: uniqueEmail("hire-admin") });
  await page.getByLabel("Company name").fill(`Hireco ${stamp}`);
  await page.getByRole("button", { name: "Create company" }).click();
  await expect(page).toHaveURL(/\/company\/dashboard/);
  const job = await call(page.request, "POST", "/api/v1/company/jobs", {
    title,
    work_mode: "remote",
    description_md: "Own our Apache Spark and Airflow pipelines; strong Python and SQL required.",
  });
  await call(page.request, "PUT", `/api/v1/company/jobs/${job.id}/requirements`, {
    skills: [{ name: "Python" }, { name: "SQL" }, { name: "Apache Spark", importance: "preferred" }],
  });
  await call(page.request, "POST", `/api/v1/company/jobs/${job.id}/publish`, {});

  // Candidate applies from the job page
  const ctx = await browser.newContext();
  const cand = await ctx.newPage();
  await register(cand, { type: "candidate", name: "Avery Chen", email: uniqueEmail("hire-cand") });
  await expect(cand).toHaveURL(/\/candidate\/dashboard/);
  await cand.getByRole("link", { name: "Resume", exact: true }).click();
  await expect(cand.getByText("Get more accurate resume import")).toBeVisible();
  await cand
    .getByLabel("Choose resume file")
    .setInputFiles({ name: "avery.pdf", mimeType: "application/pdf", buffer: textPdf(SAMPLE_RESUME) });
  await expect(cand.getByText("avery.pdf uploaded")).toBeVisible();
  await cand.goto(`/candidate/jobs/${job.id}`);
  await cand.getByRole("button", { name: "Apply now" }).click();
  await expect(cand.getByText(/Applying shares your full profile/)).toBeVisible();
  await cand.getByLabel("Note to the hiring team (optional)").fill("Excited about your data platform!");
  await cand.getByRole("button", { name: "Send application" }).click();
  await expect(cand.getByText(`Application sent to Hireco ${stamp}`)).toBeVisible();
  await expect(cand.getByText("You applied to this job.")).toBeVisible();

  // Recruiter: notification, list, detail with full profile and resume
  await page.goto("/company/applications");
  await page.getByRole("button", { name: /Notifications, 1 unread/ }).click();
  await expect(page.getByText(`Avery Chen applied to ${title}`)).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("link", { name: "Avery Chen" }).click();
  await expect(page.getByRole("heading", { name: "Avery Chen" })).toBeVisible();
  await expect(page.getByText("Excited about your data platform!")).toBeVisible();
  await expect(page.getByRole("link", { name: /avery\.pdf/ })).toBeVisible();

  await page.getByRole("button", { name: "Move to Shortlisted" }).click();
  await expect(page.getByText("Moved to Shortlisted")).toBeVisible();
  await page.getByRole("button", { name: "Schedule" }).click();
  await page.getByLabel("When").fill("2030-06-01T15:00");
  await page.getByLabel("Location or link").fill("https://meet.example.com/abc");
  await page.getByRole("button", { name: "Schedule interview" }).click();
  await expect(page.getByText("Interview scheduled. The candidate has been notified.")).toBeVisible();
  // The candidate sees the upcoming interview (it leaves the list once it has an outcome)
  await cand.goto("/candidate/applications");
  await expect(
    cand
      .getByRole("listitem")
      .filter({ hasText: title })
      .getByText(/technical interview/i),
  ).toBeVisible();
  await expect(
    page.getByText("Interviewing", { exact: true }).filter({ visible: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Passed", exact: true }).click();
  await page.getByLabel("New note").fill("Strong SQL; hire signal.");
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(page.getByText("Strong SQL; hire signal.")).toBeVisible();
  await page.getByRole("button", { name: "Move to Offer" }).click();
  await expect(page.getByText("Moved to Offer")).toBeVisible();

  // Candidate sees progress and the interview, never the note
  await cand.goto("/candidate/applications");
  const card = cand.getByRole("listitem").filter({ hasText: title });
  await expect(card.getByText("Offer", { exact: true }).first()).toBeVisible();
  await expect(cand.getByText("Strong SQL; hire signal.")).toHaveCount(0);
  await cand.getByRole("button", { name: /Notifications/ }).click();
  await expect(cand.getByText(`Interview scheduled for ${title}`)).toBeVisible();

  // Analytics reflect the pipeline
  await page.goto(`/company/analytics?job=${job.id}`);
  await expect(page.getByRole("heading", { name: "Hiring analytics" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Applications reaching each stage" })).toBeAttached();
  await ctx.close();
});
