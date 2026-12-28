"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowRight, Send, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { PostPreview } from "@/components/post-preview";
import { Button } from "@/components/ui/button";
import { ApiError, apiFetch } from "@/lib/api";
import { FORMAT_LABELS, type PostBody, type PostFormat } from "@/lib/post-formats";
import { STATUS_LABELS, type PostStatus } from "@/lib/post-status";

type PostDetail = {
  id: number;
  brand_id: number;
  title: string;
  format: PostFormat;
  status: PostStatus;
  body_json: PostBody;
  author_email: string | null;
  last_review_comment: string | null;
  updated_at: string;
};

const SUBMITTABLE: PostStatus[] = ["draft", "rejected"];

type EditAction = "shorter" | "more_formal" | "more_casual" | "add_emojis";

const EDIT_ACTIONS: { action: EditAction; label: string }[] = [
  { action: "shorter", label: "קצר יותר" },
  { action: "more_formal", label: "יותר רשמי" },
  { action: "more_casual", label: "יותר קליל" },
  { action: "add_emojis", label: "הוספת אימוג'ים" },
];

export default function PostPage() {
  const { id } = useParams<{ id: string }>();
  const [post, setPost] = useState<PostDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [myEmail, setMyEmail] = useState<string | null>(null);
  const [canEditBrand, setCanEditBrand] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [editing, setEditing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    apiFetch<{ email: string }>("/auth/me")
      .then((me) => setMyEmail(me.email))
      .catch(() => {});
  }, []);

  useEffect(() => {
    apiFetch<PostDetail>(`/posts/${id}`)
      .then((loaded) => {
        setPost(loaded);
        apiFetch<{ can_edit: boolean }>(`/brands/${loaded.brand_id}/profile`)
          .then((p) => setCanEditBrand(p.can_edit))
          .catch(() => {});
      })
      .catch((e) =>
        setError(e instanceof ApiError && e.status === 404 ? "הפוסט לא נמצא" : "לא הצלחנו לטעון את הפוסט"),
      );
  }, [id, reloadKey]);

  const canSubmit =
    post !== null && myEmail !== null && post.author_email === myEmail && SUBMITTABLE.includes(post.status);

  const canEditAi =
    post !== null &&
    myEmail !== null &&
    SUBMITTABLE.includes(post.status) &&
    (post.author_email === myEmail || canEditBrand);

  async function submitForApproval() {
    if (!window.confirm("לשלוח את הפוסט לאישור בעלת המותג?")) return;

    setSubmitting(true);
    try {
      const updated = await apiFetch<PostDetail>(`/posts/${id}/submit`, { method: "POST" });
      setPost(updated);
      toast.success("הפוסט נשלח לאישור");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        toast.error("הפוסט כבר נשלח לאישור");
        setReloadKey((k) => k + 1);
      } else {
        toast.error("לא הצלחנו לשלוח, נסו שוב");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function runEdit(action: EditAction) {
    setEditing(true);
    try {
      const updated = await apiFetch<PostDetail>(`/posts/${id}/edit-ai`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      setPost(updated);
      toast.success("הטיוטה עודכנה");
    } catch (err) {
      toast.error(err instanceof ApiError && err.status === 504 ? "ה־AI לא ענה בזמן" : "לא הצלחנו לערוך");
    } finally {
      setEditing(false);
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
            <span className="rounded-full bg-primary/10 px-3 py-1 text-sm">{FORMAT_LABELS[post.format]}</span>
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

          <PostPreview format={post.format} body={post.body_json} showFormat={false} />

          {canEditAi && (
            <div className="flex flex-col gap-2 rounded-2xl border bg-card p-4">
              <p className="flex items-center gap-2 text-sm font-semibold">
                <Wand2 className="size-4" />
                עריכה עם AI
              </p>
              <div className="flex flex-wrap gap-2">
                {EDIT_ACTIONS.map(({ action, label }) => (
                  <Button
                    key={action}
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={editing}
                    onClick={() => runEdit(action)}
                  >
                    {editing ? "..." : label}
                  </Button>
                ))}
              </div>
            </div>
          )}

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