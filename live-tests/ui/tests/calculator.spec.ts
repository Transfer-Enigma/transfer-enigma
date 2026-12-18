import { Page } from "@playwright/test";

import { test, expect } from "./fixtures";
import { adminCredentials, SeededData } from "./helpers/seed";

async function openPointDropdownOption(page: Page, label: string, search: string, optionText: string) {
    const input = page.getByLabel(label);
    await input.click();
    await input.fill(search);
    const option = page.locator(".autocomplete-item").filter({ hasText: optionText }).first();
    await expect(option).toBeVisible();
    await option.click();
}

async function fillCalculatorAndSubmit(page: Page, data: SeededData) {
    await page.getByLabel("Дата отгрузки").fill("2030-06-15");
    await expect(page.getByLabel("Пункт отправления")).toBeEnabled();
    await openPointDropdownOption(page, "Пункт отправления", data.startPoint.city, data.startPoint.city);
    await expect(page.getByLabel("Пункт прибытия")).toBeEnabled();
    await openPointDropdownOption(page, "Пункт прибытия", data.endPoint.city, data.endPoint.city);
    await page.getByLabel("Тип контейнера").selectOption("20");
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
    await expect(page.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();

    await fillCalculatorAndSubmit(page, liveData);

    const route = page.locator("#results-direct .result-item").first();
    await expect(route).toBeVisible({ timeout: 45_000 });
    await expect(route).toContainText(liveData.company.name);
    await expect(route).toContainText(liveData.startPoint.RU_city);
    await expect(route).toContainText(liveData.endPoint.RU_city);
    await expect(route).toContainText(`Контейнер: ${liveData.container.name}`);

    await route.getByRole("button", { name: "Развернуть список услуг" }).click();
    await expect(route).toContainText(liveData.service.name);
});

test("demo link calculates route with blurred company and without edit controls", async ({ page, liveData }) => {
    await page.goto(`/demo/${liveData.demoGuest.uid}`);
    await expect(page.getByRole("heading", { name: "Калькулятор маршрутов" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);

    await fillCalculatorAndSubmit(page, liveData);

    const route = page.locator("#results-direct .result-item").first();
    await expect(route).toBeVisible({ timeout: 45_000 });
    await expect(route).toContainText(liveData.startPoint.RU_city);
    await expect(route).toContainText(liveData.endPoint.RU_city);
    await expect(route.locator(".blurred-text").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Режим редактирования КП" })).toHaveCount(0);
});
