import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../../lib/api";
import { formatWhen } from "../../lib/utils";
import { Breadcrumbs, ErrorBanner, Metric, PageHeader, Section, Skeleton, StatusPill } from "../../components/ui";
import { alertTone } from "../../lib/reviewAlert";

const REVIEW_LABELS: Record<string, string> = {
  PENDING: "Not Reviewed",
  REVIEWED_NO_ISSUE: "Reviewed — No Evidence of Malpractice",
  REVIEWED_NEEDS_FOLLOW_UP: "Further Investigation Required",
  CONFIRMED_VIOLATION: "Confirmed Institutional Violation",
};

function fmtSec(value?: number | null) {
  if (value == null) return "—";
  if (value < 60) return `${value.toFixed(1)} s`;
  const m = Math.floor(value / 60);
  const s = Math.round(value % 60);
  return `${m}m ${s}s`;
}

function qualityTone(q?: string): "green" | "amber" | "red" | "slate" {
  if (q === "SUFFICIENT") return "green";
  if (q === "INSUFFICIENT") return "amber";
  if (q === "INCOMPLETE") return "red";
  return "slate";
}

export default function AttemptDetailPage() {
  const { attemptId } = useParams();
  const qc = useQueryClient();
  const [notes, setNotes] = useState("");
  const [status, setStatus] = useState("PENDING");
  const [qFilter, setQFilter] = useState<"all" | "unanswered" | "rapid" | "revisited" | "changed">("all");
  const [advanced, setAdvanced] = useState(false);
  const [tab, setTab] = useState("overview");
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["attempt", attemptId],
    queryFn: () => api<any>(`/api/teacher/attempts/${attemptId}`),
  });
  useEffect(() => {
    if (data?.review?.status) setStatus(data.review.status);
    if (data?.review?.notes) setNotes(data.review.notes);
  }, [data?.review?.status, data?.review?.notes]);
  const review = useMutation({
    mutationFn: () =>
      api(`/api/teacher/attempts/${attemptId}/review`, {
        method: "POST",
        body: JSON.stringify({ review_status: status, teacher_notes: notes }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["attempt", attemptId] }),
  });

  const questions = useMemo(() => {
    const rows = data?.question_activity || [];
    if (qFilter === "unanswered") return rows.filter((r: any) => !r.answered);
    if (qFilter === "rapid") return rows.filter((r: any) => r.rapidly_answered);
    if (qFilter === "revisited") return rows.filter((r: any) => r.revisit_count > 0);
    if (qFilter === "changed") return rows.filter((r: any) => r.answer_revision_count > 0);
    return rows;
  }, [data?.question_activity, qFilter]);

  if (isLoading) return <Skeleton className="h-64" />;
  if (isError) return <ErrorBanner title="Could not load this attempt" body={(error as Error).message} onRetry={() => void refetch()} />;

  const raw = data.features?.raw || {};
  const counts = Object.entries(data.event_counts || {}).map(([name, value]) => ({ name, value: Number(value) }));
  const totalEvents = counts.reduce((n, row) => n + row.value, 0);
  const quality = data.ml?.evidence_quality;
  const insufficient = quality && quality !== "SUFFICIENT";
  const labels: Record<string, string> = data.feature_labels || {};
  const away = data.tab_away || {};
  const score = data.ml?.score;
  const thresholdDisplay = data.ml?.threshold_display;

  return (
    <div className="space-y-5">
      <Breadcrumbs
        items={[
          { href: "/teacher/integrity", label: "Integrity review" },
          { href: data.exam?.id ? `/teacher/exams/${data.exam.id}/results` : undefined, label: data.exam?.title || "Exam" },
          { label: data.student.full_name },
        ]}
      />
      <PageHeader
        kicker="Integrity analysis"
        title={`${data.student.full_name} — ${data.exam.title}`}
        subtitle="Academic marks, behavioral rules, and experimental ML are independent. None of them is a cheating verdict."
      />
      {data.review_alert && (
        <div className="card p-4 space-y-2">
          <StatusPill tone={alertTone(data.review_alert.display_code)}>{data.review_alert.label}</StatusPill>
          <p className="text-sm text-slate-600">{data.review_alert.disclaimer}</p>
          {(data.behavioral?.reasons || []).map((reason: string) => (
            <p key={reason} className="text-sm">
              {reason}
            </p>
          ))}
          <p className="text-sm">
            Experimental ML: {data.ml?.review_flag == null ? "not applied" : data.ml.review_flag ? "meets review threshold" : "below threshold"}
            {data.ml?.score != null ? ` (${data.ml.score} / threshold ${data.ml.threshold_display})` : ""}
          </p>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        {[
          ["overview", "Overview"],
          ["behavior", "Behavioral activity"],
          ["tabaway", "Tab-away analysis"],
          ["questions", "Questions and answers"],
          ["timeline", "Event timeline"],
          ["ml", "ML assessment"],
          ["review", "Teacher review"],
        ].map(([id, label]) => (
          <button key={id} type="button" className={tab === id ? "btn-primary" : "btn-ghost"} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>
      <div className="rounded-2xl bg-slate-900 text-slate-100 p-4 text-sm">{data.disclaimer}</div>
      {data.telemetry_origin === "demo_synthetic" && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
          These monitoring events were generated as demonstration telemetry. They are not a recording of a live student browser session, and they are not a finding of misconduct.
        </p>
      )}

      {(tab === "overview") && <Section kicker="A" title="Student and exam overview">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Metric label="Student" value={data.student.full_name} hint={data.student.email} />
          <Metric label="Enrollment number" value={data.student.enrollment_number || "Unavailable"} hint="Shown only when the student profile stores one. It is not generated here." />
          <Metric label="Course" value={data.exam.course_code || "—"} hint={data.exam.course_title} />
          <Metric label="Teacher" value={data.exam.teacher_name || "—"} />
          <Metric label="Exam" value={data.exam.title} />
          <Metric label="Started" value={formatWhen(data.started_at)} />
          <Metric label="Submitted" value={formatWhen(data.submitted_at)} />
          <Metric label="Duration" value={fmtSec(data.duration_seconds)} />
          <Metric label="Academic marks" value={`${data.obtained_marks ?? "—"} / ${data.total_marks ?? "—"}`} hint="Independent of the behavioral model" />
          <Metric label="Submission status" value={data.status} />
          <Metric label="Review status" value={REVIEW_LABELS[data.review?.status] || data.review?.status} />
        </div>
      </Section>}

      {(tab === "overview" || tab === "ml") && <Section kicker="B" title="Assessment reliability">
        <div className="flex flex-wrap items-center gap-3">
          <StatusPill tone={qualityTone(quality)}>{quality || "Not assessed"}</StatusPill>
          <span className="text-sm text-slate-500">{data.ml?.scoring_status}</span>
        </div>
        {insufficient && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950">
            <p className="font-semibold">Insufficient Behavioral Data — Reliable Integrity Assessment Unavailable.</p>
            <ul className="mt-2 list-disc pl-5 text-sm">
              {(data.ml.evidence?.reasons || []).map((r: string) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        )}
        {!quality && <p className="text-sm text-slate-500">No evidence-quality assessment is stored for this attempt.</p>}
        {quality === "SUFFICIENT" && <p className="text-sm text-slate-600">{data.ml.evidence?.message}</p>}
      </Section>}

      {tab === "behavior" && <Section kicker="C" title="Behavioral activity overview">
        <p className="text-xs text-slate-500">Zeros mean no matching events were stored. That is not the same as proof of honesty, and it is not the same as missing telemetry (see reliability above).</p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Metric label="Tab-away / hidden events" value={away.tab_away_events ?? raw.tab_switch_count ?? 0} hint="DOCUMENT_HIDDEN→VISIBLE intervals only" />
          <Metric label="Focus-loss events" value={raw.focus_loss_count ?? 0} hint="Window blur; not counted as a tab switch" />
          <Metric label="Time away from exam tab" value={fmtSec(away.total_away_seconds ?? raw.tab_away_seconds)} />
          <Metric label="Idle time" value={fmtSec(raw.idle_seconds)} />
          <Metric label="Active time" value={fmtSec(raw.active_seconds)} />
          <Metric label="Answer changes" value={raw.answer_change_count ?? 0} />
          <Metric label="Navigation backtracks" value={raw.navigation_backtracks ?? 0} />
          <Metric label="Copy-event count" value={raw.copy_event_count ?? 0} hint="Occurrence only; clipboard text is never stored" />
          <Metric label="Paste-event count" value={raw.paste_event_count ?? 0} />
          <Metric label="Rapid-answer count" value={questions.filter((r: any) => r.rapidly_answered).length} />
          <Metric label="Questions viewed (sequence)" value={raw.question_visit_count ?? 0} />
          <Metric label="Questions answered" value={`${raw.answered_questions ?? "—"} / ${raw.n_questions ?? "—"}`} />
          <Metric label="Exam duration" value={fmtSec(data.duration_seconds)} hint="Same submitted-minus-started value as the overview. Model features no longer replace sub-second attempts with 1.0s." />
        </div>
      </Section>}

      {tab === "tabaway" && <Section kicker="D" title="Tab-away analysis">
        <p className="text-sm text-slate-600">{away.policy}</p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Metric label="Tab-away events" value={away.tab_away_events ?? 0} />
          <Metric label="Returns" value={away.returns ?? 0} />
          <Metric label="Incomplete intervals" value={away.incomplete_intervals ?? 0} />
          <Metric label="Average away duration" value={fmtSec(away.average_away_seconds)} />
          <Metric label="Longest away interval" value={fmtSec(away.longest_away_seconds)} />
          <Metric label="First tab-away" value={formatWhen(away.first_left_at)} />
          <Metric label="Last tab-away" value={formatWhen(away.last_left_at)} />
        </div>
        {!away.intervals?.length ? (
          <p className="text-sm text-slate-500">No tab-away intervals were derived. This is zero recorded visibility-hidden cycles, not a verdict.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500">
                <tr>
                  <th className="py-2">#</th>
                  <th>Left exam at</th>
                  <th>Returned at</th>
                  <th>Away duration</th>
                  <th>Data quality</th>
                </tr>
              </thead>
              <tbody>
                {away.intervals.map((row: any) => (
                  <tr key={row.event_number} className="border-t">
                    <td className="py-2">{row.event_number}</td>
                    <td>{formatWhen(row.left_at)}</td>
                    <td>{row.returned_at ? formatWhen(row.returned_at) : "—"}</td>
                    <td>{row.duration_seconds == null ? "—" : fmtSec(row.duration_seconds)}</td>
                    <td>
                      <StatusPill tone={row.quality === "COMPLETE" ? "green" : "amber"}>{row.quality}</StatusPill>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>}

      {tab === "questions" && <Section kicker="E" title="Question-level activity">
        <div className="flex flex-wrap gap-2">
          {(
            [
              ["all", "All"],
              ["unanswered", "Unanswered"],
              ["rapid", "Rapidly answered"],
              ["revisited", "Frequently revisited"],
              ["changed", "Answer changes"],
            ] as const
          ).map(([id, label]) => (
            <button key={id} className={qFilter === id ? "btn-primary" : "btn-ghost"} type="button" onClick={() => setQFilter(id)}>
              {label}
            </button>
          ))}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500">
              <tr>
                <th className="py-2">#</th>
                <th>Question</th>
                <th>Selected / correct</th>
                <th>Marks</th>
                <th>Views</th>
                <th>Revisits</th>
                <th>Answered</th>
                <th>Revisions</th>
                <th>Time viewed</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              {questions.map((q: any) => (
                <tr key={q.attempt_question_id} className="border-t">
                  <td className="py-2">{q.display_number}</td>
                  <td className="max-w-xs">{q.question_text || q.exam_question_id.slice(0, 8)}</td>
                  <td>
                    {q.selected_answer || "—"}
                    {q.correct_answer ? ` / ${q.correct_answer}` : ""}
                  </td>
                  <td>
                    {q.awarded_marks ?? "—"}/{q.marks ?? "—"}
                  </td>
                  <td>{q.view_count}</td>
                  <td>{q.revisit_count}</td>
                  <td>{q.answered ? "Yes" : "No"}</td>
                  <td>{q.answer_revision_count}</td>
                  <td>{fmtSec(q.time_viewed_seconds)}</td>
                  <td>{q.marked_for_review ? "Marked" : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-slate-500">Rapid answering uses the configured dwell threshold (default under a few seconds of visible time). It is not proof of misconduct.</p>
      </Section>}

      {tab === "timeline" && <Section kicker="F" title="Event timeline">
        {totalEvents === 0 && <p className="text-sm text-slate-500">No behavioral events were stored. Empty telemetry is not proof of honesty.</p>}
        {totalEvents > 0 && totalEvents <= 2 && (
          <ol className="text-sm space-y-2">
            {data.timeline.map((ev: any, i: number) => (
              <li key={`${ev.client_seq}-${i}`} className="rounded-xl border border-slate-200 p-3">
                <span className="font-medium">{ev.event_type.replaceAll("_", " ")}</span>
                <span className="text-slate-500 ml-2">{formatWhen(ev.client_timestamp)}</span>
              </li>
            ))}
          </ol>
        )}
        {totalEvents > 2 && totalEvents < 12 && (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={counts}>
                <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} angle={-20} textAnchor="end" height={70} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" fill="#4f46e5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        {totalEvents > 2 && (
          <ol className="text-sm space-y-1 max-h-80 overflow-auto">
            {data.timeline.map((ev: any, i: number) => (
              <li key={`${ev.client_seq}-${i}`} className="flex gap-3 border-b border-slate-100 py-1">
                <span className="font-mono text-xs text-slate-400 w-8">{ev.client_seq}</span>
                <span className="font-medium">{ev.event_type.replaceAll("_", " ")}</span>
                <span className="text-slate-500 ml-auto">{formatWhen(ev.client_timestamp)}</span>
              </li>
            ))}
          </ol>
        )}
      </Section>}

      {tab === "ml" && <Section kicker="G" title="Machine learning interpretation">
        <p className="text-sm text-slate-600">{data.ml.label_meaning}</p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Metric label="Selected classifier" value={data.ml.classifier_name || "—"} />
          <Metric label="Model version" value={data.ml.model_version_label || (data.ml.model_version_id ? String(data.ml.model_version_id).slice(0, 8) : "Legacy model — version unavailable")} />
          <Metric label="Predicted at" value={formatWhen(data.ml.scored_at)} />
          <Metric
            label="Experimental score / 100"
            value={score == null ? "Not produced" : `${score}`}
            hint="Not P(cheated). Secondary when evidence is insufficient."
          />
          <Metric label="Decision threshold / 100" value={thresholdDisplay ?? "—"} hint="Backend threshold is a probability in 0–1; displayed on the same 0–100 scale as the score." />
          <Metric label="Flagging status" value={data.ml.review_flag == null ? "Not applied" : data.ml.review_flag ? "Needs review" : "Below threshold"} />
        </div>
        {insufficient && score != null && (
          <p className="text-sm text-amber-800">The experimental score is shown only as a diagnostic of the feature vector. It is not a reliable integrity finding.</p>
        )}
        <div>
          <h4 className="font-medium text-sm mb-2">Readable feature summary</h4>
          <ul className="text-sm space-y-1">
            {data.ml.explanation?.top_features?.map((row: any) => (
              <li key={row.feature}>
                <span className="font-medium">{labels[row.feature] || row.feature}</span>
                <span className="text-slate-500"> · raw {Number(row.raw_value).toFixed(3)} · z {row.standardized_value}</span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-500 mt-2">
            A z-score is how many training-set standard deviations this attempt is from the training mean after impute and scale. It is not a causal explanation of the prediction.
          </p>
        </div>
        <button type="button" className="btn-ghost text-sm" onClick={() => setAdvanced((v) => !v)}>
          {advanced ? "Hide" : "Show"} advanced ML details
        </button>
        {advanced && (
          <pre className="text-xs bg-slate-50 rounded-xl p-3 overflow-auto max-h-80">
            {JSON.stringify(
              {
                model_version_id: data.ml.model_version_id,
                classifier: data.ml.classifier_name,
                scoring_status: data.ml.scoring_status,
                inference_proba: data.ml.inference_proba,
                threshold: data.ml.threshold,
                feature_vector: data.features?.ml,
                standardized: data.ml.explanation?.all_features || data.ml.explanation?.top_features,
                evidence: data.ml.evidence,
              },
              null,
              2,
            )}
          </pre>
        )}
      </Section>}

      {tab === "review" && <Section kicker="H" title="Teacher manual review">
        <p className="text-sm text-slate-600">
          Human review is independent of the model. Saving is required. Opening this page does not record a decision. A confirmed institutional
          violation must rest on authorized evidence and procedure, not an experimental score.
        </p>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            review.mutate();
          }}
        >
          <select className="field" value={status} onChange={(e) => setStatus(e.target.value)}>
            {Object.entries(REVIEW_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <textarea className="field min-h-24" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Reviewer notes (not shown to students or in academic PDFs)" />
          <button className="btn-primary" disabled={review.isPending}>
            {review.isPending ? "Saving…" : "Save review"}
          </button>
          {review.isSuccess && <p className="text-sm text-emerald-700">Review saved.</p>}
          {review.isError && <p className="text-sm text-red-600">{(review.error as Error).message}</p>}
        </form>
        <StatusPill>{REVIEW_LABELS[data.review?.status] || data.review?.status}</StatusPill>
        {data.review?.history?.length > 0 && (
          <div className="text-xs text-slate-500 space-y-1">
            {data.review.history.map((h: any, i: number) => (
              <p key={i}>
                {formatWhen(h.changed_at)} · {h.teacher_name} · {REVIEW_LABELS[h.previous_status] || h.previous_status || "none"} → {REVIEW_LABELS[h.new_status] || h.new_status}
              </p>
            ))}
          </div>
        )}
      </Section>}
      <Link className="text-sm text-indigo-600" to="/teacher/integrity">
        Back to integrity queue
      </Link>
    </div>
  );
}
