import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, vi } from "vitest";
import AdminPage from "../pages/teacher/AdminPage";
import CoursesPage from "../pages/teacher/CoursesPage";

const api = vi.fn();

vi.mock("../lib/api", () => ({
  api: (...args: unknown[]) => api(...args),
}));

vi.mock("../lib/auth", () => ({
  useAuth: () => ({ user: { role: "ADMIN", full_name: "Admin", email: "admin@example.com" } }),
}));

function renderWithClient(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

beforeEach(() => {
  api.mockReset();
});

test("assignment API failure is shown", async () => {
  api.mockImplementation((path: string) => {
    if (path === "/api/admin/teachers") {
      return Promise.resolve([{ id: "t1", full_name: "Demo Teacher", email: "teacher@demo.local", is_active: true, activation_status: "ACTIVE", courses: [] }]);
    }
    if (path === "/api/admin/courses") {
      return Promise.resolve([{ id: "c1", code: "ML", title: "Machine Learning" }]);
    }
    return Promise.reject(new Error("Course assignment was rejected"));
  });
  renderWithClient(<AdminPage />);
  await screen.findByRole("option", { name: "Demo Teacher" });
  fireEvent.change(screen.getByLabelText("Teacher account"), { target: { value: "t1" } });
  fireEvent.change(screen.getByLabelText("Course offering"), { target: { value: "c1" } });
  fireEvent.click(screen.getByRole("button", { name: "Assign" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Course assignment was rejected");
});

test("successful assignment tells the administrator and refreshes the list", async () => {
  let assigned = false;
  api.mockImplementation((path: string, options?: RequestInit) => {
    if (path === "/api/admin/teachers") {
      return Promise.resolve([
        {
          id: "t1",
          full_name: "Demo Teacher",
          email: "teacher@demo.local",
          is_active: true,
          activation_status: "ACTIVE",
          courses: assigned ? [{ id: "c1", code: "ML", title: "Machine Learning" }] : [],
        },
      ]);
    }
    if (path === "/api/admin/courses") return Promise.resolve([{ id: "c1", code: "ML", title: "Machine Learning" }]);
    if (options?.method === "POST") {
      assigned = true;
      return Promise.resolve({ status: "assigned", teacher_name: "Demo Teacher", course_code: "ML", course_title: "Machine Learning" });
    }
    return Promise.resolve([]);
  });
  renderWithClient(<AdminPage />);
  await screen.findByText(/No courses assigned/i);
  fireEvent.change(screen.getByLabelText("Teacher account"), { target: { value: "t1" } });
  fireEvent.change(screen.getByLabelText("Course offering"), { target: { value: "c1" } });
  fireEvent.click(screen.getByRole("button", { name: "Assign" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Assigned Demo Teacher to ML — Machine Learning.");
  await waitFor(() => expect(screen.getByRole("button", { name: "Remove" })).toBeInTheDocument());
  expect(screen.queryByText(/No courses assigned/i)).not.toBeInTheDocument();
});

test("teacher without a course sees the administrator message", async () => {
  api.mockImplementation((path: string) => {
    if (path === "/api/teacher/courses") return Promise.resolve([]);
    return Promise.resolve([]);
  });
  renderWithClient(<CoursesPage />);
  expect(await screen.findByText("No courses assigned")).toBeInTheDocument();
  expect(screen.getByText(/administrator must assign a course/i)).toBeInTheDocument();
});
