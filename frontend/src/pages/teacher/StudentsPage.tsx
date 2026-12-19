import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../lib/api";
import { EmptyState, PageHeader, StatusPill } from "../../components/ui";

export default function StudentsPage() {
  const qc = useQueryClient();
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<any[]>("/api/teacher/courses") });
  const offerings = useQuery({ queryKey: ["teacher-offerings"], queryFn: () => api<any[]>("/api/teacher/offerings") });
  const [q, setQ] = useState("");
  const [courseFilter, setCourseFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const students = useQuery({
    queryKey: ["students", q],
    queryFn: () => api<any[]>(`/api/teacher/students${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  });
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [enrollment, setEnrollment] = useState("");
  const [courseIds, setCourseIds] = useState<string[]>([]);
  const [addOpen, setAddOpen] = useState(false);
  const [lookup, setLookup] = useState<any | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [importCourse, setImportCourse] = useState("");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<any | null>(null);
  const [importSummary, setImportSummary] = useState<any | null>(null);
  const [importing, setImporting] = useState(false);
  const [page, setPage] = useState(1);
  const [removeTarget, setRemoveTarget] = useState<{ student: any; enrollment: any } | null>(null);
  const [historyStudent, setHistoryStudent] = useState<any | null>(null);
  const historyAttempts = useQuery({
    queryKey: ["student-attempts", historyStudent?.id],
    enabled: Boolean(historyStudent?.id),
    queryFn: () => api<any[]>(`/api/teacher/students/${historyStudent.id}/attempts`),
  });
  const history = useQuery({ queryKey: ["imports"], queryFn: () => api<any[]>("/api/teacher/students/imports") });

  const create = useMutation({
    mutationFn: () =>
      api<any>("/api/teacher/students", {
        method: "POST",
        body: JSON.stringify(
          offerings.data?.length
            ? { full_name: fullName, email, enrollment_number: enrollment || null, offering_ids: courseIds }
            : { full_name: fullName, email, enrollment_number: enrollment || null, course_ids: courseIds },
        ),
      }),
    onSuccess: async (data) => {
      setNotice(enrollNotice(data));
      setError(null);
      setFullName("");
      setEmail("");
      setEnrollment("");
      setLookup(null);
      setAddOpen(false);
      await qc.invalidateQueries({ queryKey: ["students"] });
      await qc.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
    onError: (err: Error) => setError(err.message),
  });

  const enroll = useMutation({
    mutationFn: () =>
      api("/api/teacher/students/enroll-existing", {
        method: "POST",
        body: JSON.stringify(
          offerings.data?.length
            ? { email, enrollment_number: enrollment || null, offering_ids: courseIds }
            : { email, enrollment_number: enrollment || null, course_ids: courseIds },
        ),
      }),
    onSuccess: async (data: any) => {
      setNotice(enrollNotice(data));
      setError(null);
      setLookup(null);
      setAddOpen(false);
      await qc.invalidateQueries({ queryKey: ["students"] });
      await qc.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
    onError: (err: Error) => setError(err.message),
  });

  const rosterRows = (students.data || []).flatMap((s) =>
    (s.enrollments || []).map((enrollment: any) => ({ student: s, enrollment })),
  ).filter(({ student: s, enrollment }) => {
    if (statusFilter === "active" && enrollment.status !== "ACTIVE") return false;
    if (statusFilter === "inactive" && enrollment.status === "ACTIVE") return false;
    if (statusFilter === "pending" && s.is_active) return false;
    if (courseFilter && enrollment.course_id !== courseFilter && enrollment.offering_id !== courseFilter) return false;
    return true;
  });
  const pageSize = 8;
  const pageCount = Math.max(1, Math.ceil(rosterRows.length / pageSize));
  const pagedRows = rosterRows.slice((page - 1) * pageSize, page * pageSize);

  function toggleCourse(id: string) {
    setCourseIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  const importChoices = offerings.data?.length
    ? offerings.data.map((row) => ({ id: row.id, courseId: row.course_id, label: row.label }))
    : (courses.data || []).map((course) => ({ id: course.id, courseId: course.id, label: `${course.code} — ${course.title}` }));

  function importBody() {
    const choice = importChoices.find((item) => item.id === importCourse);
    const body = new FormData();
    body.append("course_id", choice?.courseId || importCourse);
    if (choice && choice.id !== choice.courseId) body.append("offering_id", choice.id);
    if (importFile) body.append("file", importFile);
    return body;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        kicker="Roster"
        title="Students"
        subtitle="One student login can be enrolled in many offerings. Adding a course never creates a second password."
        actions={
          <button type="button" className="btn-primary" onClick={() => { setAddOpen(true); setError(null); setLookup(null); }}>
            Add / Enroll student
          </button>
        }
      />
      {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
      {notice && <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</p>}
      {addOpen && (
        <div className="fixed inset-0 bg-slate-900/40 flex items-center justify-center p-4 z-20">
          <form
            className="card p-5 max-w-lg w-full space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (!courseIds.length) {
                setError("Select the offering this enrollment belongs to.");
                return;
              }
              if (lookup?.status === "match") enroll.mutate();
              else create.mutate();
            }}
          >
            <h3 className="font-semibold">Add / Enroll student</h3>
            <p className="text-sm text-slate-600">Look up an institutional email or enrollment number first. A matching account is reused. A new account receives at most one activation invitation.</p>
            <label className="block text-sm font-medium">Offering
              <CourseChecks
                courses={offerings.data?.length ? offerings.data.map((row) => ({ id: row.id, code: row.label })) : courses.data || []}
                selected={courseIds}
                onToggle={toggleCourse}
              />
            </label>
            <label className="block text-sm font-medium">Email<input className="field" type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            <label className="block text-sm font-medium">Enrollment number<input className="field" value={enrollment} onChange={(e) => setEnrollment(e.target.value)} /></label>
            <label className="block text-sm font-medium">Full name (new accounts)<input className="field" value={fullName} onChange={(e) => setFullName(e.target.value)} /></label>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-ghost"
                onClick={async () => {
                  try {
                    const params = new URLSearchParams();
                    if (email) params.set("email", email);
                    if (enrollment) params.set("enrollment_number", enrollment);
                    if (courseIds[0]) params.set("offering_id", courseIds[0]);
                    setLookup(await api(`/api/teacher/students/identity?${params}`));
                    setError(null);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Lookup failed");
                  }
                }}
              >
                Find existing student
              </button>
              <button type="submit" className="btn-primary" disabled={create.isPending || enroll.isPending}>
                {lookup?.status === "match" ? "Enroll in selected course" : "Create and enroll"}
              </button>
              <button type="button" className="btn-ghost" onClick={() => setAddOpen(false)}>Cancel</button>
            </div>
            {lookup?.status === "not_found" && <p className="text-sm text-slate-600">No matching student. Submit to create one account and one enrollment.</p>}
            {lookup?.status === "match" && (
              <p className="text-sm text-emerald-800">
                {lookup.student.full_name} · {lookup.student.email} · {lookup.student.enrollment_number || "no enrollment number"}
                {lookup.student.offering_status === "ACTIVE" ? " · already enrolled in this offering" : ""}
                {lookup.student.pending_activation ? " · pending activation (no extra invitation will be sent)" : ""}
              </p>
            )}
            {lookup?.status === "conflict" && <p className="text-sm text-red-700">{lookup.detail}</p>}
            {lookup?.status === "role_conflict" && <p className="text-sm text-red-700">{lookup.detail}</p>}
          </form>
        </div>
      )}
      <div className="card p-5 space-y-3">
        <h3 className="font-semibold">Bulk CSV import</h3>
        <p className="text-sm text-slate-500">Preview first. Existing emails are enrolled without creating a second account.</p>
        <a className="text-sm text-indigo-600" href="/api/teacher/students/import/template">
          Download template
        </a>
        <select className="field" value={importCourse} onChange={(e) => setImportCourse(e.target.value)}>
          <option value="">Select course offering</option>
          {importChoices.map((choice) => (
            <option key={choice.id} value={choice.id}>
              {choice.label}
            </option>
          ))}
        </select>
        <input
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => {
            setImportFile(e.target.files?.[0] || null);
            setPreview(null);
            setImportSummary(null);
          }}
        />
        <div className="flex gap-2">
          <button
            className="btn-ghost"
            type="button"
            onClick={async () => {
              if (!importCourse || !importFile) return setError("Choose a course and CSV file");
              try {
                setPreview(await api("/api/teacher/students/import/preview", { method: "POST", body: importBody() }));
                setError(null);
              } catch (err) {
                setError(err instanceof Error ? err.message : "Preview failed");
              }
            }}
          >
            Preview
          </button>
          <button
            className="btn-primary"
            type="button"
            disabled={!preview || preview.error_count > 0 || importing}
            onClick={async () => {
              if (!importCourse || !importFile || importing) return;
              setImporting(true);
              try {
                const result = await api("/api/teacher/students/import/confirm", { method: "POST", body: importBody() });
                setImportSummary(result);
                setError(null);
                await qc.invalidateQueries({ queryKey: ["students"] });
                await qc.invalidateQueries({ queryKey: ["imports"] });
              } catch (err) {
                setError(err instanceof Error ? err.message : "Import failed");
              } finally {
                setImporting(false);
              }
            }}
          >
            {importing ? "Importing…" : "Confirm import"}
          </button>
        </div>
        {preview && (
          <div className="overflow-x-auto">
            <p className="text-sm text-slate-500 mb-2">
              {preview.row_count} rows · {preview.create_count} new · {preview.existing_count} existing · {preview.error_count} errors
            </p>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-slate-500">
                  <th className="py-1">Row</th>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Status</th>
                  <th>Errors</th>
                </tr>
              </thead>
              <tbody>
                {preview.rows?.map((row: any) => (
                  <tr key={row.row} className="border-t">
                    <td className="py-1">{row.row}</td>
                    <td>{row.full_name}</td>
                    <td>{row.email}</td>
                    <td>{row.status}</td>
                    <td className="text-red-600">{row.errors?.join("; ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {importSummary && (
          <div className="rounded-xl bg-emerald-50 p-3 text-sm">
            Created {importSummary.created}, enrolled {importSummary.enrolled}.
            {importSummary.email_summary ? (
              <p className="mt-1">
                Emails accepted {importSummary.email_summary.accepted}, queued {importSummary.email_summary.queued}, failed{" "}
                {importSummary.email_summary.failed}, skipped {importSummary.email_summary.skipped}. Accepted means the provider took the message, not that it reached an inbox.
              </p>
            ) : null}
          </div>
        )}
        {history.data?.length ? (
          <div>
            <p className="text-sm font-medium">Import history</p>
            {history.data.map((h: any) => (
              <p key={h.id} className="text-xs text-slate-500">
                {h.filename} · created {h.created_count} · enrolled {h.enrolled_count}
              </p>
            ))}
          </div>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-2">
        <input className="field max-w-md" aria-label="Search students" placeholder="Search name, email, or enrollment no." value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="field max-w-xs" aria-label="Filter by course" value={courseFilter} onChange={(e) => { setCourseFilter(e.target.value); setPage(1); }}>
          <option value="">All offerings</option>
          {(offerings.data?.length ? offerings.data : courses.data || []).map((row: any) => (
            <option key={row.id} value={row.id}>{row.label || row.code}</option>
          ))}
        </select>
        <select className="field max-w-xs" aria-label="Filter by account status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All account statuses</option>
          <option value="active">Active</option>
          <option value="pending">Pending activation</option>
          <option value="inactive">Removed from offering</option>
        </select>
      </div>
      {students.isError && (
        <p className="text-sm text-red-600">{(students.error as Error).message || "Could not load students."}</p>
      )}
      {!students.isError && !rosterRows.length && !students.isLoading && (
        <EmptyState title="No visible students" body="Students appear here only if they are enrolled in a course offering you teach." />
      )}
      <div className="overflow-x-auto card">
        <table className="w-full text-sm">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="p-3">Student</th>
              <th>Enrollment no.</th>
              <th>Email</th>
              <th>Program</th>
              <th>Semester</th>
              <th>Section</th>
              <th>Offering</th>
              <th>Status</th>
              <th>Enrolled</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {pagedRows.map(({ student: s, enrollment: e }) => (
              <tr key={`${s.id}-${e.offering_id || e.course_id}`} className="border-t">
                <td className="p-3">{s.full_name}</td>
                <td>{s.enrollment_number || "—"}</td>
                <td>{s.email}</td>
                <td>{e.program || "—"}</td>
                <td>{e.offering_semester || s.semester || "—"}</td>
                <td>{e.section || "—"}</td>
                <td>{e.course_code}</td>
                <td><StatusPill tone={e.status === "ACTIVE" ? "green" : "amber"}>{e.status}</StatusPill></td>
                <td>{e.enrolled_at ? new Date(e.enrolled_at).toLocaleDateString() : "—"}</td>
                <td className="space-x-2 whitespace-nowrap">
                  <button type="button" className="text-indigo-700" onClick={() => setHistoryStudent(s)}>View student</button>
                  <button type="button" className="text-indigo-700" onClick={() => setHistoryStudent(s)}>Exam history</button>
                  {e.status === "ACTIVE" && e.offering_id && (
                    <button type="button" className="text-red-700" onClick={() => setRemoveTarget({ student: s, enrollment: e })}>Remove from course</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="p-3 flex items-center justify-between text-xs text-slate-500">
          <span>{rosterRows.length} enrollment row{rosterRows.length === 1 ? "" : "s"}</span>
          <span className="space-x-2">
            <button type="button" className="btn-ghost" disabled={page <= 1} onClick={() => setPage((n) => n - 1)}>Previous</button>
            <span>Page {page} of {pageCount}</span>
            <button type="button" className="btn-ghost" disabled={page >= pageCount} onClick={() => setPage((n) => n + 1)}>Next</button>
          </span>
        </div>
      </div>
      {removeTarget && (
        <div className="fixed inset-0 bg-slate-900/40 flex items-center justify-center p-4 z-20">
          <div className="card p-5 max-w-lg space-y-3">
            <h3 className="font-semibold">Remove {removeTarget.student.full_name} from this offering?</h3>
            <p className="text-sm text-slate-600">
              This ends the enrollment in {removeTarget.enrollment.course_code}
              {removeTarget.enrollment.section ? ` / Section ${removeTarget.enrollment.section}` : ""}.
              The student account, other enrollments, submitted attempts, marks, and integrity records stay in the database.
            </p>
            <div className="flex gap-2">
              <button type="button" className="btn-ghost" onClick={() => setRemoveTarget(null)}>Cancel</button>
              <button
                type="button"
                className="btn-primary"
                onClick={async () => {
                  try {
                    await api(`/api/teacher/offerings/${removeTarget.enrollment.offering_id}/enrollments/${removeTarget.student.id}/deactivate`, { method: "POST" });
                    setNotice(`${removeTarget.student.full_name} was removed from ${removeTarget.enrollment.course_code}.`);
                    setRemoveTarget(null);
                    await qc.invalidateQueries({ queryKey: ["students"] });
                    await qc.invalidateQueries({ queryKey: ["teacher-dashboard"] });
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "The enrollment was not changed");
                  }
                }}
              >
                Confirm removal
              </button>
            </div>
          </div>
        </div>
      )}
      {historyStudent && (
        <div className="fixed inset-0 bg-slate-900/40 flex items-center justify-center p-4 z-20">
          <div className="card p-5 max-w-lg w-full space-y-3">
            <h3 className="font-semibold">Exam history for {historyStudent.full_name}</h3>
            {historyAttempts.data?.length ? historyAttempts.data.map((row) => (
              <p key={row.attempt_id} className="text-sm">{row.exam_title} · {row.status}{row.results_released && row.obtained_marks != null ? ` · ${row.obtained_marks}/${row.total_marks}` : ""}</p>
            )) : <p className="text-sm text-slate-500">No attempts in offerings you can review.</p>}
            <button type="button" className="btn-ghost" onClick={() => setHistoryStudent(null)}>Close</button>
          </div>
        </div>
      )}
    </div>
  );
}

function enrollNotice(data: any) {
  if (data?.outcome === "created") {
    if (data.email?.status === "FAILED") return "Student created and enrolled. The activation invitation failed; an administrator can retry delivery. No password was emailed.";
    if (data.email?.status === "ACCEPTED_FOR_DELIVERY") return "Student created and enrolled. The activation invitation was accepted for delivery. That is not confirmation it reached an inbox.";
    return "Student created and enrolled. An activation invitation was queued. No password was emailed.";
  }
  if (data?.already_enrolled && !data?.enrolled && !data?.reactivated) return "Student is already enrolled in this course.";
  if (data?.activation === "already_pending") return "Existing student enrolled successfully. Their activation invitation is still pending; a new one was not sent.";
  if (data?.activation === "invitation_expired") return "Existing student enrolled successfully. Their invitation expired; an administrator can resend it. No password was changed.";
  if (data?.reactivated) return "Student re-enrolled in this offering. No password invitation was sent.";
  return "Existing student enrolled successfully. No password invitation was sent.";
}

function CourseChecks({ courses, selected, onToggle }: { courses: any[]; selected: string[]; onToggle: (id: string) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {courses.map((c) => (
        <label key={c.id} className="text-sm flex items-center gap-2 rounded-full border px-3 py-1">
          <input type="checkbox" checked={selected.includes(c.id)} onChange={() => onToggle(c.id)} />
          {c.code}
        </label>
      ))}
    </div>
  );
}
