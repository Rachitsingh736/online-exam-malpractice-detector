import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { BookOpen, ClipboardList, GraduationCap, LayoutDashboard, LogOut, Menu, ShieldAlert, Sparkles, Users, X } from "lucide-react";
import { useAuth } from "../lib/auth";
import { clsx } from "../lib/utils";
import PasswordGate from "./PasswordGate";
import { RouteErrorBoundary } from "./RouteErrorBoundary";

const links = [
  { to: "/teacher/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/teacher/courses", label: "Courses", icon: GraduationCap },
  { to: "/teacher/students", label: "Students", icon: Users },
  { to: "/teacher/questions", label: "Question Bank", icon: BookOpen },
  { to: "/teacher/exams", label: "Exams & results", icon: ClipboardList },
  { to: "/teacher/integrity", label: "Integrity Review", icon: ShieldAlert },
  { to: "/teacher/ml-insights", label: "ML Lab", icon: Sparkles },
  { to: "/teacher/admin", label: "Admin", icon: ShieldAlert },
  { to: "/teacher/academics", label: "Academics", icon: GraduationCap },
];

function NavItems({ items, onNavigate }: { items: typeof links; onNavigate?: () => void }) {
  return (
    <>
      {items.map((link) => (
        <NavLink
          key={link.to}
          to={link.to}
          onClick={onNavigate}
          className={({ isActive }) =>
            clsx(
              "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300",
              isActive ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-white/5",
            )
          }
        >
          <link.icon size={18} />
          {link.label}
        </NavLink>
      ))}
    </>
  );
}

export default function TeacherLayout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const nav = user?.role === "ADMIN" ? links : links.filter((l) => l.to !== "/teacher/admin" && l.to !== "/teacher/academics");
  const account = (
    <div className="shrink-0 border-t border-white/10 p-4">
      <p className="text-sm font-medium truncate">{user?.full_name}</p>
      <p className="text-xs text-slate-400 mb-3 truncate">{user?.email}</p>
      <button
        type="button"
        onClick={() => void logout()}
        className="flex items-center gap-2 text-sm text-slate-200 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-300"
      >
        <LogOut size={16} /> Sign out
      </button>
    </div>
  );
  return (
    <PasswordGate>
      <div className="h-[100dvh] flex overflow-hidden bg-[#f4f6fb]">
        <aside className="hidden md:flex w-72 shrink-0 h-[100dvh] flex-col text-slate-100" style={{ background: "#0b1220" }}>
          <div className="shrink-0 px-6 py-6 border-b border-white/10">
            <p className="text-[11px] uppercase tracking-[0.22em] text-indigo-300">Exam Integrity Lab</p>
            <h1 className="text-lg font-semibold mt-2">Academic console</h1>
            <p className="text-xs text-slate-400 mt-1">{user?.role === "ADMIN" ? "Administrator" : "Teacher workspace"}</p>
          </div>
          <nav className="flex-1 min-h-0 overflow-y-auto p-3 space-y-1" aria-label="Teacher">
            <NavItems items={nav} />
          </nav>
          {account}
        </aside>
        <div className="flex-1 min-w-0 min-h-0 flex flex-col">
          <header className="md:hidden shrink-0 flex items-center justify-between px-4 py-3 bg-[#0b1220] text-white">
            <button type="button" className="inline-flex items-center gap-2" onClick={() => setOpen(true)} aria-label="Open menu">
              <Menu size={18} /> Menu
            </button>
            <button type="button" onClick={() => void logout()}>
              Sign out
            </button>
          </header>
          {open && (
            <div className="md:hidden fixed inset-0 z-40 bg-black/50" onClick={() => setOpen(false)}>
              <div className="h-[100dvh] w-72 bg-[#0b1220] text-slate-100 flex flex-col" onClick={(e) => e.stopPropagation()}>
                <div className="flex items-center justify-between px-4 py-4 border-b border-white/10">
                  <span className="font-medium">Menu</span>
                  <button type="button" aria-label="Close menu" onClick={() => setOpen(false)}>
                    <X size={18} />
                  </button>
                </div>
                <nav className="flex-1 min-h-0 overflow-y-auto p-3 space-y-1">
                  <NavItems items={nav} onNavigate={() => setOpen(false)} />
                </nav>
                {account}
              </div>
            </div>
          )}
          <main className="flex-1 min-h-0 overflow-y-auto p-4 md:p-8">
            <div className="max-w-6xl mx-auto">
              <RouteErrorBoundary homeTo="/teacher/dashboard">
                <Outlet />
              </RouteErrorBoundary>
            </div>
          </main>
        </div>
      </div>
    </PasswordGate>
  );
}
