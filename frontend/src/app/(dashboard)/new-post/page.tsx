"use client";

import { useState, type SubmitEvent } from "react";
import Link from "next/link";
import { AlertTriangle, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { PostPreview } from "@/components/post-preview";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api";
import { FORMAT_LABELS, type CriticWarning, type PostBody, type PostFormat } from "@/lib/post-formats";
import type { PostStatus } from "@/lib/post-status";

type GenerateResult = {
  id: number;
  status: PostStatus;
  format: PostFormat;
  post: PostBody;
  critic_passed: boolean;
  critic_feedback: string[];
  attempts: number;
  warnings: CriticWarning[];
};

const FORMATS: PostFormat[] = ["text", "carousel", "image", "reel"];

export default function NewPostPage() {
  const [brief, setBrief] = useState("");
  const [format, setFormat] = useState<PostFormat>("text");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<GenerateResult | null>(null);

  async function generate(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    setLoading(true);
    setResult(null);
    try {
      const brands = await apiFetch<{ id: number }[]>("/brands");
      if (brands.length === 0) {
        toast.error("קודם צריך ליצור מותג, בעמוד פרופיל המותג");
        return;
      }
      const generated = await apiFetch<GenerateResult>(`/brands/${brands[0].id}/generate`, {
        method: "POST",
        body: JSON.stringify({ brief, format }),
      });
      setResult(generated);
      if (generated.warnings.length > 0) {
        toast.warning("הפוסט נשמר, אבל יש מילים אסורות — כדאי לערוך לפני פרסום");
      } else if (!generated.critic_passed) {
        toast.warning("המערכת שמרה טיוטה, אבל הביקורת ממליצה לערוך לפני שליחה");
      } else {
        toast.success(
          generated.status === "approved"
            ? "הפוסט אושר ונשמר בספריית התוכן"
            : "הפוסט נשמר כטיוטה בספריית התוכן",
        );
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 504) {
        toast.error("ה־AI לא ענה בזמן, נסו שוב בעוד רגע");
      } else if (error instanceof ApiError && error.warnings?.length) {
        toast.error("הפוסט מכיל מילים אסורות ולא נשמר");
        setResult(null);
      } else if (error instanceof ApiError && (error.status === 500 || error.status === 503)) {
        toast.error("Gemini עמוס כרגע, נסו שוב בעוד רגע");
      } else {
        toast.error("לא הצלחנו ליצור את הפוסט, נסו שוב");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <h1 className="text-3xl font-bold">יצירת תוכן</h1>
      <p className="text-sm text-muted-foreground">
        ה־AI משתמש בפוסטים מהעבר שהעליתם בפרופיל המותג (RAG), עובר ביקורת אוטומטית ושומר לספרייה.
      </p>

      <form onSubmit={generate} className="flex flex-col gap-4">
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-medium">סוג הפוסט</legend>
          <div className="flex flex-wrap gap-2">
            {FORMATS.map((f) => (
              <label
                key={f}
                className={`cursor-pointer rounded-full border px-4 py-2 text-sm ${format === f ? "border-primary bg-primary/10 font-semibold" : "border-border"}`}
              >
                <input
                  type="radio"
                  name="format"
                  value={f}
                  checked={format === f}
                  onChange={() => setFormat(f)}
                  className="sr-only"
                />
                {FORMAT_LABELS[f]}
              </label>
            ))}
          </div>
        </fieldset>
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
        </div>
      )}

      {result && (
        <div className="flex flex-col gap-4">
          {(result.warnings.length > 0 || !result.critic_passed) && (
            <div className="flex flex-col gap-2 rounded-2xl border border-amber-500/40 bg-amber-500/5 p-4 text-sm">
              <p className="flex items-center gap-2 font-semibold text-amber-800 dark:text-amber-200">
                <AlertTriangle className="size-4" />
                הערות לפני פרסום
              </p>
              {result.warnings.map((w) => (
                <p key={`${w.field}-${w.word}`}>
                  מילה אסורה &quot;{w.word}&quot; בשדה {w.field}
                </p>
              ))}
              {result.critic_feedback.map((note, i) => (
                <p key={i}>{note}</p>
              ))}
              <p className="text-muted-foreground">ניסיונות יצירה: {result.attempts}</p>
            </div>
          )}
          <PostPreview format={result.format} body={result.post} showFormat={false} />
          <Link href={`/content/${result.id}`} className="text-sm font-semibold text-primary hover:underline">
            לעריכה ושליחה לאישור
          </Link>
        </div>
      )}

      <p className="text-xs text-muted-foreground">
        טיפ: העלו פוסטים קודמים ב{" "}
        <Link href="/brand" className="underline">
          פרופיל המותג
        </Link>{" "}
        כדי שהטון יהיה דומה יותר.
      </p>
    </div>
  );
}