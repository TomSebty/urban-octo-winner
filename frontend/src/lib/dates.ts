// Date helpers for scheduling (#111). The API sends and takes UTC ISO times ("...Z");
// everything the user sees or types is in the browser's own timezone.

/** "יום שישי, 15 בינואר 2027 בשעה 10:00" */
export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("he-IL", { dateStyle: "full", timeStyle: "short" });
}

/** "10:00" */
export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("he-IL", { hour: "2-digit", minute: "2-digit" });
}

/**
 * The value an <input type="datetime-local"> expects: "2027-01-15T10:00", in local time.
 * (toISOString() would give UTC, which shows the wrong hour in the input.)
 */
export function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

/** Midnight (local) on the 1st of the month that `date` is in. */
export function startOfMonth(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

/** The 1st of the month `count` months later (negative = earlier). JS rolls the year over by itself. */
export function addMonths(monthStart: Date, count: number): Date {
  return new Date(monthStart.getFullYear(), monthStart.getMonth() + count, 1);
}

export function isSameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}
