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

test("student starts a 20-minute exam and it does not auto-submit", async ({ page }) => {
  await login(page, "teacher.dbms@demo.local", process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Teaching workspace" })).toBeVisible({ timeout: 20_000 });

  const courses = await api(page, "/api/teacher/courses");
  expect(Array.isArray(courses) && courses.length).toBeTruthy();
  const courseId = courses[0].id;
  const roster = await api(page, `/api/teacher/courses/${courseId}/students`);
  const student = roster.find((s: { email: string }) => s.email === "student.a@demo.local") || roster[0];
  expect(student, "roster must include an enrolled student").toBeTruthy();

  const qids: string[] = [];
  for (let i = 0; i < 20; i += 1) {
    const q = await api(page, "/api/teacher/questions", {
      method: "POST",
      data: {
        text: `E2E question ${i + 1} about item ${i}?`,
        topic: "E2E",
        difficulty: "Easy",
        marks: 1,
        course_id: courseId,
        options: [
          { text: `Q${i}-A`, is_correct: false },
          { text: `Q${i}-B`, is_correct: true },
          { text: `Q${i}-C`, is_correct: false },
          { text: `Q${i}-D`, is_correct: false },
        ],
      },
    });
    qids.push(q.id);
  }
  const exam = await api(page, "/api/teacher/exams", {
    method: "POST",
    data: {
      title: `E2E 20-min ${Date.now()}`,
      duration_minutes: 20,
      instructions: "Browser lifecycle check",
      course_id: courseId,
      question_ids: qids,
    },
  });
  await api(page, `/api/teacher/exams/${exam.id}/assign`, {
    method: "POST",
    data: { student_ids: [student.id], assignment_policy: "SELECTED" },
  });
  await api(page, `/api/teacher/exams/${exam.id}/publish`, { method: "POST", data: {} });

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible({ timeout: 15000 });
  await login(page, "student.a@demo.local", process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Your examinations" })).toBeVisible({ timeout: 20_000 });
  const card = page.locator(".card").filter({ has: page.getByText(exam.title, { exact: true }) });
  const link = card.getByRole("link", { name: "Start exam" });
  await expect(link).toBeVisible();
  await link.press("Enter");
  await expect(page.getByRole("heading", { name: exam.title, exact: true })).toBeVisible();
  const start = page.getByRole("button", { name: /Start exam/i });
  await expect(start).toBeVisible();
  await expect(start).toBeEnabled();
  await start.press("Enter");
  await expect(page.getByText("Submission received")).toHaveCount(0);
  await expect(page.getByText(/Question 1 of 20/)).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("header .font-mono")).not.toHaveText("--:--");
  await page.waitForTimeout(5000);
  await expect(page.getByText("Submission received")).toHaveCount(0);
  await expect(page.getByText(/Question 1 of 20/)).toBeVisible();
  const firstPrompt = await page.locator("h2").first().innerText();
  await page.reload();
  await expect(page.getByText(/Question 1 of 20/)).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("h2").first()).toHaveText(firstPrompt);
});

test("teacher cannot enter a student attempt route", async ({ page }) => {
  await login(page, "teacher.dbms@demo.local", process.env.EXAM_E2E_PASSWORD!);
  await expect(page.getByRole("heading", { name: "Teaching workspace" })).toBeVisible({ timeout: 15000 });
  await page.goto("/student/attempts/invalid-ref");
  await expect(page.getByText("403")).toBeVisible();
});
