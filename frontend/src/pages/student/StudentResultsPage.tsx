import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useMemo, useState } from "react";
import { api, downloadPdf } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader, StatusPill } from "../../components/ui";
import { formatWhen } from "../../lib/utils";

export default function StudentResultsPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["student-results"],
    queryFn: () => api<any[]>("/api/student/results"),
    retry: false,
  });
  const [course, setCourse] = useState("");
  const [year, setYear] = useState("");
  const courses = useMemo(() => Array.from(new Set((data || []).map((r) => r.course_code).filter(Boolean))), [data]);
  const years = useMemo(() => Array.from(new Set((data || []).map((r) => r.academic_year).filter(Boolean))), [data]);
  const rows = (data || []).filter((r) => (!course || r.course_code === course) && (!year || r.academic_year === year));
  return (
    <div className="space-y-6">
      <PageHeader kicker="Transcript" title="My results" subtitle="Released scores from every course. PDF reports never include suspicion scores or answer keys." />
      <div className="flex flex-wrap gap-2">
        <select className="field max-w-xs" value={course} onChange={(e) => setCourse(e.target.value)} aria-label="Filter by subject">
          <option value="">All courses</option>
          {courses.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select className="field max-w-xs" value={year} onChange={(e) => setYear(e.target.value)} aria-label="Filter by academic year">
          <option value="">All years</option>
          {years.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </div>
      {isLoading && <p>Loading results…</p>}
      {isError && <ErrorBanner title="Could not load results" body={(error as Error).message} onRetry={() => void refetch()} />}
      {!isError && !isLoading && !rows.length && <EmptyState title="No attempts yet" body="Completed exams appear here after you submit." />}
      <div className="space-y-3">
        {rows.map((row) => (
          <div key={row.attempt_ref} className="card p-5 flex flex-wrap justify-between gap-3">
            <div>
              <p className="text-xs text-slate-500">
                {row.course_code} · {row.teacher_name}
              </p>
              <p className="font-medium">{row.exam_title}</p>
              <p className="text-sm text-slate-500 mt-1">
                {formatWhen(row.submitted_at)} · <StatusPill>{row.status}</StatusPill>
              </p>
            </div>
            <div className="text-right space-y-2">
              <p className="text-lg font-semibold">
                {row.status === "IN_PROGRESS"
                  ? "In progress"
                  : row.results_released && row.obtained_marks != null
                    ? `${row.obtained_marks}/${row.total_marks}`
                    : "Awaiting result release"}
              </p>
              {row.status === "IN_PROGRESS" && (
                <Link className="btn-primary" to={`/student/attempts/${row.attempt_ref}`}>
                  Resume
                </Link>
              )}
              {row.download_available && (
                <button className="btn-ghost" onClick={() => void downloadPdf(`/api/student/results/${row.attempt_ref}/download`)}>
                  Download PDF
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
