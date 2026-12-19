import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { formatWhen } from "../../lib/utils";
import { EmptyState, PageHeader, StatCard, StatusPill } from "../../components/ui";

type Dashboard = {
  total_exams: number;
  published_exams: number;
  assigned_students: number;
  completed_attempts: number;
  flagged_attempts: number;
  pending_reviews: number;
  course_count: number;
  recent_exams: Array<{ id: string; title: string; status: string; question_count: number; created_at: string; course_code?: string }>;
};

export default function TeacherDashboard() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["teacher-dashboard"],
    queryFn: () => api<Dashboard>("/api/teacher/dashboard"),
  });
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<any[]>("/api/teacher/courses") });
  const offerings = useQuery({ queryKey: ["teacher-offerings"], queryFn: () => api<any[]>("/api/teacher/offerings") });
  if (isLoading) return <p>Loading dashboard…</p>;
  if (error) return <p className="text-red-600">{(error as Error).message}</p>;
  return (
    <div className="space-y-6">
      <PageHeader
        kicker="Overview"
        title="Teaching workspace"
        subtitle="Course-scoped counts. Behavioral flags are for human review only."
        actions={
          <Link to="/teacher/exams/new" className="btn-primary">
            Create exam
          </Link>
        }
      />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Courses" value={data?.course_count} />
        <StatCard label="Published exams" value={data?.published_exams} />
        <StatCard label="Enrolled students" value={data?.assigned_students} />
        <StatCard label="Needs review" value={data?.flagged_attempts} hint="Experimental model flags" />
        <StatCard label="Upcoming exams" value={(data as any)?.upcoming_exams} />
        <StatCard label="Submitted attempts" value={data?.completed_attempts} />
        <StatCard label="Released results" value={(data as any)?.released_results} />
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold">Recent exams</h3>
            <Link to="/teacher/exams" className="text-indigo-600 text-sm">
              View all
            </Link>
          </div>
          {!data?.recent_exams.length ? (
            <EmptyState title="No exams yet" body="Create a question, then publish an exam for an enrolled roster." />
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500">
                <tr>
                  <th className="py-2">Title</th>
                  <th>Status</th>
                  <th>Questions</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_exams.map((exam) => (
                  <tr key={exam.id} className="border-t border-slate-100">
                    <td className="py-3">
                      <Link className="text-indigo-700 font-medium" to={`/teacher/exams/${exam.id}/results`}>
                        {exam.title}
                      </Link>
                    </td>
                    <td>
                      <StatusPill tone={exam.status === "PUBLISHED" ? "green" : "slate"}>{exam.status}</StatusPill>
                    </td>
                    <td>{exam.question_count}</td>
                    <td>{formatWhen(exam.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="card p-5 space-y-3">
          <h3 className="font-semibold">Your offerings</h3>
          {!offerings.data?.length && !courses.data?.length && <p className="text-sm text-slate-500">No course memberships yet.</p>}
          {(offerings.data?.length ? offerings.data : courses.data || []).map((c: any) => (
            <Link key={c.id} to="/teacher/students" className="block rounded-xl border border-slate-100 p-3 hover:border-indigo-200">
              <p className="font-medium">{c.label || c.code}</p>
              <p className="text-xs text-slate-500">
                {c.student_count ?? 0} students · {c.exam_count ?? c.exam_count ?? 0} exams
              </p>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
