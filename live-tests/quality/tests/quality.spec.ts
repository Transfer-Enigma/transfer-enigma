import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { fillCalculatorAndSubmit, loginAdminUi } from "./helpers/app";
import { judgeScreenshot, probeCandidates, VisualJudgement } from "./helpers/judge";
import { ReportWriter } from "./helpers/report";
import { adminCredentials, QualitySeededData, seedQualityData } from "./helpers/seed";

const PROJECT_ROOT = path.resolve(__dirname, "..");

interface CapturedStep {
    step: string;
    screenshotName: string;
    expectation: string;
    error?: string;
}

const capturedSteps: CapturedStep[] = [];

async function captureStep(
    page: import("@playwright/test").Page,
    report: ReportWriter,
    step: string,
    screenshotName: string,
    expectation: string,
    action: () => Promise<void>,
): Promise<void> {
    const absoluteScreenshot = report.screenshotAbsolutePath(screenshotName);

    try {
        await action();
        await page.screenshot({ path: absoluteScreenshot, fullPage: true });
        capturedSteps.push({ step, screenshotName, expectation });
    } catch (error) {
        try {
            await page.screenshot({ path: absoluteScreenshot, fullPage: true });
        } catch {
            // The page may already be closed or crashed.
        }

        const message = error instanceof Error ? error.message : String(error);
        capturedSteps.push({
            step,
            screenshotName,
            expectation,
            error: `Step failed: ${message.split("\n")[0]}`,
        });
    }
}

async function judgeCapturedSteps(
    report: ReportWriter,
    page: import("@playwright/test").Page,
): Promise<void> {
    const probeImagePath = report.screenshotAbsolutePath("probe.png");
    const options = {
        stateFilePath: path.join(report.reportDir, "judge-state.json"),
        logFilePath: path.join(report.reportDir, "judge.log"),
        probeImagePath: undefined as string | undefined,
        probeCode: undefined as string | undefined,
        candidates: undefined as string[] | undefined,
    };

    try {
        try {
            const randomCode = crypto.randomInt(10, 99);
            const probeCode = String(randomCode >= 42 ? randomCode + 1 : randomCode);
            await page.setContent(
                `<div style="font-family: monospace; font-size: 120px;">${probeCode}</div>`,
            );
            await page.screenshot({ path: probeImagePath });
            options.probeImagePath = probeImagePath;
            options.probeCode = probeCode;
        } catch {
            // Without a probe image every candidate is used unprobed.
        }
        options.candidates = await probeCandidates(options);

        for (const captured of capturedSteps) {
            const judgement: VisualJudgement = captured.error
                ? { result: "ERROR", comment: captured.error }
                : await judgeScreenshot(
                    report.screenshotAbsolutePath(captured.screenshotName),
                    captured.step,
                    captured.expectation,
                    options,
                );
            report.add({
                step: captured.step,
                screenshot: report.screenshotRelativePath(captured.screenshotName),
                result: judgement.result,
                comment: judgement.comment,
            });
        }
    } finally {
        fs.rmSync(probeImagePath, { force: true });
    }
}

