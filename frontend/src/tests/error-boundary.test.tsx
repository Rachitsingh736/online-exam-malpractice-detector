import type React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { RouteErrorBoundary } from "../components/RouteErrorBoundary";

function Boom(): React.ReactElement {
  throw new Error("Safari RangeError: invalid options combination");
}

test("route error boundary shows recovery instead of a blank screen", () => {
  const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
  render(
    <MemoryRouter>
      <RouteErrorBoundary homeTo="/teacher/dashboard">
        <Boom />
      </RouteErrorBoundary>
    </MemoryRouter>,
  );
  expect(screen.getByRole("alert")).toBeInTheDocument();
  expect(screen.getByText("This page could not be displayed")).toBeInTheDocument();
  expect(screen.getByText(/Safari RangeError/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Return to dashboard" })).toHaveAttribute("href", "/teacher/dashboard");
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  spy.mockRestore();
});
