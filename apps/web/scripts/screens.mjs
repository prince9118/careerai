// Dev helper: screenshots of key screens in light and dark mode.
// Usage: node scripts/screens.mjs <outDir>   (stack running at http://localhost:3000, demo data seeded)
import { chromium } from "@playwright/test";

const BASE = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const out = process.argv[2] ?? "screens";
const PASSWORD = "CareerPilot-demo-2026";

async function login(page, email) {
  await page.goto(`${BASE}/login`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: /log in/i }).click();
  await page.waitForURL(/dashboard/);
}

const browser = await chromium.launch();
for (const scheme of ["light", "dark"]) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, colorScheme: scheme });
  const page = await ctx.newPage();
  const shot = async (name) => {
    await page.waitForTimeout(700);
    await page.screenshot({ path: `${out}/${scheme}-${name}.png` });
  };
  await page.goto(BASE);
  await shot("landing");
  await page.goto(`${BASE}/login`);
  await shot("login");
  await login(page, "candidate@demo.careerpilot.dev");
  await shot("candidate-dashboard");
  await page.goto(`${BASE}/candidate/recommendations`);
  await shot("recommendations");
  await page.goto(`${BASE}/candidate/jobs`);
  await shot("jobs");
  await ctx.clearCookies();
  await login(page, "recruiter@demo.careerpilot.dev");
  await page.goto(`${BASE}/company/applications`);
  await shot("company-applications");
  await ctx.close();
}
await browser.close();
