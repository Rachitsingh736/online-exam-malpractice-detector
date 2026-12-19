import { expect, test } from "@playwright/test";

test("teacher login reaches dashboard", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("teacher@demo.local");
  await page.getByLabel("Password").fill(process.env.EXAM_E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Overview")).toBeVisible({ timeout: 15_000 });
});

test("student cannot open teacher routes", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("student.a@demo.local");
  await page.getByLabel("Password").fill(process.env.EXAM_E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Your examinations" })).toBeVisible({ timeout: 15_000 });
  await page.goto("/teacher/dashboard");
  await expect(page.getByText("403")).toBeVisible();
});
