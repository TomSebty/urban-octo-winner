"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowRight, CalendarClock, Send } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiFetch } from "@/lib/api";
import { formatDateTime, toLocalInputValue } from "@/lib/dates";
import { STATUS_LABELS, type PostStatus } from "@/lib/post-status";
import type { Role } from "@/lib/roles";

type PostDetail = {
  id: number;
  title: string;
  status: PostStatus;
  body_json: { hook?: string; body?: string; cta?: string };
  author_email: string | null;
  last_review_comment: string | null;
  scheduled_for: string | null;
  updated_at: string;
};

// The author may send the post for approval from these statuses (same rule as the backend, #86).
const SUBMITTABLE: PostStatus[] = ["draft", "rejected"];

export default function PostPage() {
  const { id } = useParams<{ id: string }>();
  const [post, setPost] = useState<PostDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [me, setMe] = useState<{ email: string; role: Role } | null>(null);
  const myEmail = me?.email ?? null;
  const [submitting, setSubmitting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0); // bump it to load the post again

  // Who am I? The author may submit the post; the brand owner may schedule it.
  useEffect(() => {
    apiFetch<{ email: string; role: Role }>("/auth/me")
      .then(setMe)
      .catch(() => {});
  }, []);

  useEffect(() => {
    apiFetch<PostDetail>(`/posts/${id}`)
      .then(setPost)
      .catch((e) =>
        setError(e instanceof ApiError && e.status === 404 ? "הפוסט לא נמצא" : "לא הצלחנו לטעון את הפוסט"),
      );
  }, [id, reloadKey]);

  const canSubmit =
    post !== null && myEmail !== null && post.author_email === myEmail && SUBMITTABLE.includes(post.status);
  // Same rule as the backend (#185). An owner can only open their own brands' posts, so the role is enough.
  const canSchedule = post !== null && me?.role === "owner" && post.status === "approved";

  async function submitForApproval() {
    if (!window.confirm("לשלוח את הפוסט לאישור בעלת המותג?")) return;

    setSubmitting(true);
    try {
      const updated = await apiFetch<PostDetail>(`/posts/${id}/submit`, { method: "POST" });
      setPost(updated); // the badge becomes "pending" and the button goes away
      toast.success("הפוסט נשלח לאישור");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        toast.error("הפוסט כבר נשלח לאישור");
        setReloadKey((k) => k + 1); // show its real status
      } else {
        toast.error("לא הצלחנו לשלוח, נסו שוב");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link href="/library" className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowRight className="size-4" />
        חזרה לספריית התוכן
      </Link>

      {error && <p className="text-destructive">{error}</p>}
      {!error && !post && <p className="text-muted-foreground">טוען...</p>}

      {post && (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-3xl font-bold">{post.title}</h1>
            <span className="rounded-full bg-muted px-3 py-1 text-sm">{STATUS_LABELS[post.status]}</span>
          </div>
          <p className="text-sm text-muted-foreground">
            עודכן ב־{new Date(post.updated_at).toLocaleDateString("he-IL")}
            {post.author_email && (
              <>
                {" · "}
                <span dir="ltr">{post.author_email}</span>
              </>
            )}
          </p>

          {post.status === "rejected" && post.last_review_comment && (
            <div className="rounded-2xl border border-destructive/40 bg-destructive/5 p-4">
              <p className="text-sm font-semibold text-destructive">הערת בעלת המותג</p>
              <p className="whitespace-pre-line">{post.last_review_comment}</p>
            </div>
          )}

          <article className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
            <p className="text-lg font-bold">{post.body_json.hook}</p>
            <p className="whitespace-pre-line">{post.body_json.body}</p>
            <p className="font-semibold text-primary">{post.body_json.cta}</p>
          </article>

          {canSubmit && (
            <Button onClick={submitForApproval} disabled={submitting} className="self-start">
              <Send className="size-4" />
              {submitting ? "שולח..." : "שליחה לאישור"}
            </Button>
          )}

          {canSchedule ? (
            <SchedulePanel
              post={post}
              onSaved={setPost}
              onConflict={() => setReloadKey((k) => k + 1)}
            />
          ) : (
            post.scheduled_for && (
              <p className="flex items-center gap-2 text-sm">
                <CalendarClock className="size-4 text-primary" />
                מתוזמן לפרסום: {formatDateTime(post.scheduled_for)}
              </p>
            )
          )}
        </>
      )}
    </div>
  );
}

/** The brand owner's box on an approved post: pick a date and time, save it, or clear it (#111). */
function SchedulePanel({
  post,
  onSaved,
  onConflict,
}: {
  post: PostDetail;
  onSaved: (post: PostDetail) => void;
  onConflict: () => void;
}) {
  // The input's text, in local time. Starts from the saved date, if there is one.
  const [value, setValue] = useState(post.scheduled_for ? toLocalInputValue(new Date(post.scheduled_for)) : "");
  const [saving, setSaving] = useState(false);

  // scheduledFor: a UTC ISO time to set, or null to clear.
  async function save(scheduledFor: string | null) {
    setSaving(true);
    try {
      const updated = await apiFetch<PostDetail>(`/posts/${post.id}/schedule`, {
        method: "PUT",
        body: JSON.stringify({ scheduled_for: scheduledFor }),
      });
      onSaved(updated);
      if (updated.scheduled_for) {
        toast.success(`הפוסט תוזמן ל־${formatDateTime(updated.scheduled_for)}`);
      } else {
        setValue("");
        toast.success("התזמון בוטל");
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) {
        toast.error("אפשר לתזמן רק לזמן עתידי");
      } else if (err instanceof ApiError && err.status === 409) {
        toast.error("רק פוסט מאושר אפשר לתזמן");
        onConflict();
      } else {
        toast.error("לא הצלחנו לשמור את התזמון, נסו שוב");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-2xl border bg-card p-4">
      <p className="flex items-center gap-2 font-semibold">
        <CalendarClock className="size-4 text-primary" />
        {post.scheduled_for ? `מתוזמן לפרסום: ${formatDateTime(post.scheduled_for)}` : "תזמון פרסום"}
      </p>
      <div className="flex flex-wrap items-end gap-2">
        <div className="flex flex-col gap-1">
          <Label htmlFor="scheduled-for">תאריך ושעה</Label>
          <Input
            id="scheduled-for"
            type="datetime-local"
            value={value}
            min={toLocalInputValue(new Date())}
            onChange={(e) => setValue(e.target.value)}
            className="w-auto"
          />
        </div>
        {/* new Date("2027-01-15T10:00") reads it as local time; toISOString() turns it into UTC for the API. */}
        <Button onClick={() => save(new Date(value).toISOString())} disabled={!value || saving}>
          {post.scheduled_for ? "עדכון" : "שמירה"}
        </Button>
        {post.scheduled_for && (
          <Button variant="outline" onClick={() => save(null)} disabled={saving}>
            ביטול תזמון
          </Button>
        )}
      </div>
    </div>
  );
}
