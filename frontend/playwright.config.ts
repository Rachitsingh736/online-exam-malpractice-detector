import { randomBytes } from "node:crypto";
import { defineConfig } from "@playwright/test";

// Workers inherit one temporary password for this test process.
process.env.EXAM_E2E_PASSWORD ??= randomBytes(32).toString("hex");
const runId = randomBytes(8).toString("hex");
const api = "http://127.0.0.1:8011";
const web = "http://127.0.0.1:5174";

export default defineConfig({
  testDir: "./e2e",
  timeout: 180_000,
  fullyParallel: false,
  workers: 1,
  projects: [
    { name: "chromium", use: { browserName: "chromium" } },
    { name: "webkit", use: { browserName: "webkit" } },
  ],
  use: {
    baseURL: web,
    headless: true,
  },
  webServer: [
    {
      command:
        "cd ../backend && .venv/bin/alembic upgrade head && .venv/bin/python -m app.scripts.seed_demo && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8011",
      env: {
        ENVIRONMENT: "test", EMAIL_PROVIDER: "test", COOKIE_SECURE: "false",
        AZURE_COMMUNICATION_CONNECTION_STRING: "", AZURE_EMAIL_SENDER: "",
        DATABASE_URL: `sqlite:///local/e2e-${runId}.db`,
        ML_ALLOW_DISK_ARTIFACTS: "0", ARTIFACTS_DIR: `local/e2e-${runId}-artifacts`,
        SECRET_KEY: randomBytes(32).toString("hex"), EXAM_E2E_PASSWORD: process.env.EXAM_E2E_PASSWORD!,
      },
      url: `${api}/api/health`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: "npm run build && npm run preview -- --host 127.0.0.1 --port 5174 --strictPort",
      env: { VITE_API_PROXY: api },
      url: web,
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
