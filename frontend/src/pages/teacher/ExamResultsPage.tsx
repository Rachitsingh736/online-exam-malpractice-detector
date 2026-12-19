import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { useMemo, useState } from "react";
import { api } from "../../lib/api";
import { formatWhen } from "../../lib/utils";
import { ErrorBanner, PageHeader, StatusPill } from "../../components/ui";
import { REVIEW_ALERT_LABELS, alertTone } from "../../lib/reviewAlert";

type Row = {
  student_id: string;
  student_name: string;
  enrollment_number?: string | null;
  attempt_id?: string | null;
  status: string;
  obtained_marks?: number | null;
  total_marks?: number | null;
  model_score?: number | null;
  review_flag?: boolean | null;
  review_status?: string | null;
  tab_away_events?: number | null;
  submitted_at?: string | null;
  review_alert: { code: string; display_code: string; label: string; ml_review_required?: boolean };
};

export default function ExamResultsPage() {
  const { examId } = useParams();
  const qc = useQueryClient();
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["results", examId],
    queryFn: () => api<{ exam: { title: string; status: string; results_released: boolean }; attempts: Row[]; summary: Record<string, number | null> }>(
      `/api/teacher/exams/${examId}/results`,
    ),
  });
  const release = useMutation({
    mutationFn: async () => {
      const submitted = data?.summary?.submitted ?? data?.attempts.filter((r) => r.status === "SUBMITTED" || r.status === "EXPIRED").length;
      if (!window.confirm(`Release academic results for ${submitted || 0} submitted attempt(s) in this examination only? Integrity notes and experimental scores are not included in student PDFs.`)) {
        throw new Error("Release cancelled");
      }
      return api(`/api/teacher/exams/${examId}/release-results`, { method: "POST" });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["results", examId] }),
  });
  const close = useMutation({
    mutationFn: () => {
      if (!window.confirm("Close this exam? Students will not be able to start new attempts. In-progress attempts stay until they submit or the deadline expires.")) {
        throw new Error("Close cancelled");
      }
      return api(`/api/teacher/exams/${examId}/close`, { method: "POST" });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["results", examId] }),
  });
  const rows = useMemo(() => {
    const list = data?.attempts || [];
    const needle = search.trim().toLowerCase();
    return list.filter((row) => {
      if (needle && !`${row.student_name} ${row.enrollment_number || ""}`.toLowerCase().includes(needle)) return false;
      if (filter === "submitted") return row.status === "SUBMITTED" || row.status === "EXPIRED";
      if (filter === "in_progress") return row.status === "IN_PROGRESS";
      if (filter === "not_started") return row.status === "NOT_STARTED";
      if (filter === "behavioral") return row.review_alert.code === "BEHAVIORAL_REVIEW_REQUIRED" || row.review_alert.code === "MULTIPLE_REVIEW_SIGNALS";
      if (filter === "ml") return row.review_alert.display_code === "ML_REVIEW_REQUIRED" || row.review_alert.code === "MULTIPLE_REVIEW_SIGNALS" || row.review_alert.ml_review_required;
      if (filter === "insufficient") return row.review_alert.code === "INSUFFICIENT_TELEMETRY";
      if (filter === "not_reviewed") return row.status !== "NOT_STARTED" && (!row.review_status || row.review_status === "PENDING");
      if (filter === "reviewed") return Boolean(row.review_status && row.review_status !== "PENDING");
      return true;
    });
  }, [data?.attempts, filter, search]);

  if (isLoading) return <p>Loading results…</p>;
  if (isError) return <ErrorBanner title="Could not load results" body={(error as Error).message} />;
  const summary = data?.summary;
  return (
    <div className="space-y-4">
      <PageHeader
        title={data?.exam.title || "Results"}
        subtitle={`${data?.exam.status} · academic results ${data?.exam.results_released ? "released" : "hidden from students"}. Review alerts are not findings of misconduct.`}
        actions={
          <div className="flex flex-wrap gap-2">
            <Link className="btn-ghost" to={`/teacher/exams/${examId}/monitor`}>
              Monitor exam
            </Link>
            <button className="btn-primary" onClick={() => release.mutate()} disabled={release.isPending}>
              Release results
            </button>
            <button className="btn-ghost" onClick={() => close.mutate()}>
              Close exam
            </button>
            <a className="btn-ghost" href={`/api/teacher/exams/${examId}/results?export=true&export_kind=academic`}>
              Academic CSV
            </a>
            <a className="btn-ghost" href={`/api/teacher/exams/${examId}/results?export=true&export_kind=integrity`}>
              Integrity CSV
            </a>
          </div>
        }
      />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="card p-3 text-sm">Assigned {summary?.assigned ?? "—"}</div>
        <div className="card p-3 text-sm">Submitted {summary?.submitted ?? "—"}</div>
        <div className="card p-3 text-sm">In progress {summary?.in_progress ?? "—"}</div>
        <div className="card p-3 text-sm">Behavioral review {summary?.behavioral_review ?? "—"}</div>
      </div>
      <div className="flex flex-wrap gap-2">
        <input className="field max-w-xs" placeholder="Search student" value={search} onChange={(e) => setSearch(e.target.value)} />
        {[
          ["all", "All students"],
          ["submitted", "Submitted"],
          ["in_progress", "In progress"],
          ["not_started", "Not started"],
          ["behavioral", "Behavioral review required"],
          ["ml", "ML review required"],
          ["insufficient", "Insufficient telemetry"],
          ["not_reviewed", "Not reviewed"],
          ["reviewed", "Review completed"],
        ].map(([id, label]) => (
          <button key={id} type="button" className={filter === id ? "btn-primary" : "btn-ghost"} onClick={() => setFilter(id)}>
            {label}
          </button>
        ))}
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="p-3">Student</th>
              <th>Enrollment</th>
              <th>Status</th>
              <th>Marks</th>
              <th>Tab-away</th>
              <th>Experimental ML</th>
              <th>Review alert</th>
              <th>Manual review</th>
              <th>Submitted</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.student_id} className="border-t">
                <td className="p-3">
                  {row.attempt_id ? (
                    <Link className="text-indigo-700" to={`/teacher/attempts/${row.attempt_id}`}>
                      {row.student_name}
                    </Link>
                  ) : (
                    row.student_name
                  )}
                </td>
                <td>{row.enrollment_number || "—"}</td>
                <td>{row.status.replaceAll("_", " ")}</td>
                <td>{row.obtained_marks == null ? "—" : `${row.obtained_marks}/${row.total_marks}`}</td>
                <td>{row.tab_away_events == null ? "—" : row.tab_away_events}</td>
                <td>{row.model_score == null ? "Unavailable" : row.model_score}</td>
                <td>
                  <StatusPill tone={alertTone(row.review_alert.display_code)}>{row.review_alert.label || REVIEW_ALERT_LABELS[row.review_alert.display_code]}</StatusPill>
                </td>
                <td>{row.review_status && row.review_status !== "PENDING" ? "Saved" : row.status === "NOT_STARTED" ? "—" : "Not reviewed"}</td>
                <td>{formatWhen(row.submitted_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
