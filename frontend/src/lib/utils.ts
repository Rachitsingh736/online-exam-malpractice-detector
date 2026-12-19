export function formatWhen(value?: string | null) {
  if (!value) return "—";
  const hasZone = /(?:Z|[+-]\d{2}:\d{2})$/.test(value.trim());
  const iso = hasZone ? value.trim() : `${value.trim()}Z`;
  const dt = new Date(iso);
  return Number.isFinite(dt.getTime()) ? dt.toLocaleString() : "—";
}

export function clsx(...parts: Array<string | false | null | undefined>) {
  return parts.filter(Boolean).join(" ");
}
