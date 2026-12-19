import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { clsx } from "../lib/utils";

export function PageHeader({
  kicker,
  title,
  subtitle,
  actions,
}: {
  kicker?: string;
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        {kicker && <p className="text-xs uppercase tracking-[0.18em] text-indigo-600 font-semibold">{kicker}</p>}
        <h2 className="text-2xl md:text-3xl font-semibold tracking-tight text-slate-900 mt-1">{title}</h2>
        {subtitle && <p className="text-sm text-slate-500 mt-1 max-w-2xl">{subtitle}</p>}
      </div>
      {actions}
    </div>
  );
}

export function StatCard({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="text-3xl font-semibold mt-2 tracking-tight">{value ?? 0}</p>
      {hint && <p className="text-xs text-slate-400 mt-2">{hint}</p>}
    </div>
  );
}

export function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="card p-8 text-center">
      <p className="font-medium">{title}</p>
      <p className="text-sm text-slate-500 mt-1">{body}</p>
    </div>
  );
}

export function Section({ title, kicker, children }: { title: string; kicker?: string; children: ReactNode }) {
  return (
    <section className="card p-5 md:p-6 space-y-4">
      <div>
        {kicker && <p className="text-[11px] uppercase tracking-[0.16em] text-indigo-600 font-semibold">{kicker}</p>}
        <h3 className="text-lg font-semibold text-slate-900">{title}</h3>
      </div>
      {children}
    </section>
  );
}

export function Breadcrumbs({ items }: { items: Array<{ href?: string; label: string }> }) {
  return (
    <nav className="text-sm text-slate-500 flex flex-wrap gap-1" aria-label="Breadcrumb">
      {items.map((item, i) => (
        <span key={`${item.label}-${i}`} className="flex items-center gap-1">
          {i > 0 && <span aria-hidden="true">/</span>}
          {item.href ? (
            <Link className="text-indigo-600 hover:underline" to={item.href}>
              {item.label}
            </Link>
          ) : (
            <span className="text-slate-700">{item.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}

export function Skeleton({ className = "h-24" }: { className?: string }) {
  return <div className={clsx("animate-pulse rounded-2xl bg-slate-200/80", className)} />;
}

export function ErrorBanner({ title, body, onRetry }: { title: string; body?: string; onRetry?: () => void }) {
  return (
    <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-rose-950 space-y-2" role="alert">
      <p className="font-medium">{title}</p>
      {body && <p className="text-sm">{body}</p>}
      {onRetry && (
        <button type="button" className="btn-ghost" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Metric({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3" title={hint}>
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-lg font-semibold mt-1 tabular-nums">{value ?? "—"}</p>
    </div>
  );
}

export function StatusPill({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "green" | "amber" | "red" | "indigo" }) {
  const map = {
    slate: "bg-slate-100 text-slate-700",
    green: "bg-emerald-50 text-emerald-800",
    amber: "bg-amber-50 text-amber-800",
    red: "bg-rose-50 text-rose-800",
    indigo: "bg-indigo-50 text-indigo-800",
  };
  return <span className={clsx("badge", map[tone])}>{children}</span>;
}

export function QueryGate({
  loading,
  error,
  onRetry,
  children,
}: {
  loading: boolean;
  error?: unknown;
  onRetry?: () => void;
  children: ReactNode;
}) {
  if (loading) return <Skeleton className="h-32" />;
  if (error) {
    const status = (error as { status?: number }).status;
    const title = status === 401 ? "Session expired. Sign in again." : status === 403 ? "You do not have access to this resource." : "Could not load this page.";
    return <ErrorBanner title={title} body={error instanceof Error ? error.message : "Request failed"} onRetry={onRetry} />;
  }
  return <>{children}</>;
}

export function Pagination({
  page,
  pageCount,
  onPage,
}: {
  page: number;
  pageCount: number;
  onPage: (page: number) => void;
}) {
  if (pageCount <= 1) return null;
  return (
    <div className="flex items-center justify-end gap-2 text-sm">
      <button type="button" className="btn-ghost" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </button>
      <span className="text-slate-500">
        Page {page} of {pageCount}
      </span>
      <button type="button" className="btn-ghost" disabled={page >= pageCount} onClick={() => onPage(page + 1)}>
        Next
      </button>
    </div>
  );
}
