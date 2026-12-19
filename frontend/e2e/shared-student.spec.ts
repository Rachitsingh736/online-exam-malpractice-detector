import { expect, test, type Page } from "@playwright/test";

async function csrf(page: Page) {
  await page.request.get("/api/auth/csrf");
  const cookies = await page.context().cookies();
  return cookies.find((c) => c.name === "csrf_token")?.value || "";
}

async function login(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("teacher can retrieve their course offerings", async ({ page }) => {
  await login(page, "teacher.dbms@demo.local", process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Teaching workspace" })).toBeVisible({ timeout: 20_000 });
  const token = await csrf(page);
  const offerings = await page.request.get("/api/teacher/offerings", { headers: { "X-CSRF-Token": token } });
  expect(offerings.ok()).toBeTruthy();
});
