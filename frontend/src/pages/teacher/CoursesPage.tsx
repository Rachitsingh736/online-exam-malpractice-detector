import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader } from "../../components/ui";

export default function CoursesPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["courses"],
    queryFn: () => api<any[]>("/api/teacher/courses"),
    retry: false,
  });
  return (
    <div className="space-y-6">
      <PageHeader kicker="Catalog" title="Courses" subtitle="You only see courses you are assigned to teach. Students keep one account across every enrollment." />
      {isLoading && <p>Loading courses…</p>}
      {isError && <ErrorBanner title="Could not load courses" body={(error as Error).message} onRetry={() => void refetch()} />}
      {!isError && !isLoading && !data?.length && (
        <EmptyState
          title="No courses assigned"
          body="This account is not assigned to any course yet. An administrator must assign a course before its roster, questions, and exams appear here."
        />
      )}
      <div className="grid md:grid-cols-2 gap-4">
        {data?.map((course) => (
          <div key={course.id} className="card p-6 space-y-3">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-semibold tracking-widest" style={{ color: course.color }}>
                  {course.code}
                </p>
                <h3 className="text-xl font-semibold mt-1">{course.title}</h3>
              </div>
              <span className="text-xs rounded-full bg-slate-100 px-2 py-1">{course.status}</span>
            </div>
            <p className="text-sm text-slate-500">{course.description}</p>
            <p className="text-sm">
              {course.student_count} students · {course.exam_count} exams
            </p>
            <p className="text-xs text-slate-500">Instructors: {course.teachers?.map((t: any) => t.full_name).join(", ")}</p>
            <div className="flex gap-3 text-sm">
              <Link className="text-indigo-600" to="/teacher/students">
                Roster
              </Link>
              <Link className="text-indigo-600" to="/teacher/exams">
                Exams
              </Link>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
