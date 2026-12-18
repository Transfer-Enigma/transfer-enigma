import path from "node:path";

import { expect, test } from "@playwright/test";

import { fillCalculatorAndSubmit, loginAdminUi } from "./helpers/app";
import { judgeScreenshot } from "./helpers/judge";
import { ReportWriter } from "./helpers/report";
import { adminCredentials, QualitySeededData, seedQualityData } from "./helpers/seed";

const PROJECT_ROOT = path.resolve(__dirname, "..");

async function captureAndJudge(
    page: import("@playwright/test").Page,
    report: ReportWriter,
    step: string,
    screenshotName: string,
    expectation: string,
    action: () => Promise<void>,
): Promise<void> {
    const relativeScreenshot = report.screenshotRelativePath(screenshotName);
    const absoluteScreenshot = report.screenshotAbsolutePath(screenshotName);

    try {
        await action();
        await page.screenshot({ path: absoluteScreenshot, fullPage: true });

        const judgement = judgeScreenshot(absoluteScreenshot, step, expectation);
        report.add({
            step,
            screenshot: relativeScreenshot,
            result: judgement.result,
            comment: judgement.comment,
        });
    } catch (error) {
        try {
            await page.screenshot({ path: absoluteScreenshot, fullPage: true });
        } catch {
            // The page may already be closed or crashed.
        }

        const message = error instanceof Error ? error.message : String(error);
        report.add({
            step,
            screenshot: relativeScreenshot,
            result: "ERROR",
            comment: `Step failed: ${message.split("\n")[0]}`,
        });
    }
}