test("quality gate captures screenshots, judges them and blocks on ERROR/CRITICAL", async ({ browser, baseURL }) => {
    if (!baseURL) {
        throw new Error("LIVE_BASE_URL / baseURL is not configured");
    }

    capturedSteps.length = 0;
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
        await captureStep(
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

        await captureStep(
            adminPage,
            report,
            "admin-dashboard",
            "02-admin-dashboard.png",
            "Admin dashboard page with sidebar navigation and the intentional placeholder content 'Страница: Dashboard. Статус: в разработке.', no errors.",
            async () => {
                await loginAdminUi(adminPage);
                await expect(adminPage.getByRole("link", { name: "Настройки" })).toBeVisible();
            },
        );

        await captureStep(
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

        await captureStep(
            adminPage,
            report,
            "admin-demo-guests",
            "04-admin-demo-guests.png",
            "Admin demo guests page with UID form, profit inputs and a loaded demo guests table.",
            async () => {
                await adminPage.getByRole("link", { name: "Демо-доступ" }).click();
                await expect(adminPage.getByRole("heading", { name: "Демо-ссылки" })).toBeVisible();
                await expect(adminPage.locator("tbody tr").filter({ hasText: data.demoGuest.uid })).toBeVisible();
            },
        );

        await captureStep(
            adminPage,
            report,
            "admin-point-synonyms",
            "05-admin-point-synonyms.png",
            "Admin point synonyms page with synonym form and a loaded synonyms table containing the seeded search and merge synonym rows.",
            async () => {
                await adminPage.getByRole("link", { name: "Синонимы точек" }).click();
                await expect(adminPage.getByRole("heading", { name: "Синонимы точек" })).toBeVisible();
                await expect(adminPage.locator("tbody tr").filter({ hasText: data.searchSynonym.alias })).toBeVisible();
                await expect(adminPage.locator("tbody tr").filter({ hasText: data.foldPoint.city })).toBeVisible();
            },
        );

        await captureStep(
            adminPage,
            report,
            "admin-cache",
            "06-admin-cache.png",
            "Admin cache page with filter controls and a loaded cache policies table.",
            async () => {
                await adminPage.getByRole("link", { name: "Кэш и источники" }).click();
                await expect(adminPage.getByRole("heading", { name: "Кэш" })).toBeVisible();
                await expect(adminPage.locator("tbody tr").first()).toBeVisible();
            },
        );

        await captureStep(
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

        await captureStep(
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

        await captureStep(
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

        await captureStep(
            userPage,
            report,
            "user-calculator-results",
            "10-user-calculator-results.png",
            `User calculator results page showing a route for ${data.company.name} from ${data.startPoint.RU_city} to ${data.endPoint.RU_city} with ${data.container.name} and a price, no error state.`,
            async () => {
                await userPage.goto("/?date=2030-06-15");
                await expect(userPage.locator("html")).toHaveAttribute("data-bs-theme", "dark");
                await expect(userPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
                await fillCalculatorAndSubmit(userPage, data);
                const route = userPage.locator("#results-direct .result-item")
                    .filter({ hasText: data.startPoint.RU_city }).first();
                await expect(route).toBeVisible({ timeout: 45_000 });
                await expect(route).toContainText(data.company.name);
                await expect(route).toContainText(data.startPoint.RU_city);
                await expect(route).toContainText(data.endPoint.RU_city);
                await expect(route).toContainText(`Контейнер: ${data.container.name}`);
            },
        );

        await captureStep(
            userPage,
            report,
            "calculator-search-alias",
            "11-calculator-search-alias.png",
            `Calculator with the departure dropdown open after typing the search alias ${data.searchSynonym.alias}: the start point ${data.startPoint.city} is found as a dropdown option.`,
            async () => {
                await userPage.goto("/?date=2030-06-15");
                await expect(userPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
                const input = userPage.getByLabel("Пункт отправления");
                await expect(input).toBeEnabled();
                await input.click();
                await input.fill(data.searchSynonym.alias);
                await expect(
                    userPage.locator(".autocomplete-item").filter({ hasText: data.startPoint.city }).first(),
                ).toBeVisible({ timeout: 30_000 });
            },
        );

        await captureStep(
            userPage,
            report,
            "calculator-search-merged",
            "12-calculator-search-merged.png",
            `Calculator with the departure dropdown open after typing the merged point name ${data.foldPoint.city}: a single folded dropdown option for the canonical point ${data.startPoint.city} is shown.`,
            async () => {
                await userPage.goto("/?date=2030-06-15");
                await expect(userPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
                const input = userPage.getByLabel("Пункт отправления");
                await expect(input).toBeEnabled();
                await input.click();
                await input.fill(data.foldPoint.city);
                await expect(
                    userPage.locator(".autocomplete-item").filter({ hasText: data.startPoint.city }).first(),
                ).toBeVisible({ timeout: 30_000 });
                await expect(
                    userPage.locator(".autocomplete-item").filter({ hasText: data.foldPoint.city }),
                ).toHaveCount(0);
            },
        );

        await captureStep(
            userPage,
            report,
            "user-calculator-results-light",
            "13-user-calculator-results-light.png",
            `User calculator results page in the LIGHT color theme (white/light background) showing a route for ${data.company.name} from ${data.startPoint.RU_city} to ${data.endPoint.RU_city} with ${data.container.name} and a price, no error state.`,
            async () => {
                await userPage.getByLabel("Светлая тема").click();
                await expect(userPage.locator("html")).toHaveAttribute("data-bs-theme", "light");
                await userPage.goto("/?date=2030-06-15");
                await expect(userPage.locator("html")).toHaveAttribute("data-bs-theme", "light");
                await expect(userPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
                await fillCalculatorAndSubmit(userPage, data);
                const route = userPage.locator("#results-direct .result-item")
                    .filter({ hasText: data.startPoint.RU_city }).first();
                await expect(route).toBeVisible({ timeout: 45_000 });
                await expect(route).toContainText(data.company.name);
                await expect(route).toContainText(data.startPoint.RU_city);
                await expect(route).toContainText(data.endPoint.RU_city);
                await expect(route).toContainText(`Контейнер: ${data.container.name}`);
            },
        );

        await captureStep(
            demoPage,
            report,
            "demo-calculator-results",
            "14-demo-calculator-results.png",
            "Demo calculator results page with a calculated route whose company name is blurred, and no edit controls.",
            async () => {
                await demoPage.goto(`/demo/${data.demoGuest.uid}?date=2030-06-15`);
                await expect(demoPage.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
                await expect(demoPage.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);
                await fillCalculatorAndSubmit(demoPage, data);
                const route = demoPage.locator("#results-direct .result-item")
                    .filter({ hasText: data.startPoint.RU_city }).first();
                await expect(route).toBeVisible({ timeout: 45_000 });
                await expect(route.locator(".blurred-text").first()).toBeVisible();
                await expect(demoPage.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);
            },
        );

        await captureStep(
            demoPage,
            report,
            "not-found",
            "15-not-found.png",
            "404 page saying the page was not found, with a link back home.",
            async () => {
                await demoPage.goto("/definitely-not-a-page");
                await expect(demoPage.getByRole("heading", { name: "404" })).toBeVisible();
                await expect(demoPage.getByText("Страница не найдена")).toBeVisible();
            },
        );

        await judgeCapturedSteps(report, demoPage);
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
