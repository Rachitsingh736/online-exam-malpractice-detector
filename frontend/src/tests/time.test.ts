import { formatClock, formatSchedule, localInputToIso, parseDateInput, parseUtcMillis } from "../lib/time";

test("unknown remaining time is not formatted as 00:00", () => {
  expect(formatClock(null)).toBe("--:--");
  expect(formatClock(0)).toBe("00:00");
  expect(formatClock(125000)).toBe("02:05");
});

test("schedules include a timezone label", () => {
  const text = formatSchedule("2026-11-14T08:11:00Z");
  expect(text).toMatch(/2026/);
  expect(text).toMatch(/GMT|UTC|IST|GMT\+|India|Pacific|EST|EDT|PST|PDT|CST|CDT|[A-Z]{2,5}/);
});

test("naive UTC timestamps are treated as UTC, not local", () => {
  const naive = "2026-10-31T19:28:05";
  const zoned = "2026-10-31T19:28:05Z";
  expect(parseUtcMillis(naive)).toBe(parseUtcMillis(zoned));
  expect(parseUtcMillis(naive)).toBe(Date.parse("2026-10-31T19:28:05.000Z"));
});

test("datetime-local values parse as local wall time and format without throwing", () => {
  const parsed = parseDateInput("2026-11-13T12:30");
  expect(parsed).not.toBeNull();
  expect(parsed?.getFullYear()).toBe(2026);
  expect(parsed?.getMonth()).toBe(10);
  expect(parsed?.getDate()).toBe(13);
  expect(parsed?.getHours()).toBe(12);
  expect(parsed?.getMinutes()).toBe(30);
  expect(localInputToIso("2026-11-13T12:30")).toMatch(/2026-11-13T/);
  expect(() => formatSchedule("2026-11-13T12:30")).not.toThrow();
  expect(formatSchedule("2026-11-13T12:30")).toMatch(/2026/);
});

test("invalid or empty schedules return fallbacks", () => {
  expect(formatSchedule("", "Available when published")).toBe("Available when published");
  expect(formatSchedule("not-a-date", "Invalid opening time")).toBe("Invalid opening time");
  expect(formatSchedule("2026-13-40T99:99", "Invalid closing time")).toBe("Invalid closing time");
});
