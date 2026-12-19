import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { PageHeader } from "../../components/ui";

type Structure = {
  institution: { id: string; name: string; code: string };
  departments: { id: string; name: string; code: string; status: string }[];
  programs: { id: string; name: string; code: string }[];
  academic_years: { id: string; label: string }[];
  semesters: { id: string; name: string; program_id: string }[];
  sections: { id: string; name: string }[];
  batches: { id: string; label: string }[];
  offerings: {
    id: string;
    label: string;
    status: string;
    teachers?: string[];
    student_count?: number;
    exam_count?: number;
  }[];
};

const TABS = [
  ["institution", "Institution"],
  ["departments", "Departments"],
  ["programs", "Programs"],
  ["years", "Academic years"],
  ["semesters", "Semesters"],
  ["groups", "Sections & batches"],
  ["subjects", "Subjects"],
  ["offerings", "Course offerings"],
  ["faculty", "Faculty assignments"],
] as const;

export default function AcademicPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const structure = useQuery({
    queryKey: ["academic-structure"],
    queryFn: () => api<Structure>("/api/admin/structure"),
    enabled: user?.role === "ADMIN",
  });
  const courses = useQuery({ queryKey: ["admin-courses"], queryFn: () => api<any[]>("/api/admin/courses"), enabled: user?.role === "ADMIN" });
  const teachers = useQuery({ queryKey: ["admin-teachers"], queryFn: () => api<any[]>("/api/admin/teachers"), enabled: user?.role === "ADMIN" });
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [institutionName, setInstitutionName] = useState("");
  const [courseCode, setCourseCode] = useState("");
  const [courseTitle, setCourseTitle] = useState("");
  const [courseDescription, setCourseDescription] = useState("");
  const [courseDepartment, setCourseDepartment] = useState("");
  const [courseCredits, setCourseCredits] = useState("");
  const [semesterName, setSemesterName] = useState("");
  const [semesterProgram, setSemesterProgram] = useState("");
  const [semesterSequence, setSemesterSequence] = useState("1");
  const [offering, setOffering] = useState({ course_id: "", program_id: "", academic_year_id: "", semester_id: "", section_id: "", batch_id: "" });
  const [assignment, setAssignment] = useState({ offering_id: "", teacher_id: "" });
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("institution");

  if (user?.role !== "ADMIN") return <Navigate to="/403" replace />;

  async function submit(path: string, body: unknown, success: string) {
    setError(null);
    try {
      await api(path, { method: "POST", body: JSON.stringify(body) });
      setNotice(success);
      await qc.invalidateQueries({ queryKey: ["academic-structure"] });
      await qc.invalidateQueries({ queryKey: ["admin-courses"] });
      await qc.invalidateQueries({ queryKey: ["admin-teachers"] });
    } catch (err) {
      setNotice(null);
      setError(err instanceof Error ? err.message : "The change was not saved");
    }
  }

  const data = structure.data;

  return (
    <div className="space-y-6">
      <PageHeader kicker="Institution" title="Academic structure" subtitle="Create each part here. Dropdowns list only records saved in this database." />
      {data && data.departments.length === 0 && data.offerings.length === 0 && (
        <p className="card p-4 text-sm text-slate-600">No department exists yet. Add a department, program, academic year, semester, and subject before creating a course offering. Empty dropdowns mean that record has not been created yet.</p>
      )}
      {error && <p className="text-sm text-red-700" role="alert">{error}</p>}
      {notice && <p className="text-sm text-emerald-800" role="status">{notice}</p>}
      {structure.isLoading && <p className="text-sm text-slate-500">Loading academic records…</p>}
      {data && (
        <>
          <div className="flex flex-wrap gap-2">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" className={tab === id ? "btn-primary" : "btn-ghost"} onClick={() => setTab(id)}>
                {label}
              </button>
            ))}
          </div>

          {tab === "institution" && (
            <form
              className="card p-5 space-y-3 max-w-xl"
              onSubmit={async (event: FormEvent) => {
                event.preventDefault();
                setError(null);
                try {
                  await api("/api/admin/institution", { method: "PATCH", body: JSON.stringify({ name: institutionName || data.institution.name }) });
                  setNotice("Institution name saved.");
                  await qc.invalidateQueries({ queryKey: ["academic-structure"] });
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Could not save the institution");
                }
              }}
            >
              <h3 className="font-semibold">Institution</h3>
              <p className="text-sm text-slate-500">Current name: {data.institution.name} ({data.institution.code})</p>
              <label className="block text-sm font-medium">Name<input className="field" value={institutionName} onChange={(e) => setInstitutionName(e.target.value)} placeholder={data.institution.name} /></label>
              <button className="btn-primary">Save institution</button>
            </form>
          )}

          {tab === "departments" && <NamedForm title="Department" onSubmit={(name, code) => submit("/api/admin/departments", { name, code }, "Department created.")} rows={data.departments.map((row) => `${row.code} — ${row.name}`)} />}
          {tab === "programs" && <NamedForm title="Program" onSubmit={(name, code) => submit("/api/admin/programs", { name, code }, "Program created.")} rows={data.programs.map((row) => `${row.code} — ${row.name}`)} />}
          {tab === "years" && <NamedForm title="Academic year" nameLabel="Label" hideCode onSubmit={(label) => submit("/api/admin/academic-years", { label }, "Academic year created.")} rows={data.academic_years.map((row) => row.label)} />}

          {tab === "semesters" && (
            <form
              className="card p-5 space-y-3 max-w-xl"
              onSubmit={(event) => {
                event.preventDefault();
                void submit("/api/admin/semesters", { program_id: semesterProgram, name: semesterName, sequence: Number(semesterSequence) }, "Semester created.");
                setSemesterName("");
              }}
            >
              <h3 className="font-semibold">Semester</h3>
              <label className="block text-sm font-medium">
                Program
                <select className="field" required value={semesterProgram} onChange={(e) => setSemesterProgram(e.target.value)}>
                  <option value="">Select program</option>
                  {data.programs.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium">Name<input className="field" required value={semesterName} onChange={(e) => setSemesterName(e.target.value)} /></label>
              <label className="block text-sm font-medium">Sequence<input className="field" type="number" min={1} max={20} required value={semesterSequence} onChange={(e) => setSemesterSequence(e.target.value)} /></label>
              <button className="btn-primary">Add semester</button>
              <ul className="text-sm text-slate-600 space-y-1">{data.semesters.map((row) => <li key={row.id}>{row.name}</li>)}</ul>
            </form>
          )}

          {tab === "groups" && (
            <div className="grid lg:grid-cols-2 gap-4">
              <NamedForm title="Section" hideCode onSubmit={(name) => submit("/api/admin/sections", { name }, "Section created.")} rows={data.sections.map((row) => row.name)} />
              <NamedForm title="Batch" nameLabel="Label" hideCode onSubmit={(label) => submit("/api/admin/batches", { label }, "Batch created.")} rows={data.batches.map((row) => row.label)} />
            </div>
          )}

          {tab === "subjects" && (
            <form
              id="add-subject"
              className="card p-5 space-y-3 max-w-xl"
              onSubmit={(event) => {
                event.preventDefault();
                void submit("/api/teacher/courses", {
                  code: courseCode,
                  title: courseTitle,
                  description: courseDescription || null,
                  department_id: courseDepartment || null,
                  credits: courseCredits ? Number(courseCredits) : null,
                }, "Subject saved. It is not assigned to every teacher.");
                setCourseCode("");
                setCourseTitle("");
                setCourseDescription("");
                setCourseCredits("");
              }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">Subjects</h3>
                <button className="btn-primary" type="submit">+ Add New Subject</button>
              </div>
              <p className="text-sm text-slate-500">A subject is the catalog entry. Teachers are assigned later through a course offering.</p>
              <label className="block text-sm font-medium">Subject code<input className="field" required value={courseCode} onChange={(e) => setCourseCode(e.target.value)} /></label>
              <label className="block text-sm font-medium">Subject name<input className="field" required value={courseTitle} onChange={(e) => setCourseTitle(e.target.value)} /></label>
              <label className="block text-sm font-medium">Description<textarea className="field" value={courseDescription} onChange={(e) => setCourseDescription(e.target.value)} /></label>
              <label className="block text-sm font-medium">
                Department
                <select className="field" value={courseDepartment} onChange={(e) => setCourseDepartment(e.target.value)}>
                  <option value="">No department</option>
                  {data.departments.map((row) => <option key={row.id} value={row.id}>{row.code} — {row.name}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium">Default credits<input className="field" type="number" min={0} max={30} value={courseCredits} onChange={(e) => setCourseCredits(e.target.value)} /></label>
              <ul className="text-sm text-slate-600 space-y-1">
                {courses.data?.map((course) => (
                  <li key={course.id}>{course.code} — {course.title}{course.credits != null ? ` · ${course.credits} credits` : ""}</li>
                ))}
              </ul>
            </form>
          )}

          {tab === "offerings" && (
            <form
              className="card p-5 space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                void submit("/api/admin/offerings", {
                  ...offering,
                  semester_id: offering.semester_id || null,
                  section_id: offering.section_id || null,
                  batch_id: offering.batch_id || null,
                }, "Course offering created.");
              }}
            >
              <h3 className="font-semibold">Course offering</h3>
              <p className="text-sm text-slate-500">A subject delivered to one program, semester, section, and batch.</p>
              <div className="grid md:grid-cols-3 gap-3">
                <Select label="Subject" value={offering.course_id} onChange={(course_id) => setOffering({ ...offering, course_id })} options={(courses.data || []).map((row) => ({ id: row.id, label: `${row.code} — ${row.title}` }))} />
                <Select label="Program" value={offering.program_id} onChange={(program_id) => setOffering({ ...offering, program_id })} options={data.programs.map((row) => ({ id: row.id, label: row.name }))} />
                <Select label="Academic year" value={offering.academic_year_id} onChange={(academic_year_id) => setOffering({ ...offering, academic_year_id })} options={data.academic_years.map((row) => ({ id: row.id, label: row.label }))} />
                <Select label="Semester" value={offering.semester_id} onChange={(semester_id) => setOffering({ ...offering, semester_id })} options={data.semesters.map((row) => ({ id: row.id, label: row.name }))} optional />
                <Select label="Section" value={offering.section_id} onChange={(section_id) => setOffering({ ...offering, section_id })} options={data.sections.map((row) => ({ id: row.id, label: row.name }))} optional />
                <Select label="Batch" value={offering.batch_id} onChange={(batch_id) => setOffering({ ...offering, batch_id })} options={data.batches.map((row) => ({ id: row.id, label: row.label }))} optional />
              </div>
              <button className="btn-primary">Create offering</button>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-slate-500">
                    <tr>
                      <th className="py-2">Offering</th>
                      <th>Teacher</th>
                      <th>Students</th>
                      <th>Exams</th>
                      <th>Status</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.offerings.map((row) => (
                      <tr key={row.id} className="border-t">
                        <td className="py-2">{row.label}</td>
                        <td>{row.teachers?.join(", ") || "Unassigned"}</td>
                        <td>{row.student_count ?? "—"}</td>
                        <td>{row.exam_count ?? "—"}</td>
                        <td>{row.status}</td>
                        <td>
                          {row.status === "ACTIVE" && (
                            <button
                              type="button"
                              className="btn-ghost"
                              onClick={() => {
                                if (!window.confirm("Archive this offering? Enrollments and past exams stay in the record.")) return;
                                void api(`/api/admin/offerings/${row.id}`, { method: "PATCH", body: JSON.stringify({ status: "ARCHIVED" }) }).then(async () => {
                                  setNotice("Offering archived. History was kept.");
                                  await qc.invalidateQueries({ queryKey: ["academic-structure"] });
                                }).catch((err: Error) => setError(err.message));
                              }}
                            >
                              Archive
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </form>
          )}

          {tab === "faculty" && (
            <form
              className="card p-5 space-y-3 max-w-xl"
              onSubmit={async (event) => {
                event.preventDefault();
                setError(null);
                try {
                  const result = await api<{ status: string }>(`/api/admin/offerings/${assignment.offering_id}/teachers/${assignment.teacher_id}`, { method: "POST" });
                  setNotice(result.status === "already_assigned" ? "That teacher is already assigned to this offering." : "Teacher assigned to the offering.");
                  await qc.invalidateQueries({ queryKey: ["academic-structure"] });
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Assignment was not saved");
                }
              }}
            >
              <h3 className="font-semibold">Assign teacher to an offering</h3>
              <Select label="Offering" value={assignment.offering_id} onChange={(offering_id) => setAssignment({ ...assignment, offering_id })} options={data.offerings.map((row) => ({ id: row.id, label: row.label }))} />
              <Select label="Teacher" value={assignment.teacher_id} onChange={(teacher_id) => setAssignment({ ...assignment, teacher_id })} options={(teachers.data || []).map((row) => ({ id: row.id, label: row.full_name }))} />
              <button className="btn-primary" disabled={!assignment.offering_id || !assignment.teacher_id}>Assign</button>
              <ul className="text-sm text-slate-600 space-y-1">
                {data.offerings.map((row) => (
                  <li key={row.id}>{row.label}: {row.teachers?.join(", ") || "Unassigned"}</li>
                ))}
              </ul>
            </form>
          )}
        </>
      )}
    </div>
  );
}

