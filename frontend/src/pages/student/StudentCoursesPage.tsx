import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader } from "../../components/ui";

export default function StudentCoursesPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["student-courses"],
    queryFn: () => api<any[]>("/api/student/courses"),
    retry: false,
  });
  return (
    <div className="space-y-6">
      <PageHeader kicker="Enrollment" title="My courses" subtitle="Open a course to see examinations you are allowed to sit. Drafts are not included." />
      {isLoading && <p>Loading courses…</p>}
      {isError && <ErrorBanner title="Could not load courses" body={(error as Error).message} onRetry={() => void refetch()} />}
      {!isError && !isLoading && !data?.length && <EmptyState title="Not enrolled yet" body="Ask a teacher to enroll this account in a course." />}
      <div className="grid md:grid-cols-2 gap-4">
        {data?.map((c) => (
          <Link key={c.id} to={`/student/courses/${c.offering_id || c.course_id || c.id}`} className="card p-6 block hover:border-indigo-200">
            <p className="text-xs font-semibold tracking-widest" style={{ color: c.color }}>
              {c.code}
            </p>
            <h3 className="text-xl font-semibold mt-1">{c.title}</h3>
            <p className="text-sm text-slate-500 mt-2">{[c.program, c.semester, c.section && `Section ${c.section}`, c.academic_year].filter(Boolean).join(" · ")}</p>
            <p className="text-sm text-slate-500 mt-2">{c.teachers?.join(", ")}</p>
            <p className="text-sm mt-3">{c.exam_count} exam(s) you can access</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
