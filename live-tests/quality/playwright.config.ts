import { defineConfig } from "@playwright/test";

const baseURL = (process.env.LIVE_BASE_URL ?? "http://127.0.0.1:8090").replace(/\/$/, "");

export default defineConfig({
    testDir: "./tests",
    outputDir: "test-results",
    fullyParallel: false,
    workers: 1,
    retries: 0,
    timeout: 600_000,
    expect: {
        timeout: 15_000,
    },
    reporter: "list",
    use: {
        baseURL,
        headless: true,
        viewport: { width: 1366, height: 900 },
        actionTimeout: 20_000,
        navigationTimeout: 60_000,
        trace: "off",
        video: "off",
        screenshot: "off",
    },
    projects: [
        {
            name: "chromium",
            use: { browserName: "chromium" },
        },
    ],
});
