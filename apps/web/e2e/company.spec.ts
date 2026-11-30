import { expect, test } from "@playwright/test";

import { linkFromEmail, logout, register, uniqueEmail } from "./helpers";

test("admin creates a company, invites a recruiter who joins, and the audit log records it", async ({
  page,
  browser,
}) => {
  const adminEmail = uniqueEmail("admin");
  const recruiterEmail = uniqueEmail("recruiter");
  const companyName = `Northwind ${Date.now()}`;

  // --- Admin: register and onboard the company
  await register(page, { type: "company", name: "Avery Admin", email: adminEmail });
  await expect(page).toHaveURL(/\/onboarding/);
  await page.getByLabel("Company name").fill(companyName);
  await page.getByLabel("Industry").fill("Software");
  await page.getByLabel("Company size").selectOption("51-200");
  await page.getByLabel("Country code").fill("us");
  await page.getByRole("button", { name: "Create company" }).click();
  await expect(page).toHaveURL(/\/company\/dashboard/);
  await expect(page.getByRole("heading", { name: companyName })).toBeVisible();

  // --- Admin: invite a recruiter
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Email", { exact: true }).fill(recruiterEmail);
  await page.getByRole("button", { name: "Send invite" }).click();
  await expect(page.getByText("Invitation sent")).toBeVisible();
  await expect(page.getByText("Pending invitations")).toBeVisible();

  // --- Recruiter (separate browser session): open the emailed link, sign up, accept
  const inviteLink = await linkFromEmail(recruiterEmail, /http:\/\/localhost:3000\/invite\/[\w-]+/);
  const recruiterCtx = await browser.newContext();
  const recruiter = await recruiterCtx.newPage();
  await recruiter.goto(inviteLink);
  await expect(recruiter.getByRole("heading", { name: `Join ${companyName}` })).toBeVisible();
  await recruiter.getByRole("link", { name: "Create a company account" }).click();
  await expect(recruiter.getByLabel("Work email")).toHaveValue(recruiterEmail);
  await recruiter.getByLabel("Full name").fill("Robin Recruiter");
  await recruiter.getByLabel("Password").fill("e2e-password-123");
  await recruiter.getByLabel(/I agree to the Terms/).check();
  await recruiter.getByRole("button", { name: "Create account" }).click();
  await expect(recruiter).toHaveURL(/\/invite\//);
  await recruiter.getByRole("button", { name: "Accept invitation" }).click();
  await expect(recruiter).toHaveURL(/\/company\/dashboard/);
  await expect(recruiter.getByRole("heading", { name: companyName })).toBeVisible();

  // Recruiters see the team but not admin-only tools.
  await recruiter.getByRole("link", { name: "Settings" }).click();
  await expect(recruiter.getByRole("main").getByText("Robin Recruiter")).toBeVisible();
  await expect(recruiter.getByRole("tab", { name: "Audit log" })).toHaveCount(0);
  await expect(recruiter.getByRole("button", { name: "Send invite" })).toHaveCount(0);

  // --- Admin: sees the new member, promotes them, checks the audit log
  await page.reload();
  await expect(page.getByRole("main").getByText("Robin Recruiter")).toBeVisible();
  await page.getByLabel("Role for Robin Recruiter").selectOption("admin");
  await expect(page.getByText("Role updated")).toBeVisible();

  await page.getByRole("tab", { name: "Audit log" }).click();
  await expect(page.getByText("Changed a member's role: recruiter → admin")).toBeVisible();
  await expect(page.getByText(`Invited a member: ${recruiterEmail} as recruiter`)).toBeVisible();
  await expect(page.getByText("Joined the company")).toBeVisible();
  await expect(page.getByText("Created the company")).toBeVisible();

  // The promotion applies to the recruiter's next page load.
  await recruiter.reload();
  await expect(recruiter.getByRole("tab", { name: "Audit log" })).toBeVisible();

  // --- Admin removes the member; their access ends immediately
  await page.getByRole("tab", { name: "Team" }).click();
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Remove Robin Recruiter" }).click();
  await expect(page.getByText("Robin Recruiter was removed")).toBeVisible();
  await recruiter.goto("/company/dashboard");
  await expect(recruiter).toHaveURL(/\/onboarding/);

  await logout(page);
  await recruiterCtx.close();
});
