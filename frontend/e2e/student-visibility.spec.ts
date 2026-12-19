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

test("enrolled student can start and submit an all-enrolled exam by keyboard", async ({ page }) => {
  await login(page, "teacher.dbms@demo.local", process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Teaching workspace" })).toBeVisible({ timeout: 20_000 });
  const courses = await api(page, "/api/teacher/courses");
  const courseId = courses[0].id;
  const roster = await api(page, `/api/teacher/courses/${courseId}/students`);
  const student = roster.find((s: { email: string }) => s.email === "student.a@demo.local") || roster[0];
  const question = await api(page, "/api/teacher/questions", {
    method: "POST",
    data: {
      text: `Visibility question ${Date.now()}?`,
      topic: "E2E",
      difficulty: "Easy",
      marks: 1,
      course_id: courseId,
      options: [
        { text: "A", is_correct: false },
        { text: "B", is_correct: true },
        { text: "C", is_correct: false },
        { text: "D", is_correct: false },
      ],
    },
  });
  const exam = await api(page, "/api/teacher/exams", {
    method: "POST",
    data: {
      title: `Visibility ${Date.now()}`,
      duration_minutes: 20,
      course_id: courseId,
      question_ids: [question.id],
      assignment_policy: "ALL_ENROLLED",
    },
  });
  await api(page, `/api/teacher/exams/${exam.id}/assign`, {
    method: "POST",
    data: { student_ids: [], assignment_policy: "ALL_ENROLLED" },
  });
  await api(page, `/api/teacher/exams/${exam.id}/publish`, { method: "POST", data: {} });

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible({ timeout: 15000 });
  await login(page, student.email, process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Your examinations" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(exam.title)).toBeVisible();
  const card = page.locator(".card").filter({ has: page.getByText(exam.title, { exact: true }) });
  const link = card.getByRole("link", { name: "Start exam" });
  await expect(link).toBeVisible();
  await link.press("Enter");
  await expect(page.getByRole("heading", { name: exam.title, exact: true })).toBeVisible();
  const start = page.getByRole("button", { name: /Start exam/i });
  await expect(start).toBeVisible();
  await expect(start).toBeEnabled();
  await start.press("Enter");
  await expect(page.getByText(/Question 1 of/)).toBeVisible({ timeout: 15_000 });
  const option = page.getByRole("button", { name: /^A\./ }).first();
  await expect(option).toBeVisible();
  await expect(option).toBeEnabled();
  await option.press("Space");
  await expect(option).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  const submit = page.getByRole("button", { name: "Submit", exact: true });
  await expect(submit).toBeEnabled();
  await submit.press("Enter");
  const confirm = page.getByRole("button", { name: "Submit now" });
  await expect(confirm).toBeVisible();
  await expect(confirm).toBeEnabled();
  await confirm.press("Enter");
  await expect(page.getByRole("heading", { name: "Submission received" })).toBeVisible({ timeout: 20_000 });
});
