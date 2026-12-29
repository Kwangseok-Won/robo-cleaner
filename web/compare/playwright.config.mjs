// Open the comparison page in a real browser. verify.mjs checks the numbers without one.
import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";

const url = "http://127.0.0.1:8765/";

export default defineConfig({
  testDir: "tests",
  timeout: 300_000, // reading and drawing the model without a graphics card is slow
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  // Once the page is open, a button that is missing or a wrong value should fail long before
  // that. Without a graphics card, reading the page once can take more than the usual 5 seconds.
  expect: { timeout: 30_000 },
  use: { baseURL: url, screenshot: "only-on-failure", actionTimeout: 30_000 },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        // The agent CLI reads the same variable, for machines that already have a browser.
        launchOptions: { executablePath: process.env.PLAYWRIGHT_MCP_EXECUTABLE_PATH },
      },
    },
    { name: "msedge", use: { ...devices["Desktop Edge"], channel: "msedge" } },
  ],
  webServer: {
    command: "uv run --locked python scripts/serve_compare.py",
    cwd: fileURLToPath(new URL("../..", import.meta.url)),
    url,
    reuseExistingServer: !process.env.CI,
  },
});
