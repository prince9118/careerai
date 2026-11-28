import { expect, test } from "@playwright/test";

import { register, SAMPLE_RESUME, textPdf, uniqueEmail } from "./helpers";

test("candidate imports a parsed resume into their profile", async ({ page }) => {
  await register(page, { type: "candidate", name: "Avery Chen", email: uniqueEmail("ai-cand") });
  await page.getByRole("link", { name: "Resume", exact: true }).click();
  await expect(page.getByText("Get more accurate resume import")).toBeVisible();

  await page.getByLabel("Choose resume file").setInputFiles({
    name: "avery-chen.pdf",
    mimeType: "application/pdf",
    buffer: textPdf(SAMPLE_RESUME),
  });
  // Parsed by the Celery worker; the page polls until it is ready.
  const review = page.getByRole("button", { name: "Review & import" });
  await expect(review).toBeVisible({ timeout: 20_000 });
  await review.click();

  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Hooli")).toBeVisible();
  await expect(dialog.getByText("Stanford University")).toBeVisible();
  await expect(dialog.getByText("Apache Airflow")).toBeVisible();
  await dialog.getByRole("button", { name: "Import to profile" }).click();
  await expect(page.getByText(/Imported 2 roles, 1 education entries and \d+ skills/)).toBeVisible();

  await page.getByRole("link", { name: "Profile", exact: true }).click();
  await expect(page.getByLabel("Headline")).toHaveValue("Senior Data Engineer");
  await expect(page.getByText("Pied Piper").filter({ visible: true })).toBeVisible();
  await expect(page.getByText("From resume").filter({ visible: true }).first()).toBeVisible();
});

test("recruiter drafts a job description with AI and accepts suggested requirements", async ({ page }) => {
  await register(page, { type: "company", name: "Sam Recruiter", email: uniqueEmail("ai-admin") });
  await page.getByLabel("Company name").fill(`Vandelay ${Date.now()}`);
  await page.getByRole("button", { name: "Create company" }).click();
  await expect(page).toHaveURL(/\/company\/dashboard/);

  await page.goto("/company/jobs/new");
  await page.getByLabel("Job title").fill("Data Engineer");
  await page
    .getByLabel("Description")
    .fill("Own our Apache Spark and Apache Airflow pipelines on AWS. Nice to have: dbt.");
  await page.getByRole("button", { name: "Draft with AI" }).click();
  await expect(page.getByText("Draft description generated")).toBeVisible();
  await expect(page.getByLabel("Description")).toHaveValue(/## What you'll do/);
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByRole("heading", { name: "Data Engineer" })).toBeVisible();

  await page.getByRole("button", { name: "Suggest from description" }).click();
  await expect(page.getByText("Suggested from the description")).toBeVisible();
  await page.getByRole("button", { name: "Use these suggestions" }).click();
  await expect(
    page.getByText("Apache Spark", { exact: true }).filter({ visible: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Confirm requirements" }).click();
  await expect(page.getByText("Requirements confirmed")).toBeVisible();
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Job published")).toBeVisible();
});
