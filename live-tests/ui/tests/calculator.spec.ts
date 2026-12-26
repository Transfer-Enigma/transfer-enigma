import { Page } from "@playwright/test";

import { test, expect } from "./fixtures";
import { adminCredentials, SeededData } from "./helpers/seed";

async function openPointDropdownOption(page: Page, label: string, search: string, optionText: string) {
    const input = page.getByLabel(label);
    await input.click();
    await input.fill(search);
    const option = page.locator(".autocomplete-item").filter({ hasText: optionText }).first();
    await expect(option).toBeVisible({ timeout: 30_000 });
    await option.click();
}

async function fillCalculatorAndSubmit(page: Page, data: SeededData) {
    await expect(page.getByLabel("Пункт отправления")).toBeEnabled();
    await openPointDropdownOption(page, "Пункт отправления", data.startPoint.city, data.startPoint.city);
    await expect(page.getByLabel("Пункт прибытия")).toBeEnabled();
    await openPointDropdownOption(page, "Пункт прибытия", data.endPoint.city, data.endPoint.city);
    await page.getByLabel("Тип контейнера").selectOption("20DC");
    await page.getByLabel("Вес груза (т)").fill("10");
    await expect(page.locator('button[type="submit"]').first()).toBeEnabled();
    await page.locator('button[type="submit"]').first().click();
}

test("user logs in and calculates seeded route", async ({ page, liveData }) => {
    await page.goto("/login");
    await page.getByPlaceholder("Пользователь").fill(adminCredentials.login);
    await page.getByPlaceholder("Пароль").fill(adminCredentials.password);
    await page.getByRole("button", { name: "Войти" }).click();

    await expect(page).toHaveURL(/\/$/);
    await page.goto("/?date=2030-06-15");
    await expect(page.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();

    await fillCalculatorAndSubmit(page, liveData);

    const route = page.locator("#results-direct .result-item")
        .filter({ hasText: liveData.startPoint.RU_city }).first();
    await expect(route).toBeVisible({ timeout: 45_000 });
    await expect(route).toContainText(liveData.company.name);
    await expect(route).toContainText(liveData.startPoint.RU_city);
    await expect(route).toContainText(liveData.endPoint.RU_city);
    await expect(route).toContainText(`Контейнер: ${liveData.container.name}`);

    await route.getByRole("button", { name: "Развернуть список услуг" }).click();
    await expect(route).toContainText(liveData.service.name);

    await page.getByRole("button", { name: "Режим редактирования КП" }).click();
    await route.locator(".select-route-checkbox").uncheck();
    await page.getByRole("button", { name: "Обычный режим" }).click();
    await expect(route).toContainText("Маршрут не будет отображаться в КП");

    await page.locator('button[type="reset"]').click();
    await expect(page.locator("#results-direct .result-item")).toHaveCount(0);
});

test("demo link with query params calculates without filling the form", async ({ page, liveData }) => {
    const query = new URLSearchParams({
        date: "2030-06-15",
        departureIds: `I${liveData.startPoint.id}`,
        destinationIds: `I${liveData.endPoint.id}`,
        type: "20DC",
        weight: "10",
        currency: "RUB",
    });
    await page.goto(`/demo/${liveData.demoGuest.uid}?${query.toString()}`);

    const route = page.locator("#results-direct .result-item")
        .filter({ hasText: liveData.startPoint.RU_city }).first();
    await expect(route).toBeVisible({ timeout: 45_000 });
    await expect(route.locator(".blurred-text").first()).toBeVisible();
    await expect(route).toContainText(liveData.startPoint.RU_city);
    await expect(route).toContainText(liveData.endPoint.RU_city);
});

async function loginAndOpenDatedCalculator(page: Page) {
    await page.goto("/login");
    await page.getByPlaceholder("Пользователь").fill(adminCredentials.login);
    await page.getByPlaceholder("Пароль").fill(adminCredentials.password);
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page).toHaveURL(/\/$/);
    await page.goto("/?date=2030-06-15");
    await expect(page.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
}

test("calculator finds departure point by SEARCH alias", async ({ page, liveData }) => {
    await loginAndOpenDatedCalculator(page);

    const input = page.getByLabel("Пункт отправления");
    await expect(input).toBeEnabled();
    await input.click();
    await input.fill(liveData.searchSynonym.alias);

    const option = page.locator(".autocomplete-item").filter({ hasText: liveData.startPoint.city }).first();
    await expect(option).toBeVisible({ timeout: 30_000 });
    await option.click();
    await expect(page.getByLabel("Пункт прибытия")).toBeEnabled();
});

test("calculator folds departure points by SEARCH_MERGE synonym", async ({ page, liveData }) => {
    await loginAndOpenDatedCalculator(page);

    const input = page.getByLabel("Пункт отправления");
    await expect(input).toBeEnabled();
    await input.click();
    await input.fill(liveData.foldPoint.city);

    const folded = page.locator(".autocomplete-item").filter({ hasText: liveData.startPoint.city }).first();
    await expect(folded).toBeVisible({ timeout: 30_000 });
    await expect(page.locator(".autocomplete-item").filter({ hasText: liveData.foldPoint.city })).toHaveCount(0);
    await folded.click();
    await expect(page.getByLabel("Пункт прибытия")).toBeEnabled();
});

test("theme toggle switches between dark and light and persists", async ({ page }) => {
    await page.goto("/login");
    await expect(page.locator("html")).toHaveAttribute("data-bs-theme", "dark");

    await page.getByLabel("Светлая тема").click();
    await expect(page.locator("html")).toHaveAttribute("data-bs-theme", "light");

    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-bs-theme", "light");

    await page.getByLabel("Тёмная тема").click();
    await expect(page.locator("html")).toHaveAttribute("data-bs-theme", "dark");
});

test("unknown path shows the 404 page", async ({ page }) => {
    await page.goto("/definitely-not-a-page");
    await expect(page.getByRole("heading", { name: "404" })).toBeVisible();
    await expect(page.getByText("Страница не найдена")).toBeVisible();
    await expect(page.getByRole("link", { name: "На главную" })).toBeVisible();
});

test("demo link calculates route with blurred company and without edit controls", async ({ page, liveData }) => {
    await page.goto(`/demo/${liveData.demoGuest.uid}?date=2030-06-15`);
    await expect(page.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);

    await fillCalculatorAndSubmit(page, liveData);

    const route = page.locator("#results-direct .result-item")
        .filter({ hasText: liveData.startPoint.RU_city }).first();
    await expect(route).toBeVisible({ timeout: 45_000 });
    await expect(route).toContainText(liveData.startPoint.RU_city);
    await expect(route).toContainText(liveData.endPoint.RU_city);
    await expect(route.locator(".blurred-text").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);
});
