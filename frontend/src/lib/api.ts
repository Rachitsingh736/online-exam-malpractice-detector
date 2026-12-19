export type User = {
  id: string;
  full_name: string;
  email: string;
  role: "TEACHER" | "STUDENT" | "ADMIN";
  must_change_password?: boolean;
};

function getCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((row) => row.startsWith(name + "="));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

export class ApiError extends Error {
  status: number;
  code?: string;
  reason?: string;
  questionId?: string;
  questionTitle?: string | null;
  constructor(status: number, message: string, extra?: { code?: string; reason?: string; questionId?: string; questionTitle?: string | null }) {
    super(message);
    this.status = status;
    this.code = extra?.code;
    this.reason = extra?.reason;
    this.questionId = extra?.questionId;
    this.questionTitle = extra?.questionTitle;
  }
}

export async function ensureCsrf(): Promise<string> {
  const res = await fetch("/api/auth/csrf", { credentials: "include" });
  const data = await res.json();
  return data.csrf_token as string;
}

export function homePath(user: User) {
  if (user.role === "STUDENT") return "/student/dashboard";
  if (user.role === "ADMIN") return "/teacher/admin";
  return "/teacher/dashboard";
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const csrf = getCookie("csrf_token");
  if (csrf) headers.set("X-CSRF-Token", csrf);
  const res = await fetch(path.startsWith("/api") ? path : `/api${path}`, {
    ...options,
    credentials: "include",
    headers,
  });
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const detail = data?.detail;
    if (typeof detail === "string") {
      throw new ApiError(res.status, detail);
    }
    if (Array.isArray(detail)) {
      throw new ApiError(res.status, detail[0]?.msg || "Request failed");
    }
    if (detail && typeof detail === "object") {
      throw new ApiError(res.status, detail.message || detail.detail || "Request failed", {
        code: detail.code,
        reason: detail.reason,
        questionId: detail.question_id,
        questionTitle: detail.question_title,
      });
    }
    throw new ApiError(res.status, "Request failed");
  }
  return data as T;
}

export async function downloadPdf(path: string) {
  const csrf = getCookie("csrf_token");
  const res = await fetch(path, {
    credentials: "include",
    headers: csrf ? { "X-CSRF-Token": csrf } : undefined,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new ApiError(res.status, text || "Download failed");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  const match = res.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/);
  a.download = match?.[1] || "result.pdf";
  a.click();
  URL.revokeObjectURL(url);
}
