import { defineConfig } from "@playwright/test";

const baseURL = (process.env.LIVE_BASE_URL ?? "http://127.0.0.1:8090").replace(/\/$/, "");

export default defineConfig({
    testDir: "./tests",
    outputDir: "test-results",
    fullyParallel: false,
    workers: 1,
    retries: process.env.CI ? 1 : 0,
    timeout: 120_000,
    expect: {
        timeout: 15_000,
    },
    reporter: process.env.CI ? "github" : "list",
    use: {
        baseURL,
        headless: true,
        launchOptions: {
            executablePath: process.env.LIVE_CHROMIUM_PATH || undefined,
            args: ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        },
        viewport: { width: 1366, height: 900 },
        actionTimeout: 20_000,
        navigationTimeout: 60_000,
        trace: "retain-on-failure",
        video: process.env.LIVE_CHROMIUM_PATH ? "off" : "retain-on-failure",
        screenshot: "only-on-failure",
    },
    projects: [
        {
            name: "chromium",
            use: { browserName: "chromium" },
        },
    ],
});
