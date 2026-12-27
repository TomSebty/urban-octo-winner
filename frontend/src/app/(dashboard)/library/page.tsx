"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { FileText } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import { FORMAT_LABELS, type PostFormat } from "@/lib/post-formats";
import { STATUS_LABELS, type PostStatus } from "@/lib/post-status";

type Post = {
  id: number;
  title: string;
  format: PostFormat;
  status: PostStatus;
  updated_at: string;
};

export default function LibraryPage() {
  // undefined while loading, null when the user has no brand yet.
  const [posts, setPosts] = useState<Post[] | null | undefined>(undefined);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        const brands = await apiFetch<{ id: number }[]>("/brands");
        if (brands.length === 0) return setPosts(null);
        setPosts(await apiFetch<Post[]>(`/brands/${brands[0].id}/posts`));
      } catch {
        setFailed(true);
      }
    }
    load();
  }, []);

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <h1 className="text-3xl font-bold">ספריית התוכן</h1>

      {failed && <p className="text-destructive">לא הצלחנו לטעון את התוכן, נסו לרענן את הדף.</p>}
      {!failed && posts === undefined && <p className="text-muted-foreground">טוען...</p>}
      {posts === null && (
        <p className="text-muted-foreground">
          עוד אין מותג.{" "}
          <Link href="/brand" className="font-semibold text-primary hover:underline">
            לפרופיל המותג
          </Link>
        </p>
      )}

      {posts?.length === 0 && (
        <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed p-12 text-center">
          <FileText className="size-10 text-muted-foreground" />
          <p className="text-muted-foreground">עוד אין כאן תוכן. הפוסט הראשון מחכה לך.</p>
          <Link href="/new-post" className={buttonVariants()}>
            יצירת תוכן
          </Link>
        </div>
      )}

      {posts && posts.length > 0 && (
        <ul className="flex flex-col gap-3">
          {posts.map((post) => (
            <li key={post.id}>
              <Link
                href={`/content/${post.id}`}
                className="flex items-center justify-between rounded-xl border bg-card p-4 hover:border-primary"
              >
                <span className="font-semibold">{post.title}</span>
                <span className="flex items-center gap-4 text-sm text-muted-foreground">
                  <span className="rounded-full bg-primary/10 px-3 py-1">{FORMAT_LABELS[post.format]}</span>
                  <span className="rounded-full bg-muted px-3 py-1">{STATUS_LABELS[post.status]}</span>
                  {new Date(post.updated_at).toLocaleDateString("he-IL")}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
