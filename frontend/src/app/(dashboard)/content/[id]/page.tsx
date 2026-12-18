"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { ApiError, apiFetch } from "@/lib/api";
import { STATUS_LABELS, type PostStatus } from "@/lib/post-status";

type PostDetail = {
  id: number;
  title: string;
  status: PostStatus;
  body_json: { hook?: string; body?: string; cta?: string };
  author_email: string | null;
  updated_at: string;
};

export default function PostPage() {
  const { id } = useParams<{ id: string }>();
  const [post, setPost] = useState<PostDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<PostDetail>(`/posts/${id}`)
      .then(setPost)
      .catch((e) =>
        setError(e instanceof ApiError && e.status === 404 ? "הפוסט לא נמצא" : "לא הצלחנו לטעון את הפוסט"),
      );
  }, [id]);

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
          <article className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
            <p className="text-lg font-bold">{post.body_json.hook}</p>
            <p className="whitespace-pre-line">{post.body_json.body}</p>
            <p className="font-semibold text-primary">{post.body_json.cta}</p>
          </article>
        </>
      )}
    </div>
  );
}
