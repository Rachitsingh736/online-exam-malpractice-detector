import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { formatClock, parseUtcMillis } from "../../lib/time";
import { clsx } from "../../lib/utils";
import { AttemptQueue, type SaveProgress } from "../../lib/attemptQueue";
import { useAuth } from "../../lib/auth";

type Option = { attempt_option_ref: string; label: string; text: string };
type Question = {
  attempt_question_ref: string;
  display_number: number;
  text: string;
  marks: number;
  options: Option[];
  selected_attempt_option_ref: string | null;
  marked_for_review?: boolean;
};
type Attempt = {
  attempt_ref: string;
  exam_title: string;
  course_code?: string;
  status: string;
  server_time: string;
  deadline_at: string;
  remaining_seconds: number | null;
  questions: Question[];
};

type Phase = "LOADING" | "IN_PROGRESS" | "SUBMITTING" | "ERROR";

export default function ExamRunnerPage() {
  const { attemptRef } = useParams();
  const { user } = useAuth();
  return attemptRef && user
    ? <Runner key={user.id + ":" + attemptRef} attemptRef={attemptRef} userId={user.id} />
    : null;
}

function Runner({ attemptRef, userId }: { attemptRef: string; userId: string }) {
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [index, setIndex] = useState(0);
  const [progress, setProgress] = useState<SaveProgress>({ pending: 0, saved: false, retry: false, volatile: false });
  const [notice, setNotice] = useState("");
  const [blockedSubmit, setBlockedSubmit] = useState(false);
  const queue = useRef<AttemptQueue | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>("LOADING");
  const [remaining, setRemaining] = useState<number | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [awayNotice, setAwayNotice] = useState(false);
  const currentRef = useRef<string | undefined>(undefined);
  const idleTimer = useRef<number | null>(null);
  const idleOpen = useRef(false);
  const submitLock = useRef(false);
  const remainingEnd = useRef<number | null>(null);
  const base = "/api/student/attempts/" + encodeURIComponent(attemptRef);
  const receipt = "/student/attempts/" + encodeURIComponent(attemptRef) + "/submitted";
  const locked = phase !== "IN_PROGRESS" || remaining === 0;

  const pushEvent = useCallback((type: string, ref?: string, meta?: Record<string, boolean>) => {
    if (!submitLock.current) queue.current?.event(type, ref, meta);
  }, []);

  const flushEvents = useCallback(() => {
    if (!submitLock.current) void queue.current?.flushEvents();
  }, []);

  const syncClock = useCallback((data: Attempt) => {
    const deadline = parseUtcMillis(data.deadline_at);
    const server = parseUtcMillis(data.server_time);
    const ms = deadline != null && server != null ? deadline - server : (data.remaining_seconds ?? NaN) * 1000;
    if (!Number.isFinite(ms)) throw new Error("Missing server time. Refresh to retry.");
    remainingEnd.current = performance.now() + Math.max(0, ms);
    setRemaining(Math.max(0, ms));
  }, []);

  useEffect(() => {
    let cancelled = false;
    const q = new AttemptQueue(userId, attemptRef, setProgress);
    void api<Attempt>(base, { signal: AbortSignal.timeout(15000) }).then(data => {
      if (cancelled) return;
      if (data.attempt_ref !== attemptRef) throw new Error("Attempt mismatch. Refresh to retry.");
      if (data.status !== "IN_PROGRESS") {
        q.close(true);
        navigate(receipt, { replace: true });
        return;
      }
      syncClock(data);
      queue.current = q;
      setAttempt({ ...data, questions: q.restore(data.questions) });
      q.event("SESSION_RESUME");
      if (remainingEnd.current! > performance.now()) void q.flushAnswers();
      setPhase("IN_PROGRESS");
    }).catch(err => {
      if (cancelled) return;
      setError(err instanceof Error ? err.message : "Could not load the exam");
      setPhase("ERROR");
    });
    return () => {
      cancelled = true;
      q.close();
      queue.current = null;
    };
  }, [attemptRef, base, navigate, receipt, syncClock, userId]);

  useEffect(() => {
    if (phase !== "IN_PROGRESS" || remainingEnd.current == null) return;
    let stopped = false;
    let checking = false;
    let nextCheck = 0;
    // The server finalizes expired attempts. A disconnected clock cannot submit early.
    const tick = () => {
      const now = performance.now();
      const left = Math.max(0, remainingEnd.current! - now);
      setRemaining(left);
      if (left > 0 || checking || submitLock.current || now < nextCheck) return;
      checking = true;
      setConfirm(false);
      setNotice("Checking the deadline with the server…");
      void api<Attempt>(base, { signal: AbortSignal.timeout(6000) }).then(data => {
        if (stopped) return;
        if (data.status !== "IN_PROGRESS") {
          queue.current?.close(true);
          navigate(receipt, { replace: true });
        } else {
          syncClock(data);
          setNotice("");
        }
      }).catch(() => {
        if (!stopped) setNotice("Reconnect to confirm the exam status. Only answers received before the deadline count.");
      }).finally(() => {
        nextCheck = performance.now() + 3000;
        checking = false;
      });
    };
    tick();
    const id = window.setInterval(tick, 250);
    return () => { stopped = true; window.clearInterval(id); };
  }, [phase, base, navigate, receipt, syncClock]);

  useEffect(() => {
    if (locked) return;
    const retry = () => {
      if (!submitLock.current) void queue.current?.flushAnswers();
    };
    const resume = () => { retry(); flushEvents(); };
    const saves = window.setInterval(retry, 4000);
    const events = window.setInterval(() => {
      pushEvent("HEARTBEAT", currentRef.current, { online: navigator.onLine });
      flushEvents();
    }, 15000);
    window.addEventListener("online", resume);
    return () => {
      window.clearInterval(saves);
      window.clearInterval(events);
      window.removeEventListener("online", resume);
    };
  }, [flushEvents, pushEvent, locked]);

  const question = attempt?.questions[index];
  currentRef.current = question?.attempt_question_ref;

  useEffect(() => {
    if (!question) return;
    pushEvent("QUESTION_VIEW", question.attempt_question_ref);
    return () => pushEvent("QUESTION_LEAVE", question.attempt_question_ref);
  }, [question?.attempt_question_ref, pushEvent]);

  useEffect(() => {
    if (locked) return;
    let hidden = document.visibilityState === "hidden";
    let blurred = !document.hasFocus();
    const onVis = () => {
      const next = document.visibilityState === "hidden";
      if (next === hidden) return;
      hidden = next;
      pushEvent(next ? "DOCUMENT_HIDDEN" : "DOCUMENT_VISIBLE");
      if (!next) setAwayNotice(true);
    };
    const onBlur = () => {
      if (blurred) return;
      blurred = true;
      pushEvent("WINDOW_BLUR");
    };
    const onFocus = () => {
      if (!blurred) return;
      blurred = false;
      pushEvent("WINDOW_FOCUS");
    };
    const onCopy = () => pushEvent("COPY_EVENT", currentRef.current);
    const onPaste = () => pushEvent("PASTE_EVENT", currentRef.current);
    const onOnline = () => pushEvent("CONNECTIVITY_CHANGE", undefined, { online: navigator.onLine });
    const bumpIdle = () => {
      if (idleOpen.current) {
        pushEvent("IDLE_END", currentRef.current);
        idleOpen.current = false;
      }
      if (idleTimer.current) window.clearTimeout(idleTimer.current);
      idleTimer.current = window.setTimeout(() => {
        idleOpen.current = true;
        pushEvent("IDLE_START", currentRef.current);
      }, 60000);
    };
    const onHide = () => {
      void flushEvents();
    };
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("blur", onBlur);
    window.addEventListener("focus", onFocus);
    document.addEventListener("copy", onCopy);
    document.addEventListener("paste", onPaste);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOnline);
    window.addEventListener("mousemove", bumpIdle);
    window.addEventListener("keydown", bumpIdle);
    window.addEventListener("pagehide", onHide);
    bumpIdle();
    return () => {
      if (idleTimer.current) window.clearTimeout(idleTimer.current);
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("copy", onCopy);
      document.removeEventListener("paste", onPaste);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOnline);
      window.removeEventListener("mousemove", bumpIdle);
      window.removeEventListener("keydown", bumpIdle);
      window.removeEventListener("pagehide", onHide);
    };
  }, [flushEvents, pushEvent, locked]);

  function choose(optionRef: string) {
    if (locked || submitLock.current || !question || !queue.current) return;
    const prev = question.selected_attempt_option_ref;
    const id = question.attempt_question_ref;
    setAttempt(data => data && ({
      ...data,
      questions: data.questions.map(q => q.attempt_question_ref === id ? { ...q, selected_attempt_option_ref: optionRef } : q),
    }));
    pushEvent(prev && prev !== optionRef ? "ANSWER_CHANGED" : "ANSWER_SELECTED", id);
    queue.current.choose(id, optionRef);
  }

  async function submit() {
    const q = queue.current;
    if (!q || locked || submitLock.current) return;
    submitLock.current = true;
    setConfirm(false);
    setNotice("");
    setBlockedSubmit(false);
    setPhase("SUBMITTING");
    q.event("SUBMIT_CLICK", currentRef.current);
    try {
      await q.submit();
      if (queue.current === q) navigate(receipt, { replace: true });
    } catch (err) {
      if (queue.current !== q) return;
      // A lost response can hide a successful submission.
      try {
        const data = await api<Attempt>(base, { signal: AbortSignal.timeout(5000) });
        if (queue.current !== q) return;
        if (data.status !== "IN_PROGRESS") {
          q.close(true);
          navigate(receipt, { replace: true });
          return;
        }
        syncClock(data);
      } catch { /* Keep the pending choices and offer a retry. */ }
      if (queue.current !== q) return;
      if (q.hasPendingAnswers()) setBlockedSubmit(true);
      else setNotice(err instanceof Error ? err.message : "Submission unconfirmed. Reconnect and retry.");
      submitLock.current = false;
      setPhase("IN_PROGRESS");
    }
  }

  async function toggleFlag() {
    if (locked || !question) return;
    const marked = !question.marked_for_review;
    try {
      await api(base + "/questions/" + question.attempt_question_ref + "/flag?marked=" + marked, {
        method: "PUT", signal: AbortSignal.timeout(8000),
      });
      setNotice("");
      setAttempt(data => data && ({
        ...data,
        questions: data.questions.map(q =>
          q.attempt_question_ref === question.attempt_question_ref ? { ...q, marked_for_review: marked } : q),
      }));
    } catch {
      setNotice("Could not change the review flag. Reconnect and try again.");
    }
  }

  const unanswered = attempt?.questions.filter((q) => !q.selected_attempt_option_ref).length ?? 0;
  const clock = formatClock(remaining);
  const answered = attempt?.questions.filter((q) => q.selected_attempt_option_ref).length ?? 0;

  if (error || phase === "ERROR") return <p className="p-6 text-red-600">{error || "Could not load the exam."}</p>;
  if (phase === "LOADING" || !attempt || !question) return <p className="p-6">Loading exam…</p>;

  return (
    <div className="min-h-screen">
      {awayNotice && (
        <div className="bg-amber-50 text-amber-950 text-sm px-4 py-2 flex justify-between gap-3">
          <span>You left the examination page. This activity may be recorded for review. It is not an accusation of cheating.</span>
          <button type="button" className="btn-ghost" onClick={() => setAwayNotice(false)}>
            Dismiss
          </button>
        </div>
      )}
      <header className="bg-white/90 backdrop-blur border-b px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs text-slate-500">
            {attempt.course_code ? `${attempt.course_code} · ` : ""}Attempt {attempt.attempt_ref.slice(0, 8)}
          </p>
          <h1 className="font-semibold">{attempt.exam_title}</h1>
        </div>
        <div className="flex items-center gap-4">
          <span className={clsx("font-mono text-lg", remaining != null && remaining < 60000 && "text-red-600")}>{clock}</span>
          <span role="status" className="text-xs text-slate-600">
            {phase === "SUBMITTING" ? "Submitting…" : progress.pending > 0 ? (
              progress.retry
                ? <button disabled={locked} className="text-amber-800 underline" onClick={() => void queue.current?.flushAnswers()}>
                    Retry save ({progress.pending} pending)
                  </button>
                : "Saving…"
            ) : progress.saved ? "Saved" : ""}
          </span>
          <button disabled={locked} className="btn-ghost text-sm" onClick={() => void toggleFlag()}>
            {question.marked_for_review ? "Unmark review" : "Mark for review"}
          </button>
          <button className="rounded-xl bg-slate-900 text-white px-3 py-1.5 text-sm" disabled={locked} onClick={() => setConfirm(true)}>
            Submit
          </button>
        </div>
      </header>
      {notice && <p role="alert" className="bg-amber-50 text-amber-950 p-3">{notice}</p>}
      {blockedSubmit && !locked && !notice && (
        <p role="alert" className="bg-amber-50 text-amber-950 p-3">
          {progress.pending ? "Some answers are still waiting to save. Reconnect and retry before submitting."
            : "Your answers have synced. Choose Submit again to finish."}
        </p>
      )}
      {progress.volatile && (
        <p role="alert" className="bg-amber-50 p-3">Browser storage is unavailable. Stay on this page until your answers are saved.</p>
      )}
      <div className="max-w-6xl mx-auto p-4 grid lg:grid-cols-[1fr_240px] gap-4">
        <section className="card p-6">
          <p className="text-sm text-slate-500">
            Question {question.display_number} of {attempt.questions.length} · {question.marks} mark(s)
          </p>
          <h2 className="text-xl font-medium mt-2 whitespace-pre-wrap">{question.text}</h2>
          <div className="mt-6 space-y-3">
            {question.options.map((opt) => (
              <button
                key={opt.attempt_option_ref}
                disabled={locked}
                aria-pressed={question.selected_attempt_option_ref === opt.attempt_option_ref}
                onClick={() => choose(opt.attempt_option_ref)}
                className={clsx(
                  "w-full text-left rounded-2xl border px-4 py-3",
                  question.selected_attempt_option_ref === opt.attempt_option_ref
                    ? "border-indigo-600 bg-indigo-50"
                    : "border-slate-200 hover:border-indigo-300",
                )}
              >
                <span className="font-semibold mr-2">{opt.label}.</span>
                {opt.text}
              </button>
            ))}
          </div>
          <div className="flex justify-between mt-6">
            <button
              className="rounded-xl border px-4 py-2 disabled:opacity-40"
              disabled={index === 0}
              onClick={() => setIndex((i) => i - 1)}
            >
              Previous
            </button>
            <button
              className="rounded-xl border px-4 py-2 disabled:opacity-40"
              disabled={index === attempt.questions.length - 1}
              onClick={() => setIndex((i) => i + 1)}
            >
              Next
            </button>
          </div>
        </section>
        <aside className="card p-4">
          <p className="text-sm font-medium mb-1">Questions</p>
          <p className="text-xs text-slate-500 mb-3">
            Answered {answered} · Unanswered {unanswered} · Review {attempt.questions.filter((q) => q.marked_for_review).length}
          </p>
          <div className="grid grid-cols-5 gap-2">
            {attempt.questions.map((q, i) => (
              <button
                key={q.attempt_question_ref}
                onClick={() => setIndex(i)}
                className={clsx(
                  "h-9 rounded-lg text-sm border",
                  i === index && "ring-2 ring-indigo-600",
                  q.marked_for_review ? "bg-amber-50 border-amber-300" : q.selected_attempt_option_ref ? "bg-emerald-50 border-emerald-300" : "bg-white",
                )}
              >
                {q.display_number}
              </button>
            ))}
          </div>
        </aside>
      </div>
      {confirm && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4">
          <div className="card p-6 max-w-md space-y-3">
            <h3 className="font-semibold">Submit exam?</h3>
            <p className="text-sm text-slate-600">{unanswered} question(s) unanswered. You cannot change answers after submit.</p>
            <div className="flex gap-2 justify-end">
              <button className="px-3 py-2" onClick={() => setConfirm(false)}>
                Cancel
              </button>
              <button className="rounded-xl bg-indigo-600 text-white px-4 py-2" disabled={locked} onClick={() => void submit()}>
                Submit now
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
