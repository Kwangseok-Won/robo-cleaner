// Build the pages and open them in a real browser, as a visitor gets them.
import { defineConfig, devices } from "@playwright/test";

const url = "http://127.0.0.1:8766/";

export default defineConfig({
  testDir: "tests",
  fullyParallel: true, // every test opens its own page
  timeout: 300_000, // drawing the arm without a graphics card is slow
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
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
    command: "npm run build && npm run preview",
    url,
    reuseExistingServer: !process.env.CI,
  },
});
