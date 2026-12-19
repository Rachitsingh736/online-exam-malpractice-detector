import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, vi } from "vitest";
import StudentDashboard from "../pages/student/StudentDashboard";
import StudentCoursesPage from "../pages/student/StudentCoursesPage";

const api = vi.fn();

vi.mock("../lib/api", () => ({
  api: (...args: unknown[]) => api(...args),
}));

function wrap(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => api.mockReset());

test("dashboard shows start for available exams and not for drafts counted elsewhere", async () => {
  api.mockResolvedValue({
    courses: 1,
    available: 1,
    scheduled: 1,
    in_progress: 0,
    submitted: 0,
    closed: 1,
    exams: [
      {
        exam_id: "open",
        title: "CSA Available Quiz",
        course_code: "24M11CA115",
        teacher_name: "Demo Faculty CSA",
        duration_minutes: 25,
        category: "available",
        can_start: true,
        can_resume: false,
        attempt_status: "NOT_STARTED",
        availability_start_at: "2026-11-12T12:00:00Z",
        availability_end_at: "2026-11-19T12:00:00Z",
      },
      {
        exam_id: "later",
        title: "CSA Upcoming Quiz",
        course_code: "24M11CA115",
        duration_minutes: 20,
        category: "upcoming",
        can_start: false,
        attempt_status: "NOT_STARTED",
        availability_start_at: "2026-12-01T08:00:00Z",
        availability_end_at: "2026-12-02T08:00:00Z",
      },
    ],
    course_cards: [{ id: "off1", offering_id: "off1", course_id: "csa", code: "24M11CA115", title: "Computer System Architecture", exam_count: 2 }],
  });
  wrap(<StudentDashboard />);
  expect(await screen.findByRole("link", { name: "Start exam" })).toHaveAttribute("href", "/student/exams/open/instructions");
  expect(screen.getAllByText("Upcoming").length).toBeGreaterThan(0);
  expect(screen.queryByText("No exams assigned")).not.toBeInTheDocument();
});

test("course cards link to the course exam list and use student-visible counts", async () => {
  api.mockResolvedValue([
    {
      id: "off1",
      offering_id: "off1",
      course_id: "csa",
      code: "24M11CA115",
      title: "Computer System Architecture",
      exam_count: 1,
      program: "MCA",
      semester: "Semester I",
      section: "MCA-1A",
      academic_year: "2026–2027",
      teachers: ["Demo Faculty CSA"],
    },
  ]);
  wrap(<StudentCoursesPage />);
  const card = await screen.findByRole("link", { name: /Computer System Architecture/i });
  expect(card).toHaveAttribute("href", "/student/courses/off1");
  expect(screen.getByText("1 exam(s) you can access")).toBeInTheDocument();
});
