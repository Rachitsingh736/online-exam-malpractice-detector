export const REVIEW_ALERT_LABELS: Record<string, string> = {
  NOT_STARTED: "Not started",
  IN_PROGRESS: "In progress",
  ANALYSIS_PENDING: "Analysis pending",
  INSUFFICIENT_TELEMETRY: "Insufficient telemetry",
  NO_POLICY_ALERT: "No policy alert",
  BEHAVIORAL_REVIEW_REQUIRED: "Behavioral review required",
  ML_REVIEW_REQUIRED: "ML review required",
  MULTIPLE_REVIEW_SIGNALS: "Multiple review signals",
  REVIEW_COMPLETED: "Review completed",
  ANALYSIS_FAILED: "Analysis failed",
};

export function alertTone(code?: string): "slate" | "amber" | "indigo" | "green" {
  if (code === "BEHAVIORAL_REVIEW_REQUIRED" || code === "ML_REVIEW_REQUIRED" || code === "MULTIPLE_REVIEW_SIGNALS") return "amber";
  if (code === "INSUFFICIENT_TELEMETRY" || code === "ANALYSIS_PENDING" || code === "ANALYSIS_FAILED") return "indigo";
  if (code === "REVIEW_COMPLETED") return "green";
  return "slate";
}
