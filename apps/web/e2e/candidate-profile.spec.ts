import path from "node:path";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";

import { expect, test } from "@playwright/test";

import { register, uniqueEmail } from "./helpers";

function samplePdf(): string {
  const dir = mkdtempSync(path.join(tmpdir(), "cp-e2e-"));
  const file = path.join(dir, "jordan-resume.pdf");
  writeFileSync(file, "%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n");
  return file;
}

test("candidate builds a profile, uploads a resume and becomes discoverable", async ({ page }) => {
  await register(page, { type: "candidate", name: "Jordan Lee", email: uniqueEmail("profile") });
  await expect(page).toHaveURL(/\/candidate\/dashboard/);
  await expect(page.getByText("Finish your profile (0%)")).toBeVisible();

  // --- Basics
  await page.getByRole("link", { name: "Profile", exact: true }).click();
  await page.getByLabel("Headline").fill("Senior backend engineer");
  await page.getByLabel("Summary").fill("I design APIs and data platforms.");
  await page.getByLabel("City").fill("Austin");
  await page.getByLabel("Country code").fill("us");
  await page.getByLabel("Seniority").selectOption("senior");
  await page.getByRole("button", { name: "Save basics" }).click();
  await expect(page.getByText("Profile saved")).toBeVisible();
  await expect(page.getByText("Profile strength: 35%")).toBeVisible();

  // --- Experience
  await page.getByRole("button", { name: "Add experience" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Title").fill("Backend Engineer");
  await dialog.getByLabel("Company").fill("Globex");
  await dialog.getByLabel("Start date").fill("2019-03-01");
  await dialog.getByLabel("I currently work here").check();
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Experience added")).toBeVisible();
  await expect(page.getByText("Globex")).toBeVisible();

  // --- Skills via autocomplete (alias "postgres" resolves to PostgreSQL)
  const skillBox = page.getByRole("combobox", { name: "Add a skill" });
  await skillBox.fill("postgres");
  await page.getByRole("option", { name: /PostgreSQL/ }).click();
  for (const s of ["Python", "FastAPI"]) {
    await skillBox.fill(s);
    await page
      .getByRole("option", { name: new RegExp(`^${s}`) })
      .first()
      .click();
  }
  await page.getByLabel("Years of Python").fill("6");
  await page.getByRole("button", { name: "Save skills" }).click();
  await expect(page.getByText("Skills saved")).toBeVisible();

  // --- Preferences
  await page.getByLabel("Desired titles").fill("Backend Engineer, Platform Engineer");
  await page.getByRole("checkbox", { name: "Remote" }).check();
  await page.getByRole("spinbutton", { name: "Minimum salary" }).fill("150000");
  await page.getByRole("checkbox", { name: "Work mode" }).check();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved")).toBeVisible();
  await expect(page.getByText("Profile strength: 85%")).toBeVisible();

  // --- Resume upload
  await page.getByRole("link", { name: "Resume", exact: true }).click();
  await page.getByLabel("Choose resume file").setInputFiles(samplePdf());
  await expect(page.getByText("jordan-resume.pdf uploaded")).toBeVisible();
  await expect(page.getByText("Primary")).toBeVisible();

  // --- Privacy: discoverable requires explicit consent
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.getByText("Discoverable", { exact: true }).click();
  const save = page.getByRole("button", { name: "Save visibility" });
  await expect(save).toBeDisabled();
  await page.getByText(/I agree that companies on CareerPilot/).click();
  await save.click();
  await expect(page.getByText("Privacy settings saved")).toBeVisible();
  await expect(page.getByText(/^Granted/).first()).toBeVisible();

  await page.getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByText("Finish your profile (95%)")).toBeVisible();
  await expect(page.getByText("Your profile is private")).toHaveCount(0);
});
