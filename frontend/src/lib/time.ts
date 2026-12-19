/** Parse server timestamps that may be naive UTC or ISO with Z. */
export function parseUtcMillis(value?: string | null): number | null {
  if (!value) return null;
  const trimmed = value.trim();
  const hasZone = /(?:Z|[+-]\d{2}:\d{2})$/.test(trimmed);
  const iso = hasZone ? trimmed : `${trimmed.replace(" ", "T")}Z`;
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? ms : null;
}

/** datetime-local values are local wall time; server values are UTC. */
export function parseDateInput(value?: string | null): Date | null {
  if (!value?.trim()) return null;
  const trimmed = value.trim();
  const local = trimmed.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?$/);
  if (local) {
    const year = Number(local[1]);
    const month = Number(local[2]);
    const day = Number(local[3]);
    const hour = Number(local[4]);
    const minute = Number(local[5]);
    const second = Number(local[6] || 0);
    if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || minute > 59 || second > 59) return null;
    const date = new Date(year, month - 1, day, hour, minute, second);
    if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;
    return Number.isNaN(date.getTime()) ? null : date;
  }
  const ms = parseUtcMillis(trimmed);
  return ms == null ? null : new Date(ms);
}

export function localInputToIso(value?: string | null): string | null {
  const date = parseDateInput(value);
  return date ? date.toISOString() : null;
}

export function formatSchedule(value?: string | null, fallback = "Not scheduled"): string {
  if (!value?.trim()) return fallback;
  const trimmed = value.trim();
  const datetimeLocal = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(trimmed);
  const date = datetimeLocal ? parseDateInput(trimmed) : (() => {
    const ms = parseUtcMillis(trimmed);
    return ms == null ? parseDateInput(trimmed) : new Date(ms);
  })();
  if (!date) return fallback;
  try {
    // Safari throws RangeError if dateStyle/timeStyle are combined with timeZoneName.
    return new Intl.DateTimeFormat(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(date);
  } catch {
    try {
      return `${date.toLocaleString()} (${Intl.DateTimeFormat().resolvedOptions().timeZone || "local"})`;
    } catch {
      return Number.isNaN(date.getTime()) ? fallback : date.toISOString();
    }
  }
}

export function formatClock(ms: number | null): string {
  if (ms == null) return "--:--";
  const s = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}
