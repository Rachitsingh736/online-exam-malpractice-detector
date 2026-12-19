import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { EmptyState, PageHeader, StatCard } from "../../components/ui";
import { groupedExams, StudentExamCard } from "./StudentExamList";

export default function StudentDashboard() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["student-dashboard"],
    queryFn: () => api<any>("/api/student/dashboard"),
    retry: false,
  });
  if (isLoading) return <p>Loading dashboard…</p>;
  if (isError) {
    const status = (error as { status?: number })?.status;
    return (
      <div className="card p-6 space-y-2">
        <p className="font-medium text-red-700">{status === 401 ? "Session expired. Sign in again." : "Could not load your dashboard."}</p>
        <p className="text-sm text-slate-500">{error instanceof Error ? error.message : "Request failed"}</p>
        <button className="btn-primary w-fit" onClick={() => void refetch()}>
          Retry
        </button>
      </div>
    );
  }
  const groups = groupedExams(data?.exams);
  return (
    <div className="space-y-6">
      <PageHeader kicker="Your term" title="Your examinations" subtitle="Only published exams you are allowed to sit appear here. Drafts are never counted." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard label="Courses" value={data?.courses} />
        <StatCard label="Available" value={data?.available ?? data?.upcoming} />
        <StatCard label="Upcoming" value={data?.scheduled ?? 0} />
        <StatCard label="In progress" value={data?.in_progress} />
        <StatCard
          label="Average (released)"
          value={data?.average_percent != null ? `${data.average_percent}%` : "—"}
          hint={data?.released_results ? `From ${data.released_results} released result(s), not every course.` : "No released results yet."}
        />
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        {data?.course_cards?.map((c: any) => (
          <Link key={c.offering_id || c.id} to={`/student/courses/${c.offering_id || c.course_id || c.id}`} className="card p-5 block hover:border-indigo-200">
            <p className="text-xs font-semibold tracking-widest" style={{ color: c.color }}>
              {c.code}
            </p>
            <h3 className="font-semibold mt-1">{c.title}</h3>
            <p className="text-sm text-slate-500 mt-1">{[c.program, c.semester, c.section && `Section ${c.section}`, c.academic_year].filter(Boolean).join(" · ") || "Course"}</p>
            <p className="text-sm text-slate-500">{c.teachers?.length ? c.teachers.join(", ") : "Teacher not assigned yet"}</p>
            <p className="text-sm mt-2">{c.exam_count} exam(s) you can access</p>
          </Link>
        ))}
      </div>
      {!data?.exams?.length && <EmptyState title="No exams assigned" body="When a teacher publishes an exam for your offering, it will show here. Drafts are not listed." />}
      {groups.map((group) =>
        group.items.length ? (
          <section key={group.id} className="space-y-3">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{group.title}</h3>
            {group.items.map((exam: any) => (
              <StudentExamCard key={exam.exam_id} exam={exam} />
            ))}
          </section>
        ) : null,
      )}
    </div>
  );
}
