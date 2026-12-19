import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, vi } from "vitest";
import ExamFormPage from "../pages/teacher/ExamFormPage";
import { ApiError } from "../lib/api";

const api = vi.fn();

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...actual,
    api: (...args: unknown[]) => api(...args),
  };
});

const csaOffering = {
  id: "off-a",
  course_id: "csa",
  course_code: "24M11CA115",
  course_title: "Computer System Architecture",
  program: "MCA",
  semester: "Semester I",
  section: "A",
  academic_year: "2026–2027",
  label: "24M11CA115 / MCA / Semester I / A / 2026–2027",
};
const dbmsOffering = {
  id: "off-db",
  course_id: "dbms",
  course_code: "DBMS",
  course_title: "Database Management Systems",
  program: "MCA",
  semester: "Semester I",
  section: "A",
  academic_year: "2026–2027",
  label: "DBMS / MCA / Semester I / A / 2026–2027",
};
const csaQuestion = {
  id: "00000000000040008000000000000001",
  text: "A hazard in a pipeline is:",
  marks: 2,
  topic: "Pipelining",
  difficulty: "Medium",
  course_id: "csa",
  archived: false,
  owned: true,
};
const otherCsa = { id: "csa-2", text: "What is a pipeline?", marks: 2, topic: "Pipelining", difficulty: "Easy", course_id: "csa", archived: false };
const dbmsQuestion = { id: "dbms-1", text: "What is a transaction?", marks: 2, topic: "SQL", difficulty: "Easy", course_id: "dbms", archived: false };

function renderWizard(node: ReactNode = <ExamFormPage />) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/teacher/exams/new"]}>
        <Routes>
          <Route path="/teacher/exams/new" element={node} />
          <Route path="/teacher/exams/:examId/assign" element={<div>Assignment workspace</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string) => {
    if (path === "/api/teacher/courses") {
      return Promise.resolve([
        { id: "csa", code: "24M11CA115", title: "Computer System Architecture" },
        { id: "dbms", code: "DBMS", title: "Database Management Systems" },
      ]);
    }
    if (path === "/api/teacher/offerings") return Promise.resolve([csaOffering, dbmsOffering]);
    if (typeof path === "string" && path.startsWith("/api/teacher/questions")) {
      if (path.includes("course_id=dbms")) return Promise.resolve([dbmsQuestion]);
      return Promise.resolve([csaQuestion, otherCsa]);
    }
    return Promise.resolve([]);
  });
});

