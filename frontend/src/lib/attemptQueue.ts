import { api } from "./api";

type Choice = { attempt_question_ref: string; options: { attempt_option_ref: string }[]; selected_attempt_option_ref: string | null };
type Meta = Record<string, string | number | boolean>;
type Activity = {
  client_event_id: string;
  event_type: string;
  attempt_question_ref?: string;
  client_seq: number;
  client_timestamp: string;
  metadata?: Meta;
};
export type SaveProgress = { pending: number; retry: boolean; saved: boolean; volatile: boolean };
const prefix = "exam-pending-v1:";
const batchSize = 20;

function storageKeys(store: Storage): string[] {
  const keys: string[] = [];
  for (let i = 0; i < store.length; i += 1) {
    const key = store.key(i);
    if (key) keys.push(key);
  }
  return keys;
}

export function clearExamStorage() {
  try {
    for (const key of storageKeys(sessionStorage)) if (key.startsWith(prefix)) sessionStorage.removeItem(key);
    for (const key of storageKeys(localStorage)) if (key.startsWith("exam-events:")) localStorage.removeItem(key);
  } catch { /* Storage may be disabled by the browser. */ }
}

// One queue per signed-in user, tab and server-issued attempt. Persist references only.
export class AttemptQueue {
  private key: string;
  private base: string;
  private answers = new Map<string, string>();
  private events: Activity[] = [];
  private seq = 0;
  private stopped = false;
  private ready = false;
  private saving?: Promise<boolean>;
  private sending?: Promise<boolean>;
  private retry = false;
  private saved = false;
  private volatile = false;

  constructor(user: string, private ref: string, private changed: (s: SaveProgress) => void) {
    this.key = prefix + user + ":" + ref;
    this.base = "/api/student/attempts/" + encodeURIComponent(ref);
  }

  restore<T extends Choice>(questions: T[]): T[] {
    this.ready = true;
    let stored: { answers?: [string, string][]; events?: Activity[]; seq?: number } = {};
    try {
      const raw = sessionStorage.getItem(this.key);
      stored = JSON.parse(raw || localStorage.getItem("exam-events:" + this.ref) || "{}") || {};
    } catch { /* Ignore corrupt data. The server copy remains authoritative. */ }
    const known = new Set(questions.map(q => q.attempt_question_ref));
    if (Array.isArray(stored.events)) {
      this.events = stored.events.filter(e => e && typeof e.client_event_id === "string" &&
        typeof e.event_type === "string" && Number.isSafeInteger(e.client_seq) &&
        Number.isFinite(Date.parse(e.client_timestamp)) && (!e.attempt_question_ref || known.has(e.attempt_question_ref)));
    }
    this.seq = this.events.reduce((n, e) => Math.max(n, e.client_seq), Number.isSafeInteger(stored.seq) ? stored.seq! : 0);
    if (Array.isArray(stored.answers)) {
      for (const pair of stored.answers) {
        if (!Array.isArray(pair)) continue;
        const [id, option] = pair;
        const q = questions.find(item => item.attempt_question_ref === id);
        if (q && q.selected_attempt_option_ref !== option && q.options.some(o => o.attempt_option_ref === option)) {
          this.answers.set(id, option);
        }
      }
    }
    this.persist();
    if (!this.volatile) {
      try { localStorage.removeItem("exam-events:" + this.ref); } catch { /* private browsing */ }
    }
    return questions.map(q => ({ ...q, selected_attempt_option_ref: this.answers.get(q.attempt_question_ref) ?? q.selected_attempt_option_ref }));
  }

  private persist() {
    if (this.stopped || !this.ready) return;
    try {
      sessionStorage.setItem(this.key, JSON.stringify({answers: [...this.answers], events: this.events, seq: this.seq}));
      this.volatile = false;
    } catch { this.volatile = true; }
    this.changed({pending: this.answers.size, retry: this.retry, saved: this.saved, volatile: this.volatile});
  }

  event(type: string, question?: string, metadata?: Meta) {
    if (!this.ready || this.stopped) return;
    this.events.push({
      client_event_id: crypto.randomUUID(), event_type: type, attempt_question_ref: question,
      client_seq: ++this.seq, client_timestamp: new Date().toISOString(), metadata,
    });
    this.persist();
  }

  choose(id: string, option: string) {
    if (this.stopped || !this.ready) return;
    this.answers.set(id, option);
    this.persist();
    void this.flushAnswers();
  }

  hasPendingAnswers() {
    return this.answers.size > 0;
  }

  flushAnswers(): Promise<boolean> {
    if (!this.saving && !this.answers.size) return Promise.resolve(!this.stopped);
    if (!this.saving) this.saving = this.sendAnswers().finally(() => { this.saving = undefined; });
    return this.saving;
  }

  private async sendAnswers() {
    while (!this.stopped && this.answers.size) {
      const [id, value] = this.answers.entries().next().value!;
      try {
        await api(this.base + "/answers/" + encodeURIComponent(id), {
          method: "PUT", body: JSON.stringify({attempt_option_ref: value}), signal: AbortSignal.timeout(10000),
        });
      } catch {
        if (!this.retry) this.event("AUTOSAVE_RETRY", id);
        this.retry = true;
        this.persist();
        return false;
      }
      if (this.stopped) return false;
      // Acknowledging an older click must never erase a newer pending choice.
      if (this.answers.get(id) === value) this.answers.delete(id);
      this.saved = true;
      this.retry = false;
      this.persist();
    }
    return !this.stopped;
  }

  flushEvents(): Promise<boolean> {
    if (!this.sending) this.sending = this.sendEvents().finally(() => { this.sending = undefined; });
    return this.sending;
  }

  private async sendEvents() {
    while (!this.stopped && this.events.length) {
      const batch = this.events.slice(0, batchSize);
      try {
        await api(this.base + "/events/batch", {
          method: "POST", body: JSON.stringify({events: batch}), signal: AbortSignal.timeout(6000),
        });
      } catch { return false; }
      this.events.splice(0, batch.length);
      this.persist();
    }
    return !this.stopped;
  }

  async submit() {
    if (!await this.flushAnswers() || this.answers.size || this.stopped) {
      throw new Error("Some answers are still waiting to save. Reconnect and retry before submitting.");
    }
    // Keep the final request small, including after a long disconnect.
    await this.flushEvents();
    if (this.stopped || this.answers.size) throw new Error("Save your latest changes before submitting.");
    const tail = this.events.slice(0, batchSize);
    await api(this.base + "/submit", {
      method: "POST", body: JSON.stringify({events: tail}), signal: AbortSignal.timeout(15000),
    });
    this.events.splice(0, tail.length);
    // If the event endpoint failed, use its post-submit grace period for a last attempt.
    if (this.events.length) await this.flushEvents();
    this.close(true);
  }

  close(finished = false) {
    this.stopped = true;
    if (finished) {
      try { sessionStorage.removeItem(this.key); localStorage.removeItem("exam-events:" + this.ref); } catch { /* private browsing */ }
      this.events = [];
      this.answers.clear();
    }
  }
}
