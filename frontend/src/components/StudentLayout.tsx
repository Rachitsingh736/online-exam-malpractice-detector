import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { clsx } from "../lib/utils";
import PasswordGate from "./PasswordGate";
import { RouteErrorBoundary } from "./RouteErrorBoundary";

const links = [
  { to: "/student/dashboard", label: "Dashboard" },
  { to: "/student/courses", label: "My Courses" },
  { to: "/student/results", label: "My Results" },
];

export default function StudentLayout() {
  const { user, logout } = useAuth();
  return (
    <PasswordGate>
      <div className="min-h-screen">
        <header className="sticky top-0 z-20 bg-white/80 backdrop-blur border-b border-slate-200">
          <div className="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between gap-4">
            <div>
              <p className="text-[11px] uppercase tracking-[0.2em] text-indigo-600 font-semibold">Exam Integrity Lab</p>
              <p className="font-semibold">Student portal</p>
            </div>
            <nav className="flex gap-1 overflow-x-auto max-w-[50vw]">
              {links.map((link) => (
                <NavLink
                  key={link.to}
                  to={link.to}
                  className={({ isActive }) =>
                    clsx("rounded-full px-3 py-1.5 text-sm", isActive ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-100")
                  }
                >
                  {link.label}
                </NavLink>
              ))}
            </nav>
            <div className="text-right">
              <p className="text-sm">{user?.full_name}</p>
              <button className="text-xs text-slate-500" onClick={() => void logout()}>
                Sign out
              </button>
            </div>
          </div>
        </header>
        <main className="max-w-6xl mx-auto p-4 md:p-8">
          <RouteErrorBoundary homeTo="/student/dashboard">
            <Outlet />
          </RouteErrorBoundary>
        </main>
      </div>
    </PasswordGate>
  );
}