test("changing offerings drops incompatible selected questions", async () => {
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-a" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "CSA Demo Exam" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText("A hazard in a pipeline is:");
  fireEvent.click(screen.getByRole("checkbox", { name: /A hazard in a pipeline is:/i }));
  expect(screen.getByText(/Selected: 1/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  fireEvent.change(screen.getByLabelText("Subject and course offering"), { target: { value: "off-db" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText("What is a transaction?");
  expect(screen.queryByText("A hazard in a pipeline is:")).not.toBeInTheDocument();
  expect(screen.getByText(/Selected: 0/)).toBeInTheDocument();
});

test("back and continue keep a valid CSA selection", async () => {
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-a" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "CSA Demo Exam" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText("A hazard in a pipeline is:");
  fireEvent.click(screen.getByRole("checkbox", { name: /A hazard in a pipeline is:/i }));
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByText("CSA Demo Exam")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(screen.getByRole("checkbox", { name: /A hazard in a pipeline is:/i })).toBeChecked();
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByText(/Questions:/)).toBeInTheDocument();
  expect(screen.getByText("1")).toBeInTheDocument();
});

test("save error shows review action instead of a raw question id", async () => {
  api.mockImplementation((path: string, options?: { method?: string }) => {
    if (path === "/api/teacher/courses") {
      return Promise.resolve([{ id: "csa", code: "24M11CA115", title: "Computer System Architecture" }]);
    }
    if (path === "/api/teacher/offerings") return Promise.resolve([csaOffering]);
    if (typeof path === "string" && path.startsWith("/api/teacher/questions")) return Promise.resolve([csaQuestion, otherCsa]);
    if (path === "/api/teacher/exams" && options?.method === "POST") {
      return Promise.reject(
        new ApiError(400, "A selected question has been archived and cannot be added to a new exam. Affected question: A hazard in a pipeline is:", {
          code: "QUESTION_NOT_ELIGIBLE",
          reason: "archived",
          questionId: "00000000000040008000000000000001",
          questionTitle: "A hazard in a pipeline is:",
        }),
      );
    }
    return Promise.resolve([]);
  });
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-a" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "CSA Demo Exam" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText("A hazard in a pipeline is:");
  fireEvent.click(screen.getByRole("button", { name: "Select all eligible questions" }));
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  fireEvent.click(screen.getByRole("button", { name: "Save draft and assign students" }));
  await screen.findByRole("alert");
  expect(screen.getByText("Question archived")).toBeInTheDocument();
  expect(screen.queryByText(/^Question 00000000000040008000000000000001 is not available$/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Review questions" }));
  expect(await screen.findByText("Select all eligible questions")).toBeInTheDocument();
});

test("continue after ten questions and a schedule renders review without crashing", async () => {
  const dbmsQuestions = Array.from({ length: 10 }, (_, i) => ({
    id: `dbms-${i + 1}`,
    text: `ON DELETE CASCADE on a foreign key: ${i + 1}`,
    marks: 2,
    topic: "SQL",
    difficulty: "Easy",
    course_id: "dbms",
    archived: false,
    owned: false,
  }));
  const incomplete = {
    ...dbmsOffering,
    id: "off-db",
    program: undefined,
    semester: "I",
    section: "MCA-1A",
    academic_year: "2026–2027",
    course_code: "24M11CA112",
    course_title: "Data Base Management Systems",
    label: "24M11CA112 / MCA / I / MCA-1A / 2026–2027",
  };
  api.mockImplementation((path: string) => {
    if (path === "/api/teacher/courses") {
      return Promise.resolve([{ id: "dbms", code: "24M11CA112", title: "Data Base Management Systems" }]);
    }
    if (path === "/api/teacher/offerings") return Promise.resolve([incomplete]);
    if (typeof path === "string" && path.startsWith("/api/teacher/questions")) return Promise.resolve(dbmsQuestions);
    return Promise.resolve([]);
  });
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-db" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "DBMS" } });
  fireEvent.change(screen.getByLabelText("Opening time"), { target: { value: "2026-11-13T12:30" } });
  fireEvent.change(screen.getByLabelText("Closing time"), { target: { value: "2026-11-14T23:40" } });
  fireEvent.change(screen.getByLabelText("Duration (minutes)"), { target: { value: "25" } });
  fireEvent.change(screen.getByPlaceholderText("Exam instructions"), { target: { value: "please read full instruction" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByRole("checkbox", { name: /ON DELETE CASCADE on a foreign key: 1\b/ });
  fireEvent.click(screen.getByRole("button", { name: "Select all eligible questions" }));
  expect(screen.getByText(/Selected: 10/)).toBeInTheDocument();
  expect(screen.getByText(/Total marks: 20/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByTestId("exam-review")).toBeInTheDocument();
  expect(screen.getByText("Review & save")).toBeInTheDocument();
  expect(screen.getByText("24M11CA112 — Data Base Management Systems")).toBeInTheDocument();
  expect(screen.getByText("MCA-1A")).toBeInTheDocument();
  expect(screen.getByText("25 minutes")).toBeInTheDocument();
  expect(screen.getByText("please read full instruction")).toBeInTheDocument();
});

test("closing time before opening time keeps the teacher on step 1", async () => {
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-a" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "CSA Demo Exam" } });
  fireEvent.change(screen.getByLabelText("Opening time"), { target: { value: "2026-11-14T23:40" } });
  fireEvent.change(screen.getByLabelText("Closing time"), { target: { value: "2026-11-13T12:30" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByText("Closing time must be after opening time.")).toBeInTheDocument();
  expect(screen.getByLabelText("Exam title")).toBeInTheDocument();
  expect(screen.queryByTestId("exam-review")).not.toBeInTheDocument();
});

test("continue without an offering stays on exam details", async () => {
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Exam title"), { target: { value: "DBMS" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByText("Enter a title and choose a course offering assigned to you.")).toBeInTheDocument();
  expect(screen.queryByText("Select all eligible questions")).not.toBeInTheDocument();
});

test("continue with no remaining eligible questions stays on step 2", async () => {
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-a" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "CSA Demo Exam" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText("A hazard in a pipeline is:");
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByText("Select at least one eligible question.")).toBeInTheDocument();
  expect(screen.queryByTestId("exam-review")).not.toBeInTheDocument();
});

test("repeated save clicks post one draft", async () => {
  api.mockImplementation((path: string, options?: { method?: string }) => {
    if (path === "/api/teacher/courses") {
      return Promise.resolve([{ id: "csa", code: "24M11CA115", title: "Computer System Architecture" }]);
    }
    if (path === "/api/teacher/offerings") return Promise.resolve([csaOffering]);
    if (typeof path === "string" && path.startsWith("/api/teacher/questions")) return Promise.resolve([csaQuestion]);
    if (path === "/api/teacher/exams" && options?.method === "POST") {
      return Promise.resolve({ id: "exam-1", status: "DRAFT" });
    }
    return Promise.resolve([]);
  });
  renderWizard();
  fireEvent.change(await screen.findByLabelText("Subject and course offering"), { target: { value: "off-a" } });
  fireEvent.change(screen.getByLabelText("Exam title"), { target: { value: "CSA Demo Exam" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  fireEvent.click(await screen.findByRole("checkbox", { name: /A hazard in a pipeline is:/i }));
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  const save = screen.getByRole("button", { name: "Save draft and assign students" });
  fireEvent.click(save);
  fireEvent.click(save);
  await screen.findByText("Assignment workspace");
  const posts = api.mock.calls.filter((call) => call[0] === "/api/teacher/exams" && call[1]?.method === "POST");
  expect(posts.length).toBe(1);
});
