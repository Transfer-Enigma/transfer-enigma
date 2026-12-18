import { expect, Page } from "@playwright/test";

import { adminCredentials, QualitySeededData } from "./seed";

export async function loginAdminUi(page: Page): Promise<void> {
    await page.goto("/admin/login");
    await expect(page.getByRole("heading", { name: "Авторизация" })).toBeVisible();
    await page.locator('input[name="login"]').fill(adminCredentials.login);
    await page.locator('input[name="password"]').fill(adminCredentials.password);
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page).toHaveURL(/\/admin\/dashboard$/);
    await expect(page.getByRole("link", { name: "Панель инструментов" })).toBeVisible();
}

export async function openPointDropdownOption(page: Page, label: string, search: string, optionText: string) {
    const input = page.getByLabel(label);
    await input.click();
    await input.fill(search);
    const option = page.locator(".autocomplete-item").filter({ hasText: optionText }).first();
    await expect(option).toBeVisible();
    await option.click();
}

export async function fillCalculatorAndSubmit(page: Page, data: QualitySeededData): Promise<void> {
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
