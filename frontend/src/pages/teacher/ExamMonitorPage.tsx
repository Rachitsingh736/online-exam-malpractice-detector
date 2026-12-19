import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { formatWhen } from "../../lib/utils";
import { PageHeader, StatusPill } from "../../components/ui";
import { alertTone } from "../../lib/reviewAlert";

type StudentRow = {
  student_id: string;
  student_name: string;
  enrollment_number?: string | null;
  attempt_id?: string | null;
  status: string;
  started_at?: string | null;
  questions_answered?: number;
  question_count?: number;
  tab_away_events?: number | null;
  last_heartbeat_at?: string | null;
  connection?: string;
  review_alert: { label: string; display_code: string };
};

export default function ExamMonitorPage() {
  const { examId } = useParams();
  const { data, dataUpdatedAt } = useQuery({
    queryKey: ["monitor", examId],
    queryFn: () => api<{ exam: { title: string }; generated_at: string; students: StudentRow[] }>(`/api/teacher/exams/${examId}/monitor`),
    refetchInterval: 8000,
  });
  const students = data?.students || [];
  const counts = {
    assigned: students.length,
    not_started: students.filter((s) => s.status === "NOT_STARTED").length,
    in_progress: students.filter((s) => s.status === "IN_PROGRESS").length,
    submitted: students.filter((s) => s.status === "SUBMITTED" || s.status === "EXPIRED").length,
    stale: students.filter((s) => s.connection === "stale").length,
  };
  return (
    <div className="space-y-4">
      <PageHeader
        title={`Monitor · ${data?.exam.title || "Exam"}`}
        subtitle="Authorized offering only. Heartbeats older than 45 seconds are shown as delayed. This is not a live camera feed."
        actions={
          <Link className="btn-ghost" to={`/teacher/exams/${examId}/results`}>
            Back to results
          </Link>
        }
      />
      <p className="text-xs text-slate-500">Last update {formatWhen(new Date(dataUpdatedAt).toISOString())}</p>
      <div className="grid sm:grid-cols-5 gap-2 text-sm">
        <div className="card p-3">Assigned {counts.assigned}</div>
        <div className="card p-3">Not started {counts.not_started}</div>
        <div className="card p-3">In progress {counts.in_progress}</div>
        <div className="card p-3">Submitted {counts.submitted}</div>
        <div className="card p-3">Delayed heartbeat {counts.stale}</div>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm min-w-[800px]">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="p-3">Student</th>
              <th>Enrollment</th>
              <th>Status</th>
              <th>Started</th>
              <th>Answered</th>
              <th>Tab-away</th>
              <th>Last heartbeat</th>
              <th>Connection</th>
              <th>Alert</th>
            </tr>
          </thead>
          <tbody>
            {students.map((row) => (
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
                <td>{formatWhen(row.started_at)}</td>
                <td>
                  {row.questions_answered ?? "—"}/{row.question_count ?? "—"}
                </td>
                <td>{row.tab_away_events ?? "—"}</td>
                <td>{formatWhen(row.last_heartbeat_at)}</td>
                <td>{row.connection === "recent" ? "Heartbeat recent" : row.connection === "stale" ? "Delayed" : "Offline"}</td>
                <td>
                  <StatusPill tone={alertTone(row.review_alert.display_code)}>{row.review_alert.label}</StatusPill>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
