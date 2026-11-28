import { expect, test } from "@playwright/test";

import { register, uniqueEmail } from "./helpers";

test("recruiter publishes a job and a candidate finds and saves it", async ({ page, browser }) => {
  const jobTitle = `Platform Engineer ${Date.now()}`;

  // --- Company admin creates a company and a draft job
  await register(page, { type: "company", name: "Morgan Admin", email: uniqueEmail("jobs-admin") });
  await page.getByLabel("Company name").fill(`Initech ${Date.now()}`);
  await page.getByRole("button", { name: "Create company" }).click();
  await expect(page).toHaveURL(/\/company\/dashboard/);

  await page.getByRole("link", { name: "Jobs", exact: true }).click();
  await page.getByRole("link", { name: "New job" }).click();
  await page.getByLabel("Job title").fill(jobTitle);
  await page.getByLabel("Work mode").selectOption("remote");
  await page.getByLabel("Seniority").selectOption("senior");
  await page.getByLabel("Salary from").fill("140000");
  await page.getByLabel("Salary to").fill("170000");
  await page
    .getByLabel("Description")
    .fill(
      "## About the role\n\nBuild and operate our Kubernetes platform and developer tooling.\n\n- On-call rotation\n- Terraform",
    );
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByRole("heading", { name: jobTitle })).toBeVisible();
  const header = page.locator("h1", { hasText: jobTitle }).locator("..");
  await expect(header.getByText("Draft", { exact: true })).toBeVisible();

  // Publishing is blocked until requirements are confirmed.
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Confirm the job's skill requirements before publishing")).toBeVisible();

  const skillBox = page.getByRole("combobox", { name: "Add a skill" });
  await skillBox.fill("k8s");
  await page.getByRole("option", { name: /Kubernetes/ }).click();
  await skillBox.fill("Terraform");
  await page.getByRole("option", { name: /^Terraform/ }).click();
  await page.getByLabel("Importance of Terraform").selectOption("preferred");
  await page.getByRole("button", { name: "Confirm requirements" }).click();
  await expect(page.getByText("Requirements confirmed")).toBeVisible();

  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText("Job published")).toBeVisible();
  await expect(header.getByText("Published", { exact: true })).toBeVisible();

  // --- Candidate searches, opens the job and saves it
  const ctx = await browser.newContext();
  const cand = await ctx.newPage();
  await register(cand, { type: "candidate", name: "Riley Seeker", email: uniqueEmail("jobs-cand") });
  await cand.getByRole("link", { name: "Jobs", exact: true }).click();
  await cand
    .getByRole("searchbox", { name: "Search jobs" })
    .or(cand.getByLabel("Search jobs"))
    .fill(jobTitle);
  await cand.getByRole("button", { name: "Search" }).click();
  await expect(cand.getByRole("link", { name: jobTitle })).toBeVisible();
  await cand.getByRole("link", { name: jobTitle }).click();

  await expect(cand.getByRole("heading", { name: jobTitle })).toBeVisible();
  await expect(cand.getByRole("heading", { name: "About the role" })).toBeVisible();
  await expect(cand.getByText("Kubernetes", { exact: true }).filter({ visible: true }).first()).toBeVisible();
  await expect(cand.getByText(/\$140K–\$170K/).filter({ visible: true })).toBeVisible();

  await cand.getByRole("button", { name: "Save job" }).click();
  await expect(cand.getByRole("button", { name: "Unsave job" })).toBeVisible();
  await cand.goto("/candidate/jobs?view=saved");
  await expect(cand.getByRole("link", { name: jobTitle })).toBeVisible();

  // --- Closing the job removes it from search
  await page.getByRole("button", { name: "Close" }).click();
  await expect(page.getByText("Job closed")).toBeVisible();
  await cand.goto(`/candidate/jobs?q=${encodeURIComponent(jobTitle)}`);
  // Semantic search may still surface other roles; the closed job must not appear.
  await expect(cand.getByRole("heading", { name: "Jobs", level: 1 })).toBeVisible();
  await expect(cand.getByRole("link", { name: jobTitle })).toHaveCount(0);
  await ctx.close();
});
