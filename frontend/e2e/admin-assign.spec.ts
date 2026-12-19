import { expect, test } from "@playwright/test";

test("admin sees confirmation when assigning an existing course", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("admin@demo.local");
  await page.getByLabel("Password").fill(process.env.EXAM_E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Administrator" })).toBeVisible({ timeout: 15_000 });
  await page.getByLabel("Teacher account").selectOption({ label: "Demo Teacher" });
  await page.getByLabel("Course offering").selectOption({ label: "ML — Machine Learning" });
  await page.getByRole("button", { name: "Assign" }).click();
  await expect(page.getByRole("status")).toContainText(/already assigned to ML|Assigned Demo Teacher to ML/i);
  await expect(page.getByText("ML — Machine Learning").first()).toBeVisible();
});
