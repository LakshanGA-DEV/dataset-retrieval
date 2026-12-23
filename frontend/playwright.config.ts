import { defineConfig, devices } from "@playwright/test";

const port = 8123;
/** The tests drive the built interface against the real backend in demonstration mode. */
export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    trace: "retain-on-failure",
    launchOptions: { executablePath: process.env.CHROME_PATH || undefined, args: ["--no-sandbox"] },
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"] }, testMatch: /responsive/ },
  ],
  webServer: {
    command: `uv run --project ../backend python -m datafindr --port ${port}`,
    url: `http://127.0.0.1:${port}/api/ready`,
    reuseExistingServer: false,
    env: {
      DATAFINDR_DEMO_MODE: "1", DATAFINDR_LOG_LEVEL: "ERROR", DATAFINDR_STATIC_DIR: "dist", DATAFINDR_SEARCH_LIMIT_PER_MINUTE: "500",
      DATAFINDR_RATE_LIMIT_PER_MINUTE: "5000", DATAFINDR_DATABASE_URL: `sqlite:////tmp/datafindr-e2e-${Date.now()}.db`,
    },
  },
});
