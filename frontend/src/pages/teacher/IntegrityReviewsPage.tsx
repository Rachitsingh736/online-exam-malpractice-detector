import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useMemo, useState } from "react";
import { api } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader, Pagination, StatusPill } from "../../components/ui";
import { formatWhen } from "../../lib/utils";

const REVIEW_LABELS: Record<string, string> = {
  PENDING: "Not reviewed",
  REVIEWED_NO_ISSUE: "No evidence of malpractice",
  REVIEWED_NEEDS_FOLLOW_UP: "Further investigation",
  CONFIRMED_VIOLATION: "Confirmed violation",
};

export default function IntegrityReviewsPage() {
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<any[]>("/api/teacher/courses") });
  const exams = useQuery({ queryKey: ["exams"], queryFn: () => api<any[]>("/api/teacher/exams") });
  const [courseId, setCourseId] = useState("");
  const [examId, setExamId] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [flagged, setFlagged] = useState("");
  const [evidence, setEvidence] = useState("");
  const [q, setQ] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [sort, setSort] = useState<"submitted" | "score" | "student">("submitted");
  const [page, setPage] = useState(1);
  const pageSize = 15;
  const rows = useQuery({
    queryKey: ["integrity", courseId, examId, reviewStatus, flagged, evidence, q, from, to],
    queryFn: () => {
      const params = new URLSearchParams();
      if (courseId) params.set("course_id", courseId);
      if (examId) params.set("exam_id", examId);
      if (reviewStatus) params.set("review_status", reviewStatus);
      if (flagged) params.set("flagged", flagged);
      if (evidence) params.set("evidence_quality", evidence);
      if (q) params.set("q", q);
      if (from) params.set("submitted_from", from);
      if (to) params.set("submitted_to", to);
      return api<any[]>(`/api/teacher/integrity-reviews?${params.toString()}`);
    },
  });
  const sorted = useMemo(() => {
    const list = [...(rows.data || [])];
    list.sort((a, b) => {
      if (sort === "student") return String(a.student_name).localeCompare(b.student_name);
      if (sort === "score") return (b.model_score ?? -1) - (a.model_score ?? -1);
      return String(b.submitted_at || "").localeCompare(String(a.submitted_at || ""));
    });
    return list;
  }, [rows.data, sort]);
  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const visible = sorted.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Queue"
        title="Integrity review"
        subtitle="Authorized submitted attempts only. Insufficient evidence is not a clean bill of health. A high experimental score is not a guilty finding."
      />
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2">
        <input className="field-compact" placeholder="Search student, exam, enrollment" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="field-compact" value={courseId} onChange={(e) => setCourseId(e.target.value)}>
          <option value="">All courses</option>
          {courses.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.code}
            </option>
          ))}
        </select>
        <select className="field-compact" value={examId} onChange={(e) => setExamId(e.target.value)}>
          <option value="">All exams</option>
          {exams.data?.map((exam: any) => (
            <option key={exam.id} value={exam.id}>
              {exam.title}
            </option>
          ))}
        </select>
        <select className="field-compact" value={evidence} onChange={(e) => setEvidence(e.target.value)}>
          <option value="">All evidence</option>
          <option value="SUFFICIENT">Sufficient</option>
          <option value="INSUFFICIENT">Insufficient</option>
          <option value="INCOMPLETE">Incomplete</option>
        </select>
        <select className="field-compact" value={reviewStatus} onChange={(e) => setReviewStatus(e.target.value)}>
          <option value="">All review states</option>
          <option value="PENDING">Not reviewed</option>
          <option value="REVIEWED_NO_ISSUE">No evidence</option>
          <option value="REVIEWED_NEEDS_FOLLOW_UP">Follow-up</option>
          <option value="CONFIRMED_VIOLATION">Confirmed</option>
        </select>
        <select className="field-compact" value={flagged} onChange={(e) => setFlagged(e.target.value)}>
          <option value="">All flags</option>
          <option value="true">Flagged</option>
          <option value="false">Not flagged</option>
        </select>
        <input className="field-compact" type="date" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="From date" />
        <input className="field-compact" type="date" value={to} onChange={(e) => setTo(e.target.value)} aria-label="To date" />
        <select className="field-compact" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
          <option value="submitted">Sort by submitted</option>
          <option value="score">Sort by score</option>
          <option value="student">Sort by student</option>
        </select>
      </div>
      {rows.isLoading && <p>Loading queue…</p>}
      {rows.isError && <ErrorBanner title="Could not load integrity reviews" body={(rows.error as Error).message} onRetry={() => void rows.refetch()} />}
      {!rows.isError && !sorted.length && !rows.isLoading && (
        <EmptyState title="No matching attempts" body="Submitted attempts in your authorized courses will appear here." />
      )}
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="p-3">Student</th>
              <th>Course</th>
              <th>Teacher</th>
              <th>Exam</th>
              <th>Marks</th>
              <th>ML</th>
              <th>Evidence</th>
              <th>Review alert</th>
              <th>Why queued</th>
              <th>Review</th>
              <th>Submitted</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr key={row.attempt_id} className="border-t">
                <td className="p-3">
                  {row.student_name}
                  <div className="text-xs text-slate-500">{row.enrollment_number || "—"}</div>
                </td>
                <td>{row.course_code}</td>
                <td>{row.teacher_name || "—"}</td>
                <td>{row.exam_title}</td>
                <td>{row.obtained_marks == null ? "—" : `${row.obtained_marks}/${row.total_marks}`}</td>
                <td>{row.model_score ?? "—"}</td>
                <td>
                  <StatusPill tone={row.evidence_quality === "SUFFICIENT" ? "green" : row.evidence_quality ? "amber" : "slate"}>
                    {row.evidence_quality || "—"}
                  </StatusPill>
                </td>
                <td>{row.review_alert?.label || (row.review_flag ? "Needs review" : row.review_flag === false ? "Below threshold" : "Not applied")}</td>
                <td className="max-w-xs text-xs text-slate-600">{row.queue_reason || "—"}</td>
                <td>
                  <StatusPill tone={row.review_status === "PENDING" ? "amber" : "slate"}>{REVIEW_LABELS[row.review_status] || row.review_status}</StatusPill>
                </td>
                <td>{formatWhen(row.submitted_at)}</td>
                <td>
                  <Link className="text-indigo-600" to={`/teacher/attempts/${row.attempt_id}`}>
                    View analysis
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination page={Math.min(page, pageCount)} pageCount={pageCount} onPage={setPage} />
    </div>
  );
}
