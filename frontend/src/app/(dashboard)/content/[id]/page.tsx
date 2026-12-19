"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowRight, Send } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ApiError, apiFetch } from "@/lib/api";
import { STATUS_LABELS, type PostStatus } from "@/lib/post-status";

type PostDetail = {
  id: number;
  title: string;
  status: PostStatus;
  body_json: { hook?: string; body?: string; cta?: string };
  author_email: string | null;
  last_review_comment: string | null;
  updated_at: string;
};

// The author may send the post for approval from these statuses (same rule as the backend, #86).
const SUBMITTABLE: PostStatus[] = ["draft", "rejected"];

export default function PostPage() {
  const { id } = useParams<{ id: string }>();
  const [post, setPost] = useState<PostDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [myEmail, setMyEmail] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0); // bump it to load the post again

  // Who am I? Used to show the submit button only to the post's author.
  useEffect(() => {
    apiFetch<{ email: string }>("/auth/me")
      .then((me) => setMyEmail(me.email))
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
        </>
      )}
    </div>
  );
}
