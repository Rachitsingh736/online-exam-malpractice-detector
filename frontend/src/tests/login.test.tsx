import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LoginPage from "../pages/auth/LoginPage";
import { AuthProvider } from "../lib/auth";

test("login form does not publish demo passwords or course chips", async () => {
  await act(async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AuthProvider>
            <LoginPage />
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
  });
  expect(screen.getByRole("heading", { name: /Sign in/i })).toBeInTheDocument();
  expect(screen.queryByText(/teacher@demo.local/)).not.toBeInTheDocument();
  expect(screen.queryByText(/DemoTeacher123/)).not.toBeInTheDocument();
  expect(screen.queryByText("DBMS")).not.toBeInTheDocument();
  expect(screen.getByLabelText(/Email address/i)).toHaveValue("");
});
