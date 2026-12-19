import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { ErrorBanner, PageHeader, StatusPill } from "../../components/ui";

type ExamDetail = {
  id: string;
  title: string;
  course_code?: string | null;
  status: string;
  offering_id?: string | null;
  course_id?: string | null;
  assigned_student_ids?: string[];
  assignment_policy?: "ALL_ENROLLED" | "SELECTED";
  offering?: { label?: string | null } | null;
  duration_minutes?: number;
  question_count?: number;
};

type RosterStudent = {
  id: string;
  full_name: string;
  email: string;
  is_active?: boolean;
  enrollment_status?: string | null;
  enrollment_number?: string | null;
};

export default function ExamAssignPage() {
  const { examId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string[]>([]);
  const [policy, setPolicy] = useState<"ALL_ENROLLED" | "SELECTED">("ALL_ENROLLED");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const exam = useQuery({ queryKey: ["exam", examId], queryFn: () => api<ExamDetail>(`/api/teacher/exams/${examId}`) });
  const students = useQuery({
    queryKey: ["roster", exam.data?.offering_id, exam.data?.course_id],
    enabled: Boolean(exam.data),
    queryFn: () =>
      exam.data?.offering_id
        ? api<RosterStudent[]>(`/api/teacher/offerings/${exam.data.offering_id}/students`)
        : exam.data?.course_id
          ? api<RosterStudent[]>(`/api/teacher/courses/${exam.data.course_id}/students`)
          : api<RosterStudent[]>("/api/teacher/students"),
  });

  useEffect(() => {
    if (exam.data?.assigned_student_ids) setSelected(exam.data.assigned_student_ids);
    if (exam.data?.assignment_policy === "SELECTED" || exam.data?.assignment_policy === "ALL_ENROLLED") {
      setPolicy(exam.data.assignment_policy);
    }
  }, [exam.data?.assigned_student_ids, exam.data?.assignment_policy]);

  const roster = students.data || [];
  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return roster;
    return roster.filter((s) => {
      const hay = `${s.full_name} ${s.email} ${s.enrollment_number || ""}`.toLowerCase();
      return hay.includes(needle);
    });
  }, [roster, search]);

  const assign = useMutation({
    mutationFn: async () => {
      const ids = policy === "ALL_ENROLLED" ? [] : selected.length ? selected : exam.data?.assigned_student_ids || [];
      if (policy === "SELECTED" && !ids.length) throw new Error("Select at least one enrolled student.");
      return api(`/api/teacher/exams/${examId}/assign`, {
        method: "POST",
        body: JSON.stringify({ student_ids: ids, assignment_policy: policy }),
      });
    },
    onSuccess: async () => {
      setError(null);
      setNotice("Student assignment saved. You can publish when the schedule and questions are ready.");
      await qc.invalidateQueries({ queryKey: ["exam", examId] });
    },
    onError: (err: Error) => setError(err.message),
  });

  const publish = useMutation({
    mutationFn: async () => {
      const ids = policy === "ALL_ENROLLED" ? [] : selected.length ? selected : exam.data?.assigned_student_ids || [];
      await api(`/api/teacher/exams/${examId}/assign`, {
        method: "POST",
        body: JSON.stringify({ student_ids: ids, assignment_policy: policy }),
      });
      return api(`/api/teacher/exams/${examId}/publish`, { method: "POST" });
    },
    onSuccess: async () => {
      await qc.invalidateQueries();
      navigate(`/teacher/exams/${examId}/results`);
    },
    onError: (err: Error) => setError(err.message),
  });

  function confirmPublish() {
    const assignedCount = policy === "ALL_ENROLLED" ? roster.length : selected.length;
    const lines = [
      exam.data?.title || "This exam",
      exam.data?.offering?.label || exam.data?.course_code || "Selected offering",
      `${exam.data?.question_count ?? "—"} questions · ${exam.data?.duration_minutes ?? "—"} minutes`,
      `${assignedCount} student(s) will be assigned.`,
      "Question text and the answer key will be frozen.",
    ];
    return window.confirm(lines.join("\n"));
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Assign students"
        subtitle="This roster is limited to the selected course offering. Save the assignment first. Publishing is separate and freezes the question snapshot."
      />
      {exam.data && (
        <p className="text-sm text-slate-500">
          {exam.data.title} · {exam.data.course_code} · {exam.data.offering?.label || "No offering"} · {exam.data.status}
        </p>
      )}
      <fieldset className="card p-4 space-y-2">
        <legend className="text-sm font-medium">Assignment policy</legend>
        <label className="flex gap-2 text-sm">
          <input type="radio" name="policy" checked={policy === "ALL_ENROLLED"} onChange={() => setPolicy("ALL_ENROLLED")} />
          All currently enrolled students in this offering
        </label>
        <label className="flex gap-2 text-sm">
          <input type="radio" name="policy" checked={policy === "SELECTED"} onChange={() => setPolicy("SELECTED")} />
          Selected students only
        </label>
      </fieldset>
      <div className="card p-3 flex flex-wrap gap-3 items-center">
        <input className="field max-w-sm" placeholder="Search student" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search student" />
        <p className="text-sm text-slate-600">Selected: {policy === "ALL_ENROLLED" ? roster.length : selected.length}</p>
      </div>
      {visible.map((s) => (
        <label key={s.id} className="card p-3 flex gap-3">
          <input
            type="checkbox"
            checked={selected.includes(s.id)}
            onChange={(e) =>
              setSelected((prev) => (e.target.checked ? Array.from(new Set([...prev, s.id])) : prev.filter((id) => id !== s.id)))
            }
          />
          <span className="text-sm space-y-1">
            <span className="block font-medium">{s.full_name}</span>
            <span className="block text-slate-500">
              {s.enrollment_number || "No enrollment number"} · {s.email}
            </span>
            <span className="flex flex-wrap gap-2">
              <StatusPill tone={s.is_active === false ? "red" : "green"}>{s.is_active === false ? "Inactive account" : "Active account"}</StatusPill>
              <StatusPill>{s.enrollment_status || "ACTIVE"}</StatusPill>
            </span>
          </span>
        </label>
      ))}
      {!roster.length && <p className="text-sm text-slate-500">No active enrollments in this offering.</p>}
      {error && <ErrorBanner title="Assignment could not be completed" body={error} />}
      {notice && <p className="text-sm text-emerald-700">{notice}</p>}
      <div className="flex flex-wrap gap-2">
        <button className="btn-ghost" type="button" onClick={() => setSelected(roster.map((s) => s.id))}>
          Select all eligible students
        </button>
        <button className="btn-primary" type="button" onClick={() => assign.mutate()} disabled={assign.isPending}>
          {assign.isPending ? "Saving…" : "Save assignment"}
        </button>
        <button
          className="btn-ghost"
          type="button"
          onClick={() => {
            if (!confirmPublish()) return;
            publish.mutate();
          }}
          disabled={publish.isPending}
        >
          {publish.isPending ? "Publishing…" : "Publish exam"}
        </button>
      </div>
    </div>
  );
}
