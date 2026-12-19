import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { formatSchedule } from "../../lib/time";

export default function ExamInstructionsPage() {
  const { examId } = useParams();
  const navigate = useNavigate();
  const { data, isLoading } = useQuery({
    queryKey: ["instructions", examId],
    queryFn: () => api<any>(`/api/student/exams/${examId}/instructions`),
  });
  const start = useMutation({
    mutationFn: () => api<any>(`/api/student/exams/${examId}/start`, { method: "POST" }),
    onSuccess: (attempt) => {
      if (attempt.status === "IN_PROGRESS") {
        navigate(`/student/attempts/${attempt.attempt_ref}`);
        return;
      }
      navigate(`/student/attempts/${attempt.attempt_ref}/submitted`);
    },
  });
  if (isLoading) return <p>Loading instructions…</p>;
  if (!data) return <p className="text-red-600">Could not load exam instructions.</p>;
  const existing = data.existing_attempt;
  const canStart = data.available_now && (!existing || existing.status === "IN_PROGRESS");
  return (
    <div className="card p-6 space-y-4">
      <h2 className="text-2xl font-semibold">{data.title}</h2>
      <p className="whitespace-pre-wrap text-slate-700">{data.instructions}</p>
      <div className="rounded-xl bg-slate-100 p-4 text-sm space-y-2">
        <p>{data.privacy_disclosure}</p>
        <ul className="list-disc pl-5 space-y-1">
          <li>Leaving or hiding this tab may be recorded as a visibility interval.</li>
          <li>Window focus loss is recorded separately from tab hiding.</li>
          <li>Answer changes, question navigation, and the exam timer are stored.</li>
          <li>Keep this tab open if you lose connection. Reconnect before the deadline and wait for Saved. Only answers received by the server count.</li>
          <li>Refreshing resumes the same attempt. Closing the tab cannot always be detected.</li>
        </ul>
      </div>
      <p className="text-sm text-slate-500">Duration: {data.duration_minutes} minutes · {data.question_count} questions</p>
      <p className="text-sm text-slate-500">
        Opens {formatSchedule(data.availability_start_at, "when published")} · Closes {formatSchedule(data.availability_end_at, "no closing time")}
      </p>
      {!data.available_now && <p className="text-sm text-amber-700">This exam is closed or outside its availability window.</p>}
      {existing?.status && existing.status !== "IN_PROGRESS" && (
        <p className="text-sm text-slate-600">You already submitted this exam ({existing.status}). Open the receipt instead of starting again.</p>
      )}
      {start.error && <p className="text-red-600 text-sm">{(start.error as Error).message}</p>}
      {existing?.status && existing.status !== "IN_PROGRESS" ? (
        <button className="btn-primary" onClick={() => navigate(`/student/attempts/${existing.attempt_ref}/submitted`)}>
          View receipt
        </button>
      ) : (
        <button
          className="btn-primary disabled:opacity-50"
          disabled={!canStart || start.isPending}
          onClick={() => start.mutate()}
        >
          {existing?.status === "IN_PROGRESS" ? "Resume exam" : start.isPending ? "Starting…" : "Start exam"}
        </button>
      )}
    </div>
  );
}
