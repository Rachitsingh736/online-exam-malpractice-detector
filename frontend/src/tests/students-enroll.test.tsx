import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, vi } from "vitest";
import StudentsPage from "../pages/teacher/StudentsPage";

const api = vi.fn();

vi.mock("../lib/api", () => ({
  api: (...args: unknown[]) => api(...args),
}));

function renderWithClient(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string) => {
    if (path === "/api/teacher/courses") return Promise.resolve([{ id: "c1", code: "DS", title: "Data Structures" }]);
    if (path === "/api/teacher/offerings") return Promise.resolve([]);
    if (typeof path === "string" && path.startsWith("/api/teacher/students/identity")) {
      return Promise.resolve({
        status: "match",
        student: { full_name: "Rahul Kumar", email: "rahul@example.com", enrollment_number: "MCA2026001", offering_status: null, pending_activation: true },
      });
    }
    if (typeof path === "string" && path.startsWith("/api/teacher/students")) return Promise.resolve([]);
    if (path === "/api/teacher/students/imports") return Promise.resolve([]);
    return Promise.resolve([]);
  });
});

test("add existing student enrolls without a second invitation message", async () => {
  api.mockImplementation((path: string, options?: { method?: string }) => {
    if (path === "/api/teacher/courses") return Promise.resolve([{ id: "c1", code: "DS", title: "Data Structures" }]);
    if (path === "/api/teacher/offerings") return Promise.resolve([]);
    if (typeof path === "string" && path.startsWith("/api/teacher/students/identity")) {
      return Promise.resolve({
        status: "match",
        student: { full_name: "Rahul Kumar", email: "rahul@example.com", enrollment_number: "MCA2026001", pending_activation: true },
      });
    }
    if (path === "/api/teacher/students/enroll-existing") {
      return Promise.resolve({ outcome: "enrolled", activation: "already_pending", enrolled: 1, created: false });
    }
    if (typeof path === "string" && path.startsWith("/api/teacher/students")) return Promise.resolve([]);
    if (path === "/api/teacher/students/imports") return Promise.resolve([]);
    return Promise.resolve([]);
  });
  renderWithClient(<StudentsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Add / Enroll student" }));
  fireEvent.click(screen.getByLabelText("DS"));
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "rahul@example.com" } });
  fireEvent.click(screen.getByRole("button", { name: "Find existing student" }));
  await screen.findByText(/Rahul Kumar/);
  fireEvent.click(screen.getByRole("button", { name: "Enroll in selected course" }));
  await waitFor(() => {
    expect(screen.getByText(/activation invitation is still pending/i)).toBeInTheDocument();
  });
});

test("identity conflict is shown", async () => {
  api.mockImplementation((path: string) => {
    if (path === "/api/teacher/courses") return Promise.resolve([{ id: "c1", code: "DS", title: "Data Structures" }]);
    if (path === "/api/teacher/offerings") return Promise.resolve([]);
    if (typeof path === "string" && path.startsWith("/api/teacher/students/identity")) {
      return Promise.resolve({ status: "conflict", detail: "That email and enrollment number belong to different student records. An administrator must reconcile them." });
    }
    if (typeof path === "string" && path.startsWith("/api/teacher/students")) return Promise.resolve([]);
    if (path === "/api/teacher/students/imports") return Promise.resolve([]);
    return Promise.resolve([]);
  });
  renderWithClient(<StudentsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Add / Enroll student" }));
  fireEvent.click(screen.getByRole("button", { name: "Find existing student" }));
  await screen.findByText(/different student records/i);
});
