import { defineConfig } from "@playwright/test";

const baseURL = (process.env.LIVE_BASE_URL ?? "http://127.0.0.1:8090").replace(/\/$/, "");

export default defineConfig({
    testDir: "./tests",
    outputDir: "test-results",
    fullyParallel: false,
    workers: 1,
    retries: 0,
    // Worst case: captures/seed + upfront probes (5 models x 35s incl. kill
    // grace) + 15 screenshots x 125s judge budget (120s + grace) ~= 34 min,
    // with margin inside this timeout and the 60 min job timeout.
    timeout: 45 * 60_000,
    expect: {
        timeout: 15_000,
    },
    reporter: "list",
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