test("quality gate captures screenshots, judges them and blocks on ERROR/CRITICAL", async ({ browser, baseURL }) => {
    if (!baseURL) {
        throw new Error("LIVE_BASE_URL / baseURL is not configured");
    }

    const report = new ReportWriter(PROJECT_ROOT);
    const seed = await seedQualityData(baseURL);
    const data: QualitySeededData = seed.data;

    const adminContext = await browser.newContext({
        baseURL,
        viewport: { width: 1366, height: 900 },
    });
    const userContext = await browser.newContext({
        baseURL,
        viewport: { width: 1366, height: 900 },
    });
    const demoContext = await browser.newContext({
        baseURL,
        viewport: { width: 1366, height: 900 },
    });

    const adminPage = await adminContext.newPage();
    const userPage = await userContext.newPage();
    const demoPage = await demoContext.newPage();

    try {
        await captureAndJudge(
            adminPage,
            report,
            "admin-login",
            "01-admin-login.png",
            "Admin login page with login form fields and a submit button, no errors.",
            async () => {
                await adminPage.goto("/admin/login");
                await expect(adminPage.getByRole("heading", { name: "Авторизация" })).toBeVisible();
            },
        );

        await captureAndJudge(
            adminPage,
            report,
            "admin-dashboard",
            "02-admin-dashboard.png",
            "Admin dashboard page with sidebar navigation and content area, no errors.",
            async () => {
                await loginAdminUi(adminPage);
                await expect(adminPage.getByRole("link", { name: "Настройки" })).toBeVisible();
            },
        );

        await captureAndJudge(
            adminPage,
            report,
            "admin-settings",
            "03-admin-settings.png",
            "Admin settings page with search form, settings form and a loaded settings table.",
            async () => {
                await adminPage.getByRole("link", { name: "Настройки" }).click();
                await expect(adminPage.getByRole("heading", { name: "Настройки" })).toBeVisible();
                await expect(adminPage.locator("tbody tr").first()).toBeVisible();
            },
        );

        await captureAndJudge(
            adminPage,
            report,
            "admin-demo-guests",
            "04-admin-demo-guests.png",
            "Admin demo guests page with UID form, profit inputs and a loaded demo guests table.",
            async () => {
                await adminPage.getByRole("link", { name: "Демо-ссылки" }).click();
                await expect(adminPage.getByRole("heading", { name: "Демо-ссылки" })).toBeVisible();
                await expect(adminPage.locator("tbody tr").filter({ hasText: data.demoGuest.uid })).toBeVisible();
            },
        );

        await captureAndJudge(
            adminPage,
            report,
            "admin-point-synonyms",
            "05-admin-point-synonyms.png",
            "Admin point synonyms page with synonym form and a loaded synonyms table.",
            async () => {
                await adminPage.getByRole("link", { name: "Синонимы точек" }).click();
                await expect(adminPage.getByRole("heading", { name: "Синонимы точек" })).toBeVisible();
            },
        );

        await captureAndJudge(
            adminPage,
            report,
            "admin-cache",
            "06-admin-cache.png",
            "Admin cache page with filter controls and a loaded cache policies table.",
            async () => {
                await adminPage.getByRole("link", { name: "Кэш" }).click();
                await expect(adminPage.getByRole("heading", { name: "Кэш" })).toBeVisible();
                await expect(adminPage.locator("tbody tr").first()).toBeVisible();
            },
        );

        await captureAndJudge(
            adminPage,
            report,
            "admin-data-import",
            "07-admin-data-import.png",
            "Admin data import page with import, backup and hard update buttons.",
            async () => {
                await adminPage.getByRole("link", { name: "Загрузка данных" }).click();
                await expect(adminPage.getByRole("heading", { name: "Загрузка данных" })).toBeVisible();
                await expect(adminPage.getByRole("button", { name: "Обновить из Google Sheets" })).toBeVisible();
            },
        );

        await captureAndJudge(
            userPage,
            report,
            "user-login",
            "08-user-login.png",
            "User login page with username and password fields and a login button.",
            async () => {
                await userPage.goto("/login");
                await expect(userPage.getByPlaceholder("Пользователь")).toBeVisible();
            },
        );

        await captureAndJudge(
            userPage,
            report,
            "user-calculator",
            "09-user-calculator.png",
            "User calculator page with the calculator form, currency selector and header.",
            async () => {
                await userPage.getByPlaceholder("Пользователь").fill(adminCredentials.login);
                await userPage.getByPlaceholder("Пароль").fill(adminCredentials.password);
                await userPage.getByRole("button", { name: "Войти" }).click();
                await expect(userPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
            },
        );

        await captureAndJudge(
            userPage,
            report,
            "user-calculator-results",
            "10-user-calculator-results.png",
            `User calculator results page showing a route for ${data.company.name} from ${data.startPoint.RU_city} to ${data.endPoint.RU_city} with ${data.container.name} and a price, no error state.`,
            async () => {
                await fillCalculatorAndSubmit(userPage, data);
                const route = userPage.locator("#results-direct .result-item").first();
                await expect(route).toBeVisible({ timeout: 45_000 });
                await expect(route).toContainText(data.company.name);
                await expect(route).toContainText(data.startPoint.RU_city);
                await expect(route).toContainText(data.endPoint.RU_city);
                await expect(route).toContainText(`Контейнер: ${data.container.name}`);
            },
        );

        await captureAndJudge(
            demoPage,
            report,
            "demo-calculator-results",
            "11-demo-calculator-results.png",
            "Demo calculator results page with a calculated route whose company name is blurred, and no edit controls.",
            async () => {
                await demoPage.goto(`/demo/${data.demoGuest.uid}`);
                await expect(demoPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
                await expect(demoPage.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);
                await fillCalculatorAndSubmit(demoPage, data);
                const route = demoPage.locator("#results-direct .result-item").first();
                await expect(route).toBeVisible({ timeout: 45_000 });
                await expect(route.locator(".blurred-text").first()).toBeVisible();
                await expect(demoPage.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);
            },
        );
    } finally {
        await adminContext.close();
        await userContext.close();
        await demoContext.close();
        await seed.cleanup();
    }

    report.flush();
    const blocking = report.blockingRows();
    expect(
        blocking,
        `Quality gate blocked by ${blocking.length} ERROR/CRITICAL report rows`,
    ).toEqual([]);
});
