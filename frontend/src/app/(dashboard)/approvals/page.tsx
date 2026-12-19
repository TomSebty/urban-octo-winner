"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Check, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api";
import type { Role } from "@/lib/roles";

type Brand = { id: number; name: string };
type PendingPost = {
  id: number;
  title: string;
  body_json: { hook?: string; body?: string; cta?: string };
  updated_at: string;
  brandName: string; // added here, so an owner of several brands sees which one
};

const MAX_COMMENT = 1000; // same limit as the backend

export default function ApprovalsPage() {
  const [posts, setPosts] = useState<PendingPost[] | undefined>(undefined); // undefined while loading
  const [error, setError] = useState<"forbidden" | "failed" | null>(null);
  const [reloadKey, setReloadKey] = useState(0); // bump it to load the queue again
  const [busyId, setBusyId] = useState<number | null>(null);
  const [rejecting, setRejecting] = useState<PendingPost | null>(null); // the post in the reject dialog
  const [comment, setComment] = useState("");

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const me = await apiFetch<{ role: Role }>("/auth/me");
        if (me.role !== "owner") {
          if (!ignore) setError("forbidden");
          return;
        }
        // Every brand I own, then the pending posts of each one, all at the same time.
        const brands = await apiFetch<Brand[]>("/brands");
        const perBrand = await Promise.all(
          brands.map(async (brand) => {
            const list = await apiFetch<Omit<PendingPost, "brandName">[]>(`/brands/${brand.id}/posts?status=pending`);
            return list.map((post) => ({ ...post, brandName: brand.name }));
          }),
        );
        if (!ignore) {
          // Oldest first: the post that has waited longest is on top.
          setPosts(perBrand.flat().sort((a, b) => a.updated_at.localeCompare(b.updated_at)));
          setError(null);
        }
      } catch {
        if (!ignore) setError("failed");
      }
    }
    load();
    return () => {
      ignore = true; // an older, slower answer must not overwrite a newer one
    };
  }, [reloadKey]);

  // Approve or reject. On success the post leaves the queue.
  async function review(post: PendingPost, action: "approve" | "reject", reviewComment?: string) {
    setBusyId(post.id);
    try {
      await apiFetch(`/posts/${post.id}/${action}`, {
        method: "POST",
        body: reviewComment === undefined ? undefined : JSON.stringify({ comment: reviewComment }),
      });
      setPosts((list) => list?.filter((p) => p.id !== post.id));
      setRejecting(null);
      toast.success(action === "approve" ? "הפוסט אושר" : "הפוסט נדחה");
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        toast.error("הפוסט הזה כבר טופל");
        setRejecting(null);
        setReloadKey((k) => k + 1);
      } else {
        toast.error("הפעולה נכשלה, נסו שוב");
      }
    } finally {
      setBusyId(null);
    }
  }

  function openReject(post: PendingPost) {
    setComment("");
    setRejecting(post);
  }

  if (error === "forbidden") {
    return <p className="text-muted-foreground">הדף הזה מיועד לבעלי מותגים.</p>;
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <h1 className="text-3xl font-bold">תור אישורים</h1>

      {error === "failed" && <p className="text-destructive">לא הצלחנו לטעון את התור, נסו לרענן את הדף.</p>}
      {!error && posts === undefined && <p className="text-muted-foreground">טוען...</p>}
      {!error && posts?.length === 0 && (
        <p className="rounded-2xl border bg-card p-6 text-center text-muted-foreground">
          אין פוסטים שממתינים לאישור 🎉
        </p>
      )}

      {posts?.map((post) => (
        <article key={post.id} className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
            <span>
              {post.brandName} · {new Date(post.updated_at).toLocaleDateString("he-IL")}
            </span>
            <Link href={`/content/${post.id}`} className="underline hover:text-foreground">
              לדף הפוסט
            </Link>
          </div>
          <p className="text-lg font-bold">{post.body_json.hook}</p>
          <p className="whitespace-pre-line">{post.body_json.body}</p>
          <p className="font-semibold text-primary">{post.body_json.cta}</p>
          <div className="flex gap-2 pt-2">
            <Button onClick={() => review(post, "approve")} disabled={busyId === post.id}>
              <Check className="size-4" />
              אישור
            </Button>
            <Button variant="outline" onClick={() => openReject(post)} disabled={busyId === post.id}>
              <X className="size-4" />
              דחייה
            </Button>
          </div>
        </article>
      ))}

      <Dialog open={rejecting !== null} onOpenChange={(open) => !open && setRejecting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>דחיית הפוסט</DialogTitle>
            <DialogDescription>כתבו ליוצרת מה לתקן. היא תראה את ההערה בדף הפוסט.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-2">
            <Label htmlFor="reject-comment">הערה</Label>
            <Textarea
              id="reject-comment"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="למשל: חסר המחיר, ואפשר לקצר את הפתיחה"
              rows={4}
              maxLength={MAX_COMMENT}
            />
          </div>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>ביטול</DialogClose>
            <Button
              variant="destructive"
              disabled={!comment.trim() || busyId === rejecting?.id}
              onClick={() => rejecting && review(rejecting, "reject", comment.trim())}
            >
              דחייה
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
