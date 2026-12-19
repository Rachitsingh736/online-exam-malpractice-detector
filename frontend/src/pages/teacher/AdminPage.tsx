import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { PageHeader } from "../../components/ui";
import { useAuth } from "../../lib/auth";

type TeacherRow = {
  id: string;
  full_name: string;
  email: string;
  is_active: boolean;
  activation_status: "ACTIVE" | "PENDING" | "DEACTIVATED";
  courses: { id: string; code: string; title: string }[];
  blockers?: Record<string, number>;
  can_delete?: boolean;
  latest_email?: { status: string; purpose: string; detail: string } | null;
};

type CourseRow = { id: string; code: string; title: string };

export default function AdminPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const teachers = useQuery({
    queryKey: ["admin-teachers"],
    queryFn: () => api<TeacherRow[]>("/api/admin/teachers"),
    enabled: user?.role === "ADMIN",
  });
  const summary = useQuery({
    queryKey: ["admin-summary"],
    queryFn: () => api<Record<string, number>>("/api/admin/summary"),
    enabled: user?.role === "ADMIN",
  });
  const courses = useQuery({
    queryKey: ["admin-courses"],
    queryFn: () => api<CourseRow[]>("/api/admin/courses"),
    enabled: user?.role === "ADMIN",
  });
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [invite, setInvite] = useState<{ email: string; path: string; delivery: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [teacherId, setTeacherId] = useState("");
  const [courseId, setCourseId] = useState("");
  const [creating, setCreating] = useState(false);
  const [assigning, setAssigning] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editEmail, setEditEmail] = useState("");
  const [confirm, setConfirm] = useState<{ action: "delete" | "deactivate"; teacher: TeacherRow } | null>(null);
  const notifications = useQuery({
    queryKey: ["admin-notifications"],
    queryFn: () => api<any[]>("/api/admin/notifications"),
    enabled: user?.role === "ADMIN",
  });

  if (user?.role !== "ADMIN") {
    return <p className="text-sm text-slate-500">Administrator access is required for institution setup.</p>;
  }

  async function refreshTeachers() {
    await qc.invalidateQueries({ queryKey: ["admin-teachers"] });
    await qc.invalidateQueries({ queryKey: ["admin-courses"] });
    await qc.invalidateQueries({ queryKey: ["courses"] });
  }

  const inviteUrl = invite ? `${window.location.origin}${invite.path}` : "";

  return (
    <div className="space-y-6">
      {summary.data && (
        <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">
          {[
            ["Teachers", summary.data.teachers],
            ["Active teachers", summary.data.active_teachers],
            ["Pending invitations", summary.data.pending_invitations],
            ["Students", summary.data.students],
            ["Subjects", summary.data.subjects ?? 0],
            ["Active offerings", summary.data.active_offerings],
            ["Programs", summary.data.programs],
            ["Published exams", summary.data.published_exams],
            ["Awaiting review", summary.data.attempts_awaiting_review],
          ].map(([label, value]) => (
            <div key={String(label)} className="card p-4">
              <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
              <p className="mt-2 text-2xl font-semibold">{value}</p>
            </div>
          ))}
        </div>
      )}
      <PageHeader
        kicker="Institution"
        title="Administrator"
        subtitle="Invite teachers, then assign the offerings they may teach. Passwords are hashed and are never emailed."
      />
      {summary.data && summary.data.teachers === 0 && summary.data.students === 0 && (summary.data.subjects ?? 0) === 0 && (
        <div className="card p-5 space-y-3">
          <h3 className="font-semibold">This installation has no academic records yet.</h3>
          <p className="text-sm text-slate-600">Create the department, program, academic year, semester, and subject. Then create a course offering and invite a teacher. Every record is saved in the current database.</p>
          <Link className="btn-primary inline-flex" to="/teacher/academics">Create the academic structure</Link>
        </div>
      )}
      {error && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
          {error}
        </p>
      )}
      {notice && (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status">
          {notice}
        </p>
      )}
      {invite && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm space-y-3">
          <p className="font-medium">Development-only invitation for {invite.email}</p>
          <p>{invite.delivery}</p>
          <label className="block text-xs font-medium text-amber-950">
            Activation link
            <input className="field font-mono" readOnly value={inviteUrl} aria-label="Activation link" />
          </label>
          <button
            type="button"
            className="btn-ghost"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(inviteUrl);
                setCopied(true);
              } catch {
                setCopied(false);
                setError("Could not copy the link. Select it from the field above.");
              }
            }}
          >
            {copied ? "Copied" : "Copy link"}
          </button>
        </div>
      )}
      <form
        className="card p-5 space-y-3 max-w-lg"
        onSubmit={async (e) => {
          e.preventDefault();
          if (creating) return;
          setCreating(true);
          setError(null);
          setNotice(null);
          const body = new FormData();
          body.append("full_name", name);
          body.append("email", email);
          try {
            const created = await api<any>("/api/admin/teachers", { method: "POST", body });
            if (created.activation_path) {
              setInvite({
                email: created.email,
                path: created.activation_path,
                delivery: created.delivery,
              });
            } else {
              setInvite(null);
            }
            setCopied(false);
            setName("");
            setEmail("");
            setNotice(
              created.latest_email?.detail ||
                `${created.full_name || created.email} is pending until they open the activation message and choose a password.`,
            );
            await refreshTeachers();
            window.setTimeout(() => void refreshTeachers(), 3000);
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not create teacher");
          } finally {
            setCreating(false);
          }
        }}
      >
        <h3 className="font-semibold">Invite teacher</h3>
        <input className="field" required placeholder="Full name" value={name} onChange={(e) => setName(e.target.value)} />
        <input className="field" required type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <button className="btn-primary" disabled={creating}>
          {creating ? "Creating…" : "Create teacher"}
        </button>
      </form>
      <form
        className="card p-5 space-y-3 max-w-lg"
        onSubmit={async (e) => {
          e.preventDefault();
          if (assigning) return;
          setAssigning(true);
          setError(null);
          setNotice(null);
          try {
            const result = await api<{ status: string; teacher_name: string; course_code: string; course_title: string }>(
              `/api/admin/teachers/${teacherId}/courses/${courseId}`,
              { method: "POST" },
            );
            setNotice(
              result.status === "already_assigned"
                ? `${result.teacher_name} is already assigned to ${result.course_code} — ${result.course_title}.`
                : `Assigned ${result.teacher_name} to ${result.course_code} — ${result.course_title}.`,
            );
            await refreshTeachers();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Assignment failed");
          } finally {
            setAssigning(false);
          }
        }}
      >
        <h3 className="font-semibold">Assign teacher to course</h3>
        <select className="field" aria-label="Teacher account" value={teacherId} onChange={(e) => setTeacherId(e.target.value)} required>
          <option value="">Teacher</option>
          {(teachers.data || []).map((t) => (
            <option key={t.id} value={t.id}>
              {t.full_name}
            </option>
          ))}
        </select>
        <select className="field" aria-label="Course offering" value={courseId} onChange={(e) => setCourseId(e.target.value)} required>
          <option value="">Course</option>
          {(courses.data || []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.code} — {c.title}
            </option>
          ))}
        </select>
        <button className="btn-primary" disabled={assigning}>
          {assigning ? "Assigning…" : "Assign"}
        </button>
      </form>
      <div className="card p-5 space-y-4">
        <div>
          <h3 className="font-semibold">Manage teachers</h3>
          <p className="text-sm text-slate-500 mt-1">Edit a profile, deactivate sign-in, or delete an account that has no exams, questions, attempts, or reviews.</p>
        </div>
        {teachers.isLoading && <p className="text-sm text-slate-500">Loading teachers…</p>}
        {teachers.isError && <p className="text-sm text-red-600">Could not load teachers. {(teachers.error as Error).message}</p>}
        {(teachers.data || []).map((t) => (
          <div key={t.id} className="border-b border-slate-100 pb-3">
            <p className="text-sm font-medium">
              {t.full_name} · {t.email}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Account {t.is_active ? "active" : "inactive"} ·{" "}
              {t.activation_status === "PENDING" ? "Activation pending" : t.activation_status === "DEACTIVATED" ? "Deactivated" : "Activation complete"}
              {t.latest_email ? ` · Invitation ${t.latest_email.status.replace(/_/g, " ").toLowerCase()}` : ""}
              {t.can_delete === false ? " · Academic records are kept, so this account cannot be deleted" : ""}
            </p>
            {editingId === t.id ? (
              <form
                className="mt-3 grid gap-2 sm:grid-cols-[1fr_1fr_auto]"
                onSubmit={async (e) => {
                  e.preventDefault();
                  setBusyId(t.id);
                  setError(null);
                  try {
                    await api(`/api/admin/teachers/${t.id}`, {
                      method: "PATCH",
                      body: JSON.stringify({ full_name: editName, email: editEmail }),
                    });
                    setNotice(`Updated ${editName}.`);
                    setEditingId(null);
                    await refreshTeachers();
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Could not update teacher");
                  } finally {
                    setBusyId(null);
                  }
                }}
              >
                <input className="field" aria-label="Teacher name" value={editName} onChange={(e) => setEditName(e.target.value)} required />
                <input className="field" aria-label="Teacher email" type="email" value={editEmail} onChange={(e) => setEditEmail(e.target.value)} required />
                <div className="flex gap-2">
                  <button className="btn-primary" disabled={busyId === t.id}>
                    Save
                  </button>
                  <button type="button" className="btn-ghost" onClick={() => setEditingId(null)}>
                    Cancel
                  </button>
                </div>
              </form>
            ) : null}
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setEditingId(t.id);
                  setEditName(t.full_name);
                  setEditEmail(t.email);
                }}
              >
                Edit
              </button>
              <button type="button" className="btn-ghost" onClick={() => setConfirm({ action: "deactivate", teacher: t })}>
                Deactivate
              </button>
              <button type="button" className="btn-ghost" onClick={() => setConfirm({ action: "delete", teacher: t })}>
                Delete
              </button>
            </div>
            {t.courses.length ? (
              <ul className="mt-2 space-y-1">
                {t.courses.map((course) => (
                  <li key={course.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span>
                      {course.code} — {course.title}
                    </span>
                    <button
                      type="button"
                      className="text-xs text-red-700"
                      disabled={busyId === `${t.id}:${course.id}`}
                      onClick={async () => {
                        setBusyId(`${t.id}:${course.id}`);
                        setError(null);
                        try {
                          await api(`/api/admin/teachers/${t.id}/courses/${course.id}`, { method: "DELETE" });
                          setNotice(`Removed ${t.full_name} from ${course.code}.`);
                          await refreshTeachers();
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Could not remove assignment");
                        } finally {
                          setBusyId(null);
                        }
                      }}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500 mt-2">No courses assigned. Choose this teacher above and assign a course.</p>
            )}
            {t.activation_status === "PENDING" && (
              <button
                type="button"
                className="btn-ghost mt-2"
                disabled={busyId === t.id}
                onClick={async () => {
                  setBusyId(t.id);
                  setError(null);
                  try {
                    const created = await api<any>(`/api/admin/teachers/${t.id}/activation`, { method: "POST" });
                    if (created.activation_path) {
                      setInvite({ email: created.email, path: created.activation_path, delivery: created.delivery });
                    } else {
                      setInvite(null);
                    }
                    setCopied(false);
                    setNotice(created.latest_email?.detail || `A new invitation was queued for ${created.email}. The previous unused link no longer works.`);
                    await refreshTeachers();
                    window.setTimeout(() => void refreshTeachers(), 3000);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Could not reissue the invitation");
                  } finally {
                    setBusyId(null);
                  }
                }}
              >
                {busyId === t.id ? "Sending…" : "Resend invitation"}
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="card p-5 space-y-3">
        <h3 className="font-semibold">Account invitations</h3>
        <p className="text-sm text-slate-500">Delivery status from the mail provider. Accepted for delivery is not proof the message reached an inbox. Tokens are never shown here for ordinary viewing.</p>
        {!notifications.data?.length && <p className="text-sm text-slate-500">No invitation operations yet.</p>}
        {notifications.data?.slice(0, 20).map((row) => (
          <div key={row.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 py-2 text-sm">
            <div>
              <p>{row.full_name || row.recipient} · {row.purpose}</p>
              <p className="text-xs text-slate-500">{row.status} · {row.detail}</p>
            </div>
            {row.can_retry && (
              <button
                type="button"
                className="btn-ghost"
                onClick={async () => {
                  try {
                    await api(`/api/admin/notifications/${row.id}/retry`, { method: "POST" });
                    setNotice("A new invitation was queued. The previous unused link was revoked.");
                    await qc.invalidateQueries({ queryKey: ["admin-notifications"] });
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Retry failed");
                  }
                }}
              >
                Retry delivery
              </button>
            )}
          </div>
        ))}
      </div>
      {confirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="presentation" onClick={() => setConfirm(null)}>
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="teacher-confirm-title"
            className="card w-full max-w-md p-5 space-y-3"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="teacher-confirm-title" className="font-semibold">
              {confirm.action === "delete" && confirm.teacher.can_delete !== false
                ? `Delete ${confirm.teacher.full_name}?`
                : confirm.action === "delete"
                  ? `Cannot delete ${confirm.teacher.full_name}`
                  : `Deactivate ${confirm.teacher.full_name}?`}
            </h3>
            <p className="text-sm text-slate-600">
              {confirm.action === "delete" && confirm.teacher.can_delete !== false
                ? `This removes ${confirm.teacher.email}, unused invitations, sessions, and course assignments. Courses, students, exams, and other teachers stay in place.`
                : confirm.action === "delete"
                  ? "This account has exams, questions, attempts, reviews, or import history. Those records stay. You can deactivate sign-in instead."
                  : "The teacher cannot sign in. Invitations and sessions are revoked, and active course assignments are removed from the teaching list. Exams and results are not deleted."}
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-ghost" onClick={() => setConfirm(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn-primary"
                disabled={busyId === confirm.teacher.id}
                onClick={async () => {
                  const teacher = confirm.teacher;
                  const deleting = confirm.action === "delete" && teacher.can_delete !== false;
                  setBusyId(teacher.id);
                  setError(null);
                  try {
                    if (deleting) {
                      await api(`/api/admin/teachers/${teacher.id}`, { method: "DELETE" });
                      setNotice(`Deleted ${teacher.full_name}.`);
                    } else {
                      await api(`/api/admin/teachers/${teacher.id}/deactivate`, { method: "POST" });
                      setNotice(`Deactivated ${teacher.full_name}. Academic records were kept.`);
                    }
                    setConfirm(null);
                    await refreshTeachers();
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Could not update the teacher account");
                    setConfirm(null);
                  } finally {
                    setBusyId(null);
                  }
                }}
              >
                {confirm.action === "delete" && confirm.teacher.can_delete !== false ? "Delete account" : "Deactivate account"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
