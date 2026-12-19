import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader, StatusPill } from "../../components/ui";

export default function ExamsPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["exams"],
    queryFn: () => api<any[]>("/api/teacher/exams"),
    retry: false,
  });
  return (
    <div className="space-y-4">
      <PageHeader
        title="Exams"
        subtitle="Each published exam freezes a snapshot so later bank edits cannot change student papers."
        actions={
          <Link to="/teacher/exams/new" className="btn-primary">
            New exam
          </Link>
        }
      />
      {isLoading && <p>Loading…</p>}
      {isError && <ErrorBanner title="Could not load exams" body={(error as Error).message} onRetry={() => void refetch()} />}
      {!isError && !data?.length && !isLoading && <EmptyState title="No exams yet" body="Attach questions, assign enrolled students, then publish." />}
      {data?.map((exam) => (
        <div key={exam.id} className="card p-4 flex flex-wrap justify-between gap-3">
          <div>
            <p className="text-xs text-slate-500">{exam.course_code || "Unscoped"}</p>
            <p className="font-medium">{exam.title}</p>
            <p className="text-xs text-slate-500 mt-1">
              <StatusPill tone={exam.status === "PUBLISHED" ? "green" : exam.status === "DRAFT" ? "amber" : "slate"}>
                {exam.status === "DRAFT" ? "Draft" : exam.status === "PUBLISHED" ? "Published" : exam.status}
              </StatusPill>{" "}
              · {exam.question_count} questions · {exam.duration_minutes} min
              {Array.isArray(exam.assigned_student_ids) ? ` · ${exam.assigned_student_ids.length} assigned` : ""}
            </p>
          </div>
          <div className="flex gap-3 text-sm items-center">
            {exam.status === "DRAFT" && (
              <>
                <Link to={`/teacher/exams/${exam.id}/edit`} className="text-indigo-600">
                  Edit
                </Link>
                <Link to={`/teacher/exams/${exam.id}/assign`} className="text-indigo-600">
                  Assign / publish
                </Link>
              </>
            )}
            <Link to={`/teacher/exams/${exam.id}/results`} className="text-indigo-600">
              Results
            </Link>
            {exam.status !== "DRAFT" && (
              <Link to={`/teacher/exams/${exam.id}/monitor`} className="text-indigo-600">
                Monitor
              </Link>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
