import { describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../lib/api";

describe("api error parsing", () => {
  it("reads FastAPI object details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        status: 400,
        ok: false,
        text: async () =>
          JSON.stringify({
            detail: {
              code: "QUESTION_NOT_ELIGIBLE",
              message: "One of your selected questions is no longer available for this exam. Review your question selection before continuing.",
              reason: "not_shared",
              question_id: "abc",
              question_title: null,
            },
          }),
      }),
    );
    await expect(api("/api/teacher/exams")).rejects.toMatchObject({
      message: "One of your selected questions is no longer available for this exam. Review your question selection before continuing.",
      reason: "not_shared",
    } satisfies Partial<ApiError>);
    vi.unstubAllGlobals();
  });
});
