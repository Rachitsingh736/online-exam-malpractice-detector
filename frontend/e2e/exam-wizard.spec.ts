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

async function api(page: Page, path: string, options: { method?: string; data?: unknown } = {}) {
  const token = await csrf(page);
  const res = await page.request.fetch(path, {
    method: options.method || "GET",
    headers: options.data ? { "Content-Type": "application/json", "X-CSRF-Token": token } : { "X-CSRF-Token": token },
    data: options.data ? JSON.stringify(options.data) : undefined,
  });
  const body = await res.json().catch(() => null);
  expect(res.ok(), `${path} ${res.status()} ${JSON.stringify(body)}`).toBeTruthy();
  return body;
}

function failOnPageError(page: Page) {
  page.on("pageerror", (error) => {
    throw new Error(`Uncaught application exception: ${error.message}`);
  });
}

test("step 2 continue renders step 3 after selecting 10 questions with a schedule", async ({ page }) => {
  failOnPageError(page);
  await login(page, "teacher.dbms@demo.local", process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Teaching workspace" })).toBeVisible({ timeout: 20_000 });

  const courses = await api(page, "/api/teacher/courses");
  const course = courses.find((row: { code: string }) => row.code === "DBMS") || courses[0];
  expect(course, "DBMS course must exist").toBeTruthy();
  const stamp = Date.now();
  for (let i = 0; i < 10; i += 1) {
    await api(page, "/api/teacher/questions", {
      method: "POST",
      data: {
        text: `ON DELETE CASCADE wizard ${stamp} ${i + 1}?`,
        topic: "DBMS",
        difficulty: "Easy",
        marks: 2,
        course_id: course.id,
        options: [
          { text: "A", is_correct: false },
          { text: "B", is_correct: true },
          { text: "C", is_correct: false },
          { text: "D", is_correct: false },
        ],
      },
    });
  }

  await page.goto("/teacher/exams/new");
  await expect(page.getByText("3. Review & save")).toBeVisible();
  await page.getByLabel("Exam title").fill("DBMS");
  const offering = page.getByLabel("Subject and course offering");
  const subject = page.getByLabel("Subject");
  if (await offering.count()) {
    const value = await offering.locator("option").nth(1).getAttribute("value");
    await offering.selectOption(value || { index: 1 });
  } else {
    await subject.selectOption(course.id);
  }
  await page.getByLabel("Opening time").fill("2026-11-13T12:30");
  await page.getByLabel("Closing time").fill("2026-11-14T23:40");
  await page.getByLabel("Duration (minutes)").fill("25");
  await page.getByPlaceholder("Exam instructions").fill("please read full instruction");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("button", { name: "Select all eligible questions" })).toBeVisible({ timeout: 15_000 });
  const boxes = page.getByRole("checkbox", { name: new RegExp(`ON DELETE CASCADE wizard ${stamp}`) });
  await expect(boxes).toHaveCount(10);
  for (let i = 0; i < 10; i += 1) await boxes.nth(i).check();
  await expect(page.getByText("Selected: 10")).toBeVisible();
  await expect(page.getByText("Total marks: 20")).toBeVisible();
  await page.getByRole("button", { name: "Continue" }).click();
  const review = page.getByTestId("exam-review");
  await expect(review).toBeVisible();
  await expect(page.getByRole("heading", { name: "Review & save" })).toBeVisible();
  await expect(review).toContainText("DBMS");
  await expect(review).toContainText("Questions:");
  await expect(review).toContainText("20");
  await expect(review).toContainText("25 minutes");
  await expect(page.getByRole("button", { name: "Sign out" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Save draft and assign students" })).toBeVisible();
});
