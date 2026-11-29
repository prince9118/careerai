import { expect, test } from "@playwright/test";

import { linkFromEmail, login, logout, register, uniqueEmail } from "./helpers";

test("landing page is public", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/every match, explained/i);
  await page.getByRole("link", { name: "Hiring? Post a role" }).click();
  await expect(page).toHaveURL(/\/register\?type=company/);
  await expect(page.getByLabel("Work email")).toBeVisible();
});

test("protected pages redirect anonymous visitors to login with a return path", async ({ page }) => {
  await page.goto("/company/settings");
  await expect(page).toHaveURL(/\/login\?next=%2Fcompany%2Fsettings/);
});

test("candidate registers, verifies email, stays inside the candidate portal, logs out and back in", async ({
  page,
}) => {
  const email = uniqueEmail("cand");
  await register(page, { type: "candidate", name: "Casey Candidate", email });
  await expect(page).toHaveURL(/\/candidate\/dashboard/);
  await expect(page.getByRole("heading", { name: "Good to see you, Casey." })).toBeVisible();
  await expect(page.getByText("Verify your email")).toBeVisible();

  // The company portal is off-limits for candidates.
  await page.goto("/company/dashboard");
  await expect(page).toHaveURL(/\/candidate\/dashboard/);

  // Verify via the link in the real email.
  const link = await linkFromEmail(email, /http:\/\/localhost:3000\/verify-email\?token=[\w-]+/);
  await page.goto(link);
  await expect(page.getByText("Your email address is verified")).toBeVisible();
  await page.goto("/candidate/dashboard");
  await expect(page.getByText("Verify your email")).toHaveCount(0);

  await logout(page);
  await page.goto("/candidate/dashboard");
  await expect(page).toHaveURL(/\/login/);

  await login(page, email);
  await expect(page).toHaveURL(/\/candidate\/dashboard/);
});

test("wrong password shows an error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(uniqueEmail("nobody"));
  await page.getByLabel("Password").fill("definitely-wrong");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Email or password is incorrect")).toBeVisible();
});

test("expired access token is renewed transparently by the proxy", async ({ page, context }) => {
  await register(page, { type: "candidate", name: "Riley Refresh", email: uniqueEmail("refresh") });
  await expect(page).toHaveURL(/\/candidate\/dashboard/);
  const before = (await context.cookies()).find((c) => c.name === "cp_refresh")?.value;

  // Simulate the 15-minute access cookie expiring.
  await context.clearCookies({ name: "cp_access" });
  await page.goto("/candidate/dashboard");
  await expect(page.getByRole("heading", { name: "Good to see you, Riley." })).toBeVisible();

  const cookies = await context.cookies();
  expect(cookies.find((c) => c.name === "cp_access")).toBeTruthy();
  expect(cookies.find((c) => c.name === "cp_refresh")?.value).not.toBe(before);
});
