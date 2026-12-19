import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router-dom";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api } from "../../lib/api";
import { formatSchedule, localInputToIso, parseDateInput } from "../../lib/time";
import { ErrorBanner, PageHeader } from "../../components/ui";

type Offering = {
  id: string;
  course_id: string;
  course_code?: string;
  course_title?: string;
  program?: string | null;
  semester?: string | null;
  section?: string | null;
  academic_year?: string | null;
  label?: string;
};

type Subject = { id: string; code: string; title: string };

type BankQuestion = {
  id: string;
  text: string;
  marks: number;
  topic?: string | null;
  difficulty?: string | null;
  course_id?: string | null;
  archived?: boolean;
  owned?: boolean | null;
};

const REASON_COPY: Record<string, string> = {
  archived: "Question archived",
  wrong_subject: "Question belongs to another subject",
  not_shared: "Question is no longer shared with you",
  removed: "Question was removed",
  invalid_options: "Question selection is outdated",
};

const STEPS = ["Exam details", "Select questions", "Review & save"] as const;

export default function ExamFormPage() {
  const { examId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [duration, setDuration] = useState(25);
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [errorReason, setErrorReason] = useState<string | null>(null);
  const [courseId, setCourseId] = useState("");
  const [offeringId, setOfferingId] = useState("");
  const [startsAt, setStartsAt] = useState("");
  const [endsAt, setEndsAt] = useState("");
  const [step, setStep] = useState(1);
  const [search, setSearch] = useState("");
  const [topic, setTopic] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const courses = useQuery({ queryKey: ["courses"], queryFn: () => api<Subject[]>("/api/teacher/courses") });
  const offerings = useQuery({ queryKey: ["teacher-offerings"], queryFn: () => api<Offering[]>("/api/teacher/offerings") });
  const offering = (offerings.data || []).find((row) => row.id === offeringId);
  const subject = (courses.data || []).find((row) => row.id === courseId);

  const questions = useQuery({
    queryKey: ["exam-questions", courseId],
    enabled: Boolean(courseId) || Boolean(examId),
    queryFn: () =>
      api<BankQuestion[]>(
        courseId
          ? `/api/teacher/questions?course_id=${encodeURIComponent(courseId)}&for_exam=true`
          : "/api/teacher/questions?for_exam=true",
      ),
  });
  const exam = useQuery({
    queryKey: ["exam", examId],
    enabled: Boolean(examId),
    queryFn: () => api<{ title: string; instructions?: string; duration_minutes: number; questions: { source_question_id?: string }[]; course_id?: string; offering_id?: string }>(
      `/api/teacher/exams/${examId}`,
    ),
  });

  useEffect(() => {
    if (exam.data) {
      setTitle(exam.data.title);
      setInstructions(exam.data.instructions || "");
      setDuration(exam.data.duration_minutes);
      setSelected(exam.data.questions.map((q) => q.source_question_id).filter((id): id is string => Boolean(id)));
      setCourseId(exam.data.course_id || "");
      setOfferingId(exam.data.offering_id || "");
    }
  }, [exam.data]);

  useEffect(() => {
    const ids = new Set((questions.data || []).map((item) => item.id));
    setSelected((prev) => {
      if (!ids.size) return prev;
      const next = prev.filter((id) => ids.has(id));
      return next.length === prev.length ? prev : next;
    });
  }, [questions.data, courseId]);

  const eligible = questions.data || [];
  const visibleQuestions = useMemo(
    () =>
      eligible.filter((q) => {
        if (search && !String(q.text).toLowerCase().includes(search.toLowerCase())) return false;
        if (topic && q.topic !== topic) return false;
        if (difficulty && q.difficulty !== difficulty) return false;
        return true;
      }),
    [eligible, search, topic, difficulty],
  );
  const topics = useMemo(
    () => Array.from(new Set(eligible.map((q) => q.topic).filter((item): item is string => Boolean(item)))),
    [eligible],
  );
  const difficulties = useMemo(
    () => Array.from(new Set(eligible.map((q) => q.difficulty).filter((item): item is string => Boolean(item)))),
    [eligible],
  );
  const selectedRows = eligible.filter((q) => selected.includes(q.id));
  const total = selectedRows.reduce((sum, q) => sum + Number(q.marks || 0), 0);

  const saveInFlight = useRef(false);
  const save = useMutation({
    mutationFn: async () => {
      if (examId) {
        await api(`/api/teacher/exams/${examId}`, {
          method: "PUT",
          body: JSON.stringify({ title, instructions, duration_minutes: duration }),
        });
        return examId;
      }
      if (!offeringId && !courseId) throw new Error("Choose a course offering assigned to you.");
      if (!selected.length) throw new Error("Select at least one eligible question.");
      const open = parseDateInput(startsAt);
      const close = parseDateInput(endsAt);
      if (startsAt && !open) throw new Error("Opening time is not a valid date.");
      if (endsAt && !close) throw new Error("Closing time is not a valid date.");
      if (open && close && close <= open) throw new Error("The end time must be after the start time.");
      const created = await api<{ id: string }>("/api/teacher/exams", {
        method: "POST",
        body: JSON.stringify({
          title,
          instructions,
          duration_minutes: duration,
          question_ids: selected,
          course_id: courseId || null,
          offering_id: offeringId || null,
          availability_start_at: localInputToIso(startsAt),
          availability_end_at: localInputToIso(endsAt),
        }),
      });
      if (!created?.id) throw new Error("The exam was not saved. Try again.");
      return created.id;
    },
    onSuccess: (id) => {
      setError(null);
      setErrorReason(null);
      void qc.invalidateQueries({ queryKey: ["exams"] });
      navigate(`/teacher/exams/${id}/assign`);
    },
    onError: (err: Error) => {
      const apiErr = err as ApiError;
      setError(err.message);
      setErrorReason(apiErr.reason || apiErr.code || null);
    },
    onSettled: () => {
      saveInFlight.current = false;
    },
  });

  function applyOffering(nextId: string) {
    const next = offerings.data?.find((row) => row.id === nextId);
    setOfferingId(nextId);
    setCourseId(next?.course_id || "");
    setSelected([]);
    setSearch("");
    setTopic("");
    setDifficulty("");
    setError(null);
    setErrorReason(null);
  }

  function continueFrom(current: number) {
    if (current === 1) {
      if (!title.trim() || (!examId && !courseId)) {
        setError("Enter a title and choose a course offering assigned to you.");
        return;
      }
      const open = parseDateInput(startsAt);
      const close = parseDateInput(endsAt);
      if (startsAt && !open) {
        setError("Opening time is not a valid date.");
        return;
      }
      if (endsAt && !close) {
        setError("Closing time is not a valid date.");
        return;
      }
      if (open && close && close <= open) {
        setError("Closing time must be after opening time.");
        return;
      }
      if (!duration || duration < 1) {
        setError("Enter a duration of at least one minute.");
        return;
      }
    }
    if (current === 2) {
      const stillValid = selected.filter((id) => eligible.some((q) => q.id === id));
      if (stillValid.length !== selected.length) {
        setSelected(stillValid);
        setError("One of your selected questions is no longer available for this exam. Review your question selection before continuing.");
        return;
      }
      if (!stillValid.length) {
        setError("Select at least one eligible question.");
        return;
      }
    }
    setError(null);
    setErrorReason(null);
    setStep(current + 1);
  }

  return (
    <form
      className="space-y-4 pb-8"
      onSubmit={(e) => {
        e.preventDefault();
        if (step !== 3 || save.isPending || saveInFlight.current) return;
        saveInFlight.current = true;
        save.mutate();
      }}
    >
      <PageHeader
        title={examId ? "Edit exam" : "New exam"}
        subtitle="Three steps: exam details, eligible questions from this subject bank, then review and save a draft. Students are assigned after the draft is stored."
      />
      <ol className="flex flex-wrap gap-2" aria-label="Exam wizard steps">
        {STEPS.map((label, index) => {
          const n = index + 1;
          const active = step === n;
          return (
            <li
              key={label}
              className={`rounded-full px-3 py-1.5 text-sm ${active ? "bg-indigo-600 text-white" : n < step ? "bg-indigo-50 text-indigo-800" : "bg-slate-100 text-slate-600"}`}
            >
              {n}. {label}
            </li>
          );
        })}
      </ol>

      {step === 1 && (
        <div className="card p-5 space-y-3">
          <label className="block text-sm font-medium">
            Exam title
            <input className="field" required value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          {offerings.data?.length ? (
            <label className="block text-sm font-medium">
              Subject and course offering
              <select className="field" value={offeringId} disabled={Boolean(examId)} onChange={(e) => applyOffering(e.target.value)}>
                <option value="">Select an offering assigned to you</option>
                {offerings.data.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label className="block text-sm font-medium">
              Subject
              <select className="field" value={courseId} onChange={(e) => setCourseId(e.target.value)} disabled={Boolean(examId)} required={!examId}>
                <option value="">{examId ? "No course (legacy record)" : "Select a subject"}</option>
                {courses.data?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} — {c.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          <dl className="grid sm:grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-slate-500">Program</dt>
              <dd>{offering?.program || "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Semester</dt>
              <dd>{offering?.semester || "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Section</dt>
              <dd>{offering?.section || "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Academic year</dt>
              <dd>{offering?.academic_year || "—"}</dd>
            </div>
          </dl>
          <div className="grid sm:grid-cols-2 gap-3">
            <label className="block text-sm font-medium">
              Opening time
              <input className="field" type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} />
            </label>
            <label className="block text-sm font-medium">
              Closing time
              <input className="field" type="datetime-local" value={endsAt} onChange={(e) => setEndsAt(e.target.value)} />
            </label>
          </div>
          <p className="text-xs text-slate-500">Times are entered in your local timezone and stored in UTC. Closing time must be after opening time. An in-progress attempt ends at the earlier of remaining duration and this closing time.</p>
          <label className="block text-sm font-medium">
            Instructions
            <textarea className="field min-h-28" value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Exam instructions" />
          </label>
          <label className="text-sm font-medium">
            Duration (minutes)
            <input className="ml-2 rounded-xl border px-3 py-2 w-24" type="number" min={1} value={duration} onChange={(e) => setDuration(Number(e.target.value))} />
          </label>
        </div>
      )}

      {step === 2 && (
        <div className="space-y-3">
          <div className="card p-4 space-y-3">
            <p className="text-sm">
              Subject:{" "}
              <span className="font-medium">
                {subject ? `${subject.code} — ${subject.title}` : offering?.course_code || "Select an offering first"}
              </span>
            </p>
            <div className="grid md:grid-cols-3 gap-2">
              <input className="field" placeholder="Search questions" value={search} onChange={(e) => setSearch(e.target.value)} />
              <select className="field" aria-label="Topic filter" value={topic} onChange={(e) => setTopic(e.target.value)}>
                <option value="">All topics</option>
                {topics.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
              <select className="field" aria-label="Difficulty filter" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                <option value="">All difficulties</option>
                {difficulties.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setSelected(visibleQuestions.map((q) => q.id));
                  setError(null);
                }}
              >
                Select all eligible questions
              </button>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setSelected([]);
                  setError(null);
                }}
              >
                Clear selection
              </button>
            </div>
          </div>
          <div className="sticky top-0 z-10 card p-3 text-sm flex flex-wrap gap-4">
            <span>Selected: {selected.length}</span>
            <span>Total marks: {total}</span>
          </div>
          <div className="space-y-2 max-h-[28rem] overflow-auto pb-24">
            {visibleQuestions.map((q) => (
              <label key={q.id} className="card p-3 flex gap-3 items-start">
                <input
                  type="checkbox"
                  checked={selected.includes(q.id)}
                  onChange={(e) => {
                    setError(null);
                    setErrorReason(null);
                    setSelected(e.target.checked ? [...selected, q.id] : selected.filter((id) => id !== q.id));
                  }}
                />
                <span className="text-sm space-y-1">
                  <span className="block">{q.text}</span>
                  <span className="block text-xs text-slate-500">
                    {q.marks} mark(s) · {q.topic || "No topic"} · {q.difficulty || "Unspecified"} · {q.archived ? "Archived" : "Active"}
                    {q.owned === false ? " · Shared" : ""}
                  </span>
                </span>
              </label>
            ))}
            {!visibleQuestions.length && <p className="text-sm text-slate-500">No eligible questions for this offering.</p>}
          </div>
        </div>
      )}

      {step === 3 && (
        <div className="card p-4 text-sm space-y-2" data-testid="exam-review">
          <h3 className="text-lg font-semibold">Review & save</h3>
          <p>
            <span className="text-slate-500">Title:</span> {title}
          </p>
          <p>
            <span className="text-slate-500">Subject:</span> {subject ? `${subject.code} — ${subject.title}` : offering?.course_code || "Not selected"}
          </p>
          <p>
            <span className="text-slate-500">Offering:</span> {offering?.label || "Not selected"}
          </p>
          <p>
            <span className="text-slate-500">Program:</span> {offering?.program || "—"}
          </p>
          <p>
            <span className="text-slate-500">Semester:</span> {offering?.semester || "—"}
          </p>
          <p>
            <span className="text-slate-500">Section:</span> {offering?.section || "—"}
          </p>
          <p>
            <span className="text-slate-500">Academic year:</span> {offering?.academic_year || "—"}
          </p>
          <p>
            <span className="text-slate-500">Questions:</span> {selected.length}
          </p>
          <p>
            <span className="text-slate-500">Total marks:</span> {total}
          </p>
          <p>
            <span className="text-slate-500">Duration:</span> {duration} minutes
          </p>
          <p>
            <span className="text-slate-500">Opens:</span> {startsAt ? formatSchedule(startsAt, "Invalid opening time") : "Available when published"}
          </p>
          <p>
            <span className="text-slate-500">Closes:</span> {endsAt ? formatSchedule(endsAt, "Invalid closing time") : "No closing time"}
          </p>
          <p>
            <span className="text-slate-500">Instructions:</span> {instructions.trim() || "None"}
          </p>
          <p>
            <span className="text-slate-500">Shuffle:</span> Question order and option order are randomized independently for each student and stay fixed for that attempt.
          </p>
          <p>
            <span className="text-slate-500">Student eligibility:</span> Only students enrolled in this offering can be assigned. Other sections cannot be included.
          </p>
          <ul className="list-disc pl-5 space-y-1">
            {selectedRows.map((q) => (
              <li key={q.id}>
                {q.text} <span className="text-slate-500">({q.marks} marks)</span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-500">Save draft stores the exam without publishing. Assign students on the next screen. Publish is a separate action.</p>
        </div>
      )}

      {error && (
        <ErrorBanner
          title={errorReason ? REASON_COPY[errorReason] || "Question selection needs review" : "Exam could not be saved"}
          body={error}
        />
      )}
      {error && (errorReason || save.isError) && step !== 2 && (
        <button type="button" className="btn-ghost" onClick={() => setStep(2)}>
          Review questions
        </button>
      )}

      <div className="sticky bottom-0 z-20 bg-slate-50/95 backdrop-blur py-3 flex gap-2 border-t border-slate-200">
        {step > 1 && (
          <button type="button" className="btn-ghost" onClick={() => setStep(step - 1)}>
            Back
          </button>
        )}
        {step < 3 && (
          <button type="button" className="btn-primary" onClick={() => continueFrom(step)}>
            Continue
          </button>
        )}
        {step === 3 && (
          <button className="btn-primary" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save draft and assign students"}
          </button>
        )}
      </div>
    </form>
  );
}
