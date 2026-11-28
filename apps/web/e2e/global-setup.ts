import { execSync } from "node:child_process";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export default async function globalSetup() {
  const res = await fetch(`${API_URL}/api/v1/ready`).catch(() => null);
  if (!res?.ok) {
    throw new Error(`API not reachable at ${API_URL}. Run: docker compose up -d api mailpit`);
  }
  // Every E2E user registers from the same IP; clear rate-limit windows from earlier runs.
  if (!process.env.E2E_SKIP_REDIS_RESET) {
    execSync(
      `docker compose exec -T redis sh -c "redis-cli --scan --pattern 'rl:*' | xargs -r redis-cli del"`,
      { cwd: "../..", stdio: "ignore" },
    );
  }
}