function NamedForm({ title, onSubmit, rows, hideCode = false, nameLabel = "Name" }: { title: string; onSubmit: (name: string, code: string) => Promise<void> | void; rows: string[]; hideCode?: boolean; nameLabel?: string }) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  return (
    <form
      className="card p-5 space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        void onSubmit(name, hideCode ? name : code);
        setName("");
        setCode("");
      }}
    >
      <h3 className="font-semibold">{title}</h3>
      <label className="block text-sm font-medium">{nameLabel}<input className="field" required value={name} onChange={(e) => setName(e.target.value)} /></label>
      {!hideCode && <label className="block text-sm font-medium">Code<input className="field" required value={code} onChange={(e) => setCode(e.target.value)} /></label>}
      <button className="btn-primary">Add {title.toLowerCase()}</button>
      <ul className="text-sm text-slate-600 space-y-1">{rows.map((row) => <li key={row}>{row}</li>)}</ul>
    </form>
  );
}

function Select({ label, value, onChange, options, optional = false }: { label: string; value: string; onChange: (value: string) => void; options: { id: string; label: string }[]; optional?: boolean }) {
  return (
    <label className="block text-sm font-medium">
      {label}
      <select className="field" required={!optional} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{optional ? "Not set" : options.length ? `Select ${label.toLowerCase()}` : `No ${label.toLowerCase()} records yet`}</option>
        {options.map((option) => (
          <option key={option.id} value={option.id}>{option.label}</option>
        ))}
      </select>
    </label>
  );
}
