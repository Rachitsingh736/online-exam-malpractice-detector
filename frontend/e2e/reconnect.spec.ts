import { expect, test } from "@playwright/test";

test("failed answer saves survive a refresh and block submission until synced", async ({ page }, info) => {
  const student = info.project.name === "webkit" ? "b" : "c";
  await page.goto("/login");
  await page.getByLabel("Email").fill("student." + student + "@demo.local");
  await page.getByLabel("Password").fill(process.env.EXAM_E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Your examinations" })).toBeVisible({ timeout: 20000 });
  const quiz = page.getByText("ML Quiz 1", { exact: true }).locator("../..");
  await quiz.getByRole("link", { name: "Start exam" }).click();
  await page.getByRole("button", { name: "Start exam" }).click();

  const option = page.getByRole("button", { name: /^B\./ });
  const retry = page.getByRole("button", { name: /Retry save/ });
  const submit = async () => {
    await page.getByRole("button", { name: "Submit", exact: true }).click();
    await page.getByRole("button", { name: "Submit now" }).click();
  };
  // Drop answer PUTs only. The submit endpoint is still reachable.
  await page.route("**/answers/*", route => route.abort("failed"));
  await page.getByRole("button", { name: /^A\./ }).click();
  await expect(retry).toBeVisible();
  await option.click();
  await submit();
  await expect(page.getByText(/still waiting to save/)).toBeVisible();
  await page.reload();
  await expect(retry).toBeVisible();
  await expect(option).toHaveAttribute("aria-pressed", "true");
  await page.unroute("**/answers/*");
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(option).toHaveAttribute("aria-pressed", "true");
  await page.route("**/attempts/*/result", route => route.abort("failed"), { times: 1 });
  await submit();
  const retryReceipt = page.getByRole("button", { name: "Retry receipt" });
  await expect(retryReceipt).toBeVisible({ timeout: 15000 });
  await retryReceipt.click();
  await expect(page.getByRole("heading", { name: "Submission received" })).toBeVisible({ timeout: 20000 });
  expect(await page.evaluate(() => Object.keys(sessionStorage).some(key => key.startsWith("exam-pending-v1:")))).toBe(false);
});
