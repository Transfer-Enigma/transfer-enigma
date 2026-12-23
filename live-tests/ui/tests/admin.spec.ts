import { Page } from "@playwright/test";

import { test, expect } from "@playwright/test";
import { adminCredentials } from "./helpers/seed";

function uniqueSuffix(): string {
    return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
}

async function loginAdminUi(page: Page) {
    await page.goto("/admin/login");
    await expect(page.getByRole("heading", { name: "Авторизация" })).toBeVisible();
    await page.locator('input[name="login"]').fill(adminCredentials.login);
    await page.locator('input[name="password"]').fill(adminCredentials.password);
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page).toHaveURL(/\/admin\/dashboard$/);
    await expect(page.getByRole("link", { name: "Панель инструментов" })).toBeVisible();
}

test("admin login rejects wrong password and accepts valid credentials", async ({ page }) => {
    await page.goto("/admin/login");
    await page.locator('input[name="login"]').fill(adminCredentials.login);
    await page.locator('input[name="password"]').fill("wrong-password");
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page.locator(".error-message")).toContainText("Неверное имя пользователя или пароль");

    await page.locator('input[name="password"]').fill(adminCredentials.password);
    await page.getByRole("button", { name: "Войти" }).click();
    await expect(page).toHaveURL(/\/admin\/dashboard$/);

    await page.getByRole("button", { name: "Выйти" }).click();
    await expect(page).toHaveURL(/\/admin\/login$/);
});

test("admin manages a setting through the UI", async ({ page }) => {
    const suffix = uniqueSuffix();
    const group = `ui-live-${suffix}`;
    const name = `ui-setting-${suffix}`;
    const initialValue = `value-${suffix}`;
    const updatedValue = `updated-${suffix}`;

    await loginAdminUi(page);
    await page.getByRole("link", { name: "Настройки" }).click();
    await expect(page).toHaveURL(/\/admin\/settings$/);
    await expect(page.getByRole("heading", { name: "Настройки" })).toBeVisible();

    const lockedRow = page.locator("tbody tr").filter({ hasText: "feature-flag" }).first();
    await expect(lockedRow).toContainText("🔒");
    await expect(lockedRow.getByRole("button", { name: "Удалить" })).toHaveCount(0);

    const form = page.locator("form").nth(1);
    await form.locator('label:has-text("Group") input').fill(group);
    await form.locator('label:has-text("Name") input').fill(name);
    await form.locator('label:has-text("Description") input').fill("UI live test setting");
    await form.locator('label:has-text("Type") select').selectOption("STRING");
    await form.locator('label:has-text("Value") input').fill(initialValue);
    await form.getByRole("button", { name: "Добавить" }).click();

    await expect(page.locator(".message.success")).toContainText("Настройка создана");
    const row = page.locator("tbody tr").filter({ hasText: group });
    await expect(row).toContainText(name);
    await expect(row).toContainText(initialValue);

    await row.getByRole("button", { name: "Изменить" }).click();
    await form.locator('label:has-text("Value") input').fill(updatedValue);
    await form.getByRole("button", { name: "Сохранить" }).click();
    await expect(page.locator(".message.success")).toContainText("Настройка обновлена");
    await expect(page.locator("tbody tr").filter({ hasText: group })).toContainText(updatedValue);

    page.once("dialog", dialog => dialog.accept());
    await page.locator("tbody tr").filter({ hasText: group }).getByRole("button", { name: "Удалить" }).click();
    await expect(page.locator(".message.success")).toContainText("Настройка удалена");
    await expect(page.locator("tbody tr").filter({ hasText: group })).toHaveCount(0);
});

test("admin manages a demo guest through the UI", async ({ page }) => {
    const suffix = uniqueSuffix();
    const uid = `ui-demo-${suffix}`;

    await loginAdminUi(page);
    await page.getByRole("link", { name: "Демо-ссылки" }).click();
    await expect(page).toHaveURL(/\/admin\/demo-guests$/);
    await expect(page.getByRole("heading", { name: "Демо-ссылки" })).toBeVisible();

    const form = page.locator("form").first();
    await form.locator('label:has-text("UID") input').first().fill(uid);
    await form.locator('button[type="submit"]').click();
    await expect(page.locator(".message.success")).toContainText("Демо-пользователь создан");

    const row = page.locator("tbody tr").filter({ hasText: uid });
    await expect(row).toContainText(`/demo/${uid}`);

    page.once("dialog", dialog => dialog.accept());
    await row.getByRole("button", { name: "Удалить" }).click();
    await expect(page.locator(".message.success")).toContainText("Демо-пользователь удалён");
    await expect(page.locator("tbody tr").filter({ hasText: uid })).toHaveCount(0);
});

test("admin manages a point synonym through the UI", async ({ page }) => {
    const suffix = uniqueSuffix();
    const origin = `UI Origin ${suffix}`;

    await loginAdminUi(page);
    await page.getByRole("link", { name: "Синонимы точек" }).click();
    await expect(page).toHaveURL(/\/admin\/point-synonyms$/);
    await expect(page.getByRole("heading", { name: "Синонимы точек" })).toBeVisible();

    const form = page.locator("form").first();
    await form.locator('label:has-text("Язык") select').selectOption("EN");
    await form.locator('label:has-text("Оригинал") input').fill(origin);
    await form.locator('label:has-text("Синонимы") textarea').fill(`UI Alias A ${suffix}\nUI Alias B ${suffix}`);
    await form.locator('label:has-text("Применение") select').selectOption("SEARCH");
    await form.locator('button[type="submit"]').click();

    const row = page.locator("tbody tr").filter({ hasText: origin });
    await expect(row).toContainText(`UI Alias A ${suffix}, UI Alias B ${suffix}`);

    page.once("dialog", dialog => dialog.accept());
    await row.getByRole("button", { name: "Удалить" }).click();
    await expect(page.locator("tbody tr").filter({ hasText: origin })).toHaveCount(0);
});

test("admin sees cache policies and can invalidate one", async ({ page }) => {
    await loginAdminUi(page);
    await page.getByRole("link", { name: "Кэш" }).click();
    await expect(page).toHaveURL(/\/admin\/cache$/);
    await expect(page.getByRole("heading", { name: "Кэш" })).toBeVisible();

    const firstRow = page.locator("tbody tr").first();
    await expect(firstRow).toBeVisible();
    page.once("dialog", dialog => dialog.accept());
    await firstRow.getByRole("button", { name: "Инвалидировать" }).click();
    await expect(page.locator(".message.success")).toContainText("очищен");
});

test("admin data import page exposes import and backup controls", async ({ page }) => {
    await loginAdminUi(page);
    await page.getByRole("link", { name: "Загрузка данных" }).click();
    await expect(page).toHaveURL(/\/admin\/data-import$/);
    await expect(page.getByRole("heading", { name: "Загрузка данных" })).toBeVisible();

    await expect(page.getByRole("button", { name: "Обновить из Google Sheets" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Обновить из XLSX файла" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Создать резервную копию" })).toBeVisible();
    await expect(page.locator('input[type="file"]')).toHaveCount(2);
});
