"use client";

import { useState, type SubmitEvent } from "react";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api";
import type { PostStatus } from "@/lib/post-status";

type TextPost = { hook: string; body: string; cta: string };

export default function NewPostPage() {
  const [brief, setBrief] = useState("");
  const [loading, setLoading] = useState(false);
  const [post, setPost] = useState<TextPost | null>(null);

  async function generate(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    setLoading(true);
    setPost(null);
    try {
      const brands = await apiFetch<{ id: number }[]>("/brands");
      if (brands.length === 0) {
        toast.error("קודם צריך ליצור מותג, בעמוד פרופיל המותג");
        return;
      }
      const result = await apiFetch<{ id: number; status: PostStatus; text_post: TextPost }>(
        `/brands/${brands[0].id}/generate/text`,
        { method: "POST", body: JSON.stringify({ brief }) },
      );
      setPost(result.text_post);
      // A brand owner's own post is approved right away (#88).
      toast.success(
        result.status === "approved"
          ? "הפוסט אושר ונשמר בספריית התוכן"
          : "הפוסט נשמר כטיוטה בספריית התוכן",
      );
    } catch (error) {
      toast.error(
        error instanceof ApiError && error.status === 504
          ? "ה־AI לא ענה בזמן, נסו שוב בעוד רגע"
          : "לא הצלחנו ליצור את הפוסט, נסו שוב",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <h1 className="text-3xl font-bold">יצירת תוכן</h1>

      <form onSubmit={generate} className="flex flex-col gap-4">
        <div className="flex flex-col gap-2">
          <Label htmlFor="brief">על מה הפוסט?</Label>
          <Textarea
            id="brief"
            value={brief}
            onChange={(e) => setBrief(e.target.value)}
            placeholder="למשל: חלות טריות לשבת, הזמנות עד חמישי"
            rows={4}
            maxLength={2000}
            required
          />
        </div>
        <Button type="submit" disabled={loading || !brief.trim()} className="h-11 self-start">
          <Sparkles />
          {loading ? "יוצרים..." : "יצירת פוסט"}
        </Button>
      </form>

      {loading && (
        <div aria-label="טוען" className="flex animate-pulse flex-col gap-3 rounded-2xl border bg-card p-6">
          <div className="h-5 w-2/3 rounded bg-muted" />
          <div className="h-4 w-full rounded bg-muted" />
          <div className="h-4 w-5/6 rounded bg-muted" />
          <div className="h-4 w-1/3 rounded bg-muted" />
        </div>
      )}

      {post && (
        <article className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
          <p className="text-lg font-bold">{post.hook}</p>
          <p className="whitespace-pre-line">{post.body}</p>
          <p className="font-semibold text-primary">{post.cta}</p>
          <Link href="/library" className="text-sm text-muted-foreground hover:underline">
            לספריית התוכן
          </Link>
        </article>
      )}
    </div>
  );
}
