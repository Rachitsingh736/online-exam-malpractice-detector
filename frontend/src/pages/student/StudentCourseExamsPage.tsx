import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader } from "../../components/ui";
import { groupedExams, StudentExamCard } from "./StudentExamList";

export default function StudentCourseExamsPage() {
  const { courseKey } = useParams();
  const courses = useQuery({ queryKey: ["student-courses"], queryFn: () => api<any[]>("/api/student/courses") });
  const course = (courses.data || []).find((row) => row.offering_id === courseKey || row.course_id === courseKey || row.id === courseKey);
  const exams = useQuery({
    queryKey: ["student-exams", course?.offering_id, course?.course_id],
    enabled: Boolean(course),
    queryFn: () =>
      api<any[]>(
        course?.offering_id
          ? `/api/student/exams?offering_id=${encodeURIComponent(course.offering_id)}`
          : `/api/student/exams?course_id=${encodeURIComponent(course?.course_id || "")}`,
      ),
  });
  const groups = groupedExams(exams.data);
  return (
    <div className="space-y-6">
      <PageHeader
        kicker={course?.code || "Course"}
        title={course?.title || "Course examinations"}
        subtitle={[course?.program, course?.semester, course?.section && `Section ${course.section}`, course?.academic_year].filter(Boolean).join(" · ")}
        actions={
          <Link className="btn-ghost" to="/student/courses">
            All courses
          </Link>
        }
      />
      {courses.isError && <ErrorBanner title="Could not load course" body={(courses.error as Error).message} />}
      {exams.isError && <ErrorBanner title="Could not load exams" body={(exams.error as Error).message} />}
      {!exams.isLoading && !exams.data?.length && (
        <EmptyState title="No examinations you can sit" body="Published exams for this offering appear here after you are assigned, or when the teacher opens the exam to the whole roster." />
      )}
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
