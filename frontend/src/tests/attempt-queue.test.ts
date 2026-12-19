import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { AttemptQueue, clearExamStorage } from "../lib/attemptQueue";

vi.mock("../lib/api", () => ({ api: vi.fn() }));
const send = vi.mocked(api);
const questions = [{
  attempt_question_ref: "q1", selected_attempt_option_ref: null,
  options: ["a", "b", "c"].map(attempt_option_ref => ({ attempt_option_ref })),
}];
const start = (user = "user", ref = "attempt") => {
  const changed = vi.fn();
  const queue = new AttemptQueue(user, ref, changed);
  const [current] = queue.restore(questions);
  return { queue, changed, current };
};
const sent = () => send.mock.calls.map(([url, init]) => ({ url, ...JSON.parse(String(init?.body)) }));
beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  send.mockReset().mockResolvedValue({});
});
afterEach(() => vi.restoreAllMocks());

it("keeps the last unsent choice across reloads and refuses premature submission", async () => {
  send.mockRejectedValue(new Error("offline"));
  const { queue, changed } = start();
  queue.choose("q1", "a");
  await queue.flushAnswers();
  queue.choose("q1", "b");
  await expect(queue.submit()).rejects.toThrow("waiting to save");
  expect(sent().some(item => item.url.endsWith("/submit"))).toBe(false);
  expect(changed).toHaveBeenLastCalledWith(expect.objectContaining({ pending: 1, retry: true }));
  queue.close();
  expect(start("other").current.selected_attempt_option_ref).toBeNull();
  expect(start("user", "other").current.selected_attempt_option_ref).toBeNull();
  const restored = start();
  expect(restored.current.selected_attempt_option_ref).toBe("b");
  send.mockResolvedValue({});
  await restored.queue.submit();
  expect(sent().filter(item => item.url.includes("/answers/")).at(-1).attempt_option_ref).toBe("b");
  expect(sessionStorage.getItem("exam-pending-v1:user:attempt")).toBeNull();
});

it("serializes saves and coalesces intermediate clicks without dropping the latest value", async () => {
  let release!: () => void;
  send.mockImplementationOnce(() => new Promise(resolve => { release = () => resolve({}); }));
  const { queue } = start();
  queue.choose("q1", "a");
  queue.choose("q1", "b");
  queue.choose("q1", "c");
  const submitting = queue.submit();
  expect(send).toHaveBeenCalledTimes(1);
  release();
  await submitting;
  expect(sent().map(item => item.attempt_option_ref)).toEqual(["a", "c", undefined]);
  expect(sent().at(-1).url).toMatch(/\/submit$/);
});

it("retries stable event IDs and drains a long backlog in batches of at most 20", async () => {
  const { queue } = start();
  for (let i = 0; i < 51; i++) queue.event("HEARTBEAT");
  send.mockRejectedValueOnce(new Error("offline"));
  expect(await queue.flushEvents()).toBe(false);
  await queue.submit();
  const batches = sent().map(item => item.events);
  expect(batches.map(batch => batch.length)).toEqual([20, 20, 20, 11, 0]);
  expect(batches[0]).toEqual(batches[1]);
  expect(new Set(batches.slice(1).flat().map(e => e.client_event_id)).size).toBe(51);
});

it("keeps attempt state when a submit reply is lost and clears it on confirmation", async () => {
  const { queue } = start();
  queue.choose("q1", "a");
  await queue.flushAnswers();
  send.mockRejectedValueOnce(new Error("lost reply"));
  await expect(queue.submit()).rejects.toThrow("lost reply");
  expect(sessionStorage.length).toBe(1);
  await queue.submit();
  expect(sessionStorage.length).toBe(0);
});

it("ignores corrupt or stale records and clears only exam storage on sign out", () => {
  const key = "exam-pending-v1:user:attempt";
  sessionStorage.setItem(key, "broken");
  expect(start().current.selected_attempt_option_ref).toBeNull();
  sessionStorage.setItem(key, JSON.stringify({ answers: [["q1", "unknown"], ["old", "b"]] }));
  expect(start().current.selected_attempt_option_ref).toBeNull();
  localStorage.setItem("exam-events:other", "{}");
  sessionStorage.setItem("theme", "light");
  clearExamStorage();
  expect(sessionStorage.length).toBe(1);
  expect(sessionStorage.getItem("theme")).toBe("light");
  expect(localStorage.length).toBe(0);
});

it("warns when browser storage is disabled but can still save online", async () => {
  const original = sessionStorage;
  Object.defineProperty(globalThis, "sessionStorage", {
    configurable: true,
    value: {
      get length() { return original.length; },
      clear: () => original.clear(),
      getItem: (key: string) => original.getItem(key),
      key: (index: number) => original.key(index),
      removeItem: (key: string) => original.removeItem(key),
      setItem: () => { throw new Error("blocked"); },
    },
  });
  try {
    const { queue, changed } = start();
    queue.choose("q1", "b");
    expect(await queue.flushAnswers()).toBe(true);
    expect(changed).toHaveBeenLastCalledWith(expect.objectContaining({ volatile: true, pending: 0, saved: true }));
  } finally {
    Object.defineProperty(globalThis, "sessionStorage", { configurable: true, value: original });
  }
});
