import { Link } from "react-router-dom";
import { StatusPill } from "../../components/ui";
import { formatSchedule } from "../../lib/time";

const CATEGORY_LABEL: Record<string, string> = {
  in_progress: "In progress",
  available: "Available",
  upcoming: "Upcoming",
  submitted: "Submitted",
  closed: "Closed",
};

export function StudentExamCard({ exam }: { exam: any }) {
  const category = exam.category || (exam.can_start ? "available" : "closed");
  return (
    <div className="card p-5 flex flex-wrap justify-between gap-3">
      <div>
        <p className="text-xs text-slate-500">
          {exam.course_code || "Course"} · {exam.teacher_name}
        </p>
        <p className="font-medium">{exam.title}</p>
        <p className="text-sm text-slate-500 mt-1">
          {exam.duration_minutes} minutes · <StatusPill>{CATEGORY_LABEL[category] || category}</StatusPill>
          {exam.results_released && exam.obtained_marks != null ? ` · ${exam.obtained_marks}/${exam.total_marks}` : ""}
        </p>
        <p className="text-xs text-slate-500 mt-1">
          Opens {formatSchedule(exam.availability_start_at, "when published")} · Closes {formatSchedule(exam.availability_end_at, "no closing time")}
        </p>
      </div>
      <div className="flex items-center gap-2">
        {exam.can_start && (
          <Link className="btn-primary" to={`/student/exams/${exam.exam_id}/instructions`}>
            Start exam
          </Link>
        )}
        {exam.can_resume && exam.attempt_ref && (
          <Link className="btn-primary" to={`/student/attempts/${exam.attempt_ref}`}>
            Resume exam
          </Link>
        )}
        {exam.attempt_ref && exam.attempt_status !== "IN_PROGRESS" && exam.attempt_status !== "NOT_STARTED" && (
          <Link className="btn-ghost" to={`/student/attempts/${exam.attempt_ref}/submitted`}>
            Receipt
          </Link>
        )}
        {category === "upcoming" && <p className="text-sm text-slate-500 self-center">Opens {formatSchedule(exam.availability_start_at)}</p>}
        {category === "closed" && !exam.attempt_ref && <p className="text-sm text-slate-500 self-center">Closed</p>}
      </div>
    </div>
  );
}

export function groupedExams(exams: any[] | undefined) {
  const groups = [
    { id: "in_progress", title: "In progress", items: [] as any[] },
    { id: "available", title: "Available", items: [] as any[] },
    { id: "upcoming", title: "Upcoming", items: [] as any[] },
    { id: "submitted", title: "Submitted", items: [] as any[] },
    { id: "closed", title: "Closed", items: [] as any[] },
  ];
  for (const exam of exams || []) {
    const group = groups.find((item) => item.id === exam.category) || groups[4];
    group.items.push(exam);
  }
  return groups;
}
