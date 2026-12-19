import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useState } from "react";
import { api } from "../../lib/api";
import { EmptyState, ErrorBanner, PageHeader } from "../../components/ui";

export default function QuestionBankPage() {
  const [q, setQ] = useState("");
  const [courseId, setCourseId] = useState("");
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<any[]>("/api/teacher/courses") });
  const qc = useQueryClient();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["questions", q],
    queryFn: () => api<any[]>(`/api/teacher/questions${q ? `?q=${encodeURIComponent(q)}` : ""}`),
    retry: false,
  });
  const archive = useMutation({
    mutationFn: (id: string) => api(`/api/teacher/questions/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["questions"] }),
  });
  return (
    <div className="space-y-4">
      <PageHeader
        title="Question bank"
        subtitle="Questions you own or that belong to a course you teach."
        actions={
          <Link to="/teacher/questions/new" className="btn-primary">
            New question
          </Link>
        }
      />
      <PdfImport />
      <input className="field max-w-md" placeholder="Search question text" value={q} onChange={(e) => setQ(e.target.value)} />
      {isLoading && <p>Loading…</p>}
      {isError && <ErrorBanner title="Could not load questions" body={(error as Error).message} onRetry={() => void refetch()} />}
      {!isError && !isLoading && !data?.length && <EmptyState title="No questions yet" body="Add four-option items before building an exam." />}
      <select className="field max-w-xs" aria-label="Filter by course" value={courseId} onChange={(e) => setCourseId(e.target.value)}>
        <option value="">All courses</option>
        {courses.data?.map((course) => (
          <option key={course.id} value={course.id}>{course.code} — {course.title}</option>
        ))}
      </select>
      <div className="space-y-3">
        {data?.filter((item) => !courseId || item.course_id === courseId).map((item) => (
          <div key={item.id} className="card p-4 flex items-start justify-between gap-4">
            <div>
              <p className="font-medium">{item.text}</p>
              <p className="text-xs text-slate-500 mt-1">
                {item.topic || "No topic"} · {item.difficulty || "Unspecified"} · {item.marks} mark(s)
              </p>
            </div>
            <div className="flex gap-3 text-sm">
              {item.can_edit !== false ? (
                <>
                  <Link className="text-indigo-600" to={`/teacher/questions/${item.id}/edit`}>
                    Edit
                  </Link>
                  <button className="text-rose-600" onClick={() => archive.mutate(item.id)}>
                    Archive
                  </button>
                </>
              ) : (
                <span className="text-xs text-slate-500">Shared · view only</span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function PdfImport() {
  const qc = useQueryClient();
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<any[]>("/api/teacher/courses") });
  const [courseId, setCourseId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <section className="card p-5 space-y-3">
      <h3 className="font-semibold">Import questions from PDF</h3>
      <p className="text-sm text-slate-500">
        Supported text format: numbered questions, options A–D, and a line such as Answer: A. Scanned image PDFs are not read. Nothing is saved until you confirm the preview.
      </p>
      <label className="block text-sm font-medium">
        Course
        <select className="field" value={courseId} onChange={(e) => setCourseId(e.target.value)}>
          <option value="">Select a course</option>
          {courses.data?.map((course) => (
            <option key={course.id} value={course.id}>{course.code} — {course.title}</option>
          ))}
        </select>
      </label>
      <input className="text-sm" type="file" accept="application/pdf,.pdf" onChange={(e) => { setFile(e.target.files?.[0] || null); setPreview(null); }} />
      <a className="text-sm text-indigo-700" href="/api/teacher/questions/import/csv/template">Download question CSV template</a>
      <input
        className="text-sm"
        type="file"
        accept=".csv,text/csv"
        onChange={async (event) => {
          const csv = event.target.files?.[0];
          if (!courseId || !csv) {
            setError("Choose a course and a CSV file.");
            return;
          }
          const body = new FormData();
          body.append("course_id", courseId);
          body.append("file", csv);
          setBusy(true);
          setError(null);
          try {
            setPreview(await api("/api/teacher/questions/import/csv/preview", { method: "POST", body }));
          } catch (err) {
            setError(err instanceof Error ? err.message : "The CSV could not be read");
          } finally {
            setBusy(false);
          }
        }}
      />
      <div className="flex gap-2">
        <button
          type="button"
          className="btn-ghost"
          disabled={busy}
          onClick={async () => {
            if (!courseId || !file) return setError("Choose a course and a PDF.");
            const body = new FormData();
            body.append("course_id", courseId);
            body.append("file", file);
            setBusy(true);
            setError(null);
            try {
              setPreview(await api("/api/teacher/questions/import/pdf/preview", { method: "POST", body }));
            } catch (err) {
              setError(err instanceof Error ? err.message : "The PDF could not be read");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Reading…" : "Preview PDF"}
        </button>
        <button
          type="button"
          className="btn-primary"
          disabled={busy || !preview?.questions?.some((item: any) => item.valid)}
          onClick={async () => {
            setBusy(true);
            setError(null);
            try {
              const result = await api<any>("/api/teacher/questions/import/pdf/confirm", {
                method: "POST",
                body: JSON.stringify({ course_id: courseId, questions: preview.questions.filter((item: any) => item.valid) }),
              });
              setNotice(`Saved ${result.created}. Skipped ${result.skipped}. Rejected ${result.rejected}.`);
              setPreview(null);
              await qc.invalidateQueries({ queryKey: ["questions"] });
            } catch (err) {
              setError(err instanceof Error ? err.message : "Import was not saved");
            } finally {
              setBusy(false);
            }
          }}
        >
          Confirm valid questions
        </button>
      </div>
      {error && <p className="text-sm text-red-700">{error}</p>}
      {notice && <p className="text-sm text-emerald-800">{notice}</p>}
      {preview && (
        <div className="space-y-2">
          <p className="text-sm text-slate-500">{preview.count} question{preview.count === 1 ? "" : "s"} detected.</p>
          {preview.questions.map((item: any, index: number) => (
            <div key={item.number} className="rounded-xl border p-3 text-sm space-y-2">
              <label className="block font-medium">
                {item.number}.
                <textarea
                  className="field mt-1"
                  value={item.text}
                  onChange={(event) => {
                    const questions = preview.questions.map((row: any, rowIndex: number) =>
                      rowIndex === index ? { ...row, text: event.target.value, warnings: [], valid: Boolean(event.target.value && row.answer) } : row,
                    );
                    setPreview({ ...preview, questions });
                  }}
                />
              </label>
              {item.options.map((option: any, optionIndex: number) => (
                <label key={option.letter} className="block">
                  {option.letter}
                  <input
                    className="field"
                    value={option.text}
                    onChange={(event) => {
                      const questions = preview.questions.map((row: any, rowIndex: number) => {
                        if (rowIndex !== index) return row;
                        const options = row.options.map((current: any, currentIndex: number) =>
                          currentIndex === optionIndex ? { ...current, text: event.target.value } : current,
                        );
                        return { ...row, options, warnings: [] };
                      });
                      setPreview({ ...preview, questions });
                    }}
                  />
                </label>
              ))}
              <p className="mt-1">Detected answer: {item.answer || "none"}</p>
              {item.warnings?.length ? <p className="text-amber-700">{item.warnings.join(" ")}</p> : null}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
