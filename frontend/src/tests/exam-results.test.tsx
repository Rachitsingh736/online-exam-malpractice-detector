import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";
import ExamResultsPage from "../pages/teacher/ExamResultsPage";

const api = vi.fn();
vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return { ...actual, api: (...args: unknown[]) => api(...args) };
});

test("results table shows behavioral review when ML is below threshold", async () => {
  api.mockResolvedValue({
    exam: { title: "DBMS", status: "PUBLISHED", results_released: false },
    summary: { assigned: 1, submitted: 1, in_progress: 0, not_started: 0, behavioral_review: 1, ml_review: 0, manual_pending: 1 },
    attempts: [
      {
        student_id: "s1",
        student_name: "Vihaan Reddy",
        enrollment_number: "MCA26008",
        attempt_id: "a1",
        status: "SUBMITTED",
        obtained_marks: 4,
        total_marks: 20,
        model_score: 35.94,
        review_flag: false,
        review_status: "PENDING",
        tab_away_events: 7,
        submitted_at: "2026-11-13T12:00:00Z",
        review_alert: {
          code: "BEHAVIORAL_REVIEW_REQUIRED",
          display_code: "BEHAVIORAL_REVIEW_REQUIRED",
          label: "Behavioral review required",
          ml_review_required: false,
        },
      },
    ],
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/teacher/exams/e1/results"]}>
        <Routes>
          <Route path="/teacher/exams/:examId/results" element={<ExamResultsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Vihaan Reddy")).toBeInTheDocument();
  expect(screen.getAllByText("Behavioral review required").length).toBeGreaterThan(0);
  expect(screen.getByText("35.94")).toBeInTheDocument();
  expect(screen.getByText("4/20")).toBeInTheDocument();
  expect(screen.getByText("7")).toBeInTheDocument();
  expect(screen.getAllByText("Not reviewed").length).toBeGreaterThan(0);
  expect(screen.queryByText("Needs review")).not.toBeInTheDocument();
});
