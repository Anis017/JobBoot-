import { expect, test } from "@playwright/test";

test("landing page loads", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/JobBoot/);
});

test("register flow lands on dashboard", async ({ page }) => {
  const unique = Date.now();
  await page.goto("/register");
  await page.fill("#register-email", `e2e-${unique}@example.com`);
  await page.fill("#register-password", "Password123!");
  await page.fill("#register-fullname", "E2E User");
  await page.click('button[type="submit"]');
  await page.waitForURL("**/dashboard", { timeout: 15000 });
  await expect(page.getByText("Plan").first()).toBeVisible();
});

test("login with wrong password shows an error", async ({ page }) => {
  await page.goto("/login");
  await page.fill("#login-email", "nobody-e2e@example.com");
  await page.fill("#login-password", "WrongPass123!");
  await page.click('button[type="submit"]');
  await expect(page.locator('[role="alert"]')).toBeVisible({ timeout: 10000 });
});
