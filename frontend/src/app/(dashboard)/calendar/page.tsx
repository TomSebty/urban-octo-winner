"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import { addMonths, formatTime, isSameDay, startOfMonth } from "@/lib/dates";
import type { PostStatus } from "@/lib/post-status";
import type { Role } from "@/lib/roles";

type Post = { id: number; title: string; status: PostStatus; scheduled_for: string | null };

type MonthData = {
  brandId: number;
  scheduled: Post[]; // posts scheduled in the shown month
  unscheduled: Post[]; // approved posts with no date yet (owners only)
};

// Israel's week starts on Sunday, like Date.getDay(): 0 = Sunday ... 6 = Saturday.
const WEEKDAYS = ["א׳", "ב׳", "ג׳", "ד׳", "ה׳", "ו׳", "ש׳"];

export default function CalendarPage() {
  const [month, setMonth] = useState(() => startOfMonth(new Date())); // the 1st of the shown month
  const [isOwner, setIsOwner] = useState(false);
  // undefined while loading, null when the user has no brand yet.
  const [data, setData] = useState<MonthData | null | undefined>(undefined);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const [me, brands] = await Promise.all([
          apiFetch<{ role: Role }>("/auth/me"),
          apiFetch<{ id: number }[]>("/brands"),
        ]);
        if (brands.length === 0) {
          if (!ignore) setData(null);
          return;
        }
        const brandId = brands[0].id; // same brand as the content library
        const owner = me.role === "owner";

        // The month as exact times: from the 1st at 00:00 local, up to (not including) the next 1st.
        // toISOString() turns local midnight into UTC, so the server cuts the month in our timezone.
        const monthParams = new URLSearchParams({
          scheduled_after: month.toISOString(),
          scheduled_before: addMonths(month, 1).toISOString(),
          limit: "100",
        });
        const [scheduled, approved] = await Promise.all([
          apiFetch<Post[]>(`/brands/${brandId}/posts?${monthParams}`),
          owner ? apiFetch<Post[]>(`/brands/${brandId}/posts?status=approved&limit=100`) : Promise.resolve([]),
        ]);
        if (!ignore) {
          setIsOwner(owner);
          setData({ brandId, scheduled, unscheduled: approved.filter((p) => p.scheduled_for === null) });
          setFailed(false);
        }
      } catch {
        if (!ignore) setFailed(true);
      }
    }
    load();
    return () => {
      ignore = true; // clicking months fast: an older answer must not replace the newer month
    };
  }, [month]);

  // The grid: empty cells before the 1st (so it lands on its weekday), then one cell per day.
  const daysInMonth = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate(); // day 0 = last day of the month before
  const cells: (Date | null)[] = [
    ...Array.from({ length: month.getDay() }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => new Date(month.getFullYear(), month.getMonth(), i + 1)),
  ];
  while (cells.length % 7 !== 0) cells.push(null); // fill the last week

  // Posts of one day, earliest first.
  function postsOn(day: Date): Post[] {
    return (data?.scheduled ?? [])
      .filter((p) => p.scheduled_for && isSameDay(new Date(p.scheduled_for), day))
      .sort((a, b) => a.scheduled_for!.localeCompare(b.scheduled_for!));
  }

  const today = new Date();
  const monthTitle = month.toLocaleDateString("he-IL", { month: "long", year: "numeric" });

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <h1 className="text-3xl font-bold">לוח תוכן</h1>

      {failed && <p className="text-destructive">לא הצלחנו לטעון את הלוח, נסו לרענן את הדף.</p>}
      {data === null && (
        <p className="text-muted-foreground">
          עוד אין מותג.{" "}
          <Link href="/brand" className="font-semibold text-primary hover:underline">
            לפרופיל המותג
          </Link>
        </p>
      )}

      {data === undefined && !failed && <p className="text-muted-foreground">טוען...</p>}

      {/* Dates only after loading: the page's HTML is prepared ahead of time, possibly on another day,
          so showing "today" before the browser runs would not match (a hydration error). */}
      {data && (
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
          <section className="flex flex-1 flex-col gap-4">
            {/* In a right-to-left page "back" points right, so the previous month gets ChevronRight. */}
            <div className="flex items-center justify-between">
              <Button variant="outline" size="icon" onClick={() => setMonth(addMonths(month, -1))} aria-label="החודש הקודם">
                <ChevronRight className="size-4" />
              </Button>
              <div className="flex items-center gap-3">
                <h2 className="text-xl font-semibold">{monthTitle}</h2>
                <Button variant="ghost" size="sm" onClick={() => setMonth(startOfMonth(new Date()))}>
                  היום
                </Button>
              </div>
              <Button variant="outline" size="icon" onClick={() => setMonth(addMonths(month, 1))} aria-label="החודש הבא">
                <ChevronLeft className="size-4" />
              </Button>
            </div>

            <div className="grid grid-cols-7 overflow-hidden rounded-2xl border bg-card">
              {WEEKDAYS.map((name) => (
                <div key={name} className="border-b bg-muted p-2 text-center text-sm font-semibold">
                  {name}
                </div>
              ))}
              {cells.map((day, i) =>
                day === null ? (
                  <div key={`empty-${i}`} className="min-h-24 border-b border-s bg-muted/30" />
                ) : (
                  <div key={day.getDate()} className="flex min-h-24 flex-col gap-1 border-b border-s p-1.5">
                    <span
                      className={
                        isSameDay(day, today)
                          ? "flex size-6 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground"
                          : "text-xs text-muted-foreground"
                      }
                    >
                      {day.getDate()}
                    </span>
                    {postsOn(day).map((post) => (
                      <Link
                        key={post.id}
                        href={`/content/${post.id}`}
                        title={post.title}
                        className="flex flex-col rounded-md bg-primary/10 px-1.5 py-1 text-xs hover:bg-primary/20"
                      >
                        <span className="font-semibold">{formatTime(post.scheduled_for!)}</span>
                        {/* Narrow cells: up to two lines of the title, the full title shows on hover. */}
                        <span className="line-clamp-2 leading-snug">{post.title}</span>
                      </Link>
                    ))}
                  </div>
                ),
              )}
            </div>
          </section>

          {isOwner && (
            <aside className="flex flex-col gap-3 rounded-2xl border bg-card p-4 lg:w-72">
              <h2 className="font-semibold">מאושרים שעוד לא תוזמנו</h2>
              {data.unscheduled.length === 0 ? (
                <p className="text-sm text-muted-foreground">כל הפוסטים המאושרים כבר תוזמנו.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.unscheduled.map((post) => (
                    <li key={post.id}>
                      <Link
                        href={`/content/${post.id}`}
                        className="block truncate rounded-lg border p-2 text-sm hover:border-primary"
                      >
                        {post.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
              <p className="text-xs text-muted-foreground">לחצו על פוסט כדי לקבוע לו תאריך פרסום.</p>
            </aside>
          )}
        </div>
      )}
    </div>
  );
}
