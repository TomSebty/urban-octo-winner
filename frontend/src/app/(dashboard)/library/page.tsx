"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FileText, SearchX } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiFetch } from "@/lib/api";
import { STATUS_LABELS, type PostStatus } from "@/lib/post-status";

type Post = {
  id: number;
  title: string;
  status: PostStatus;
  updated_at: string;
};

const PAGE_SIZE = 20;
const STATUSES = Object.keys(STATUS_LABELS) as PostStatus[]; // draft, pending, approved, rejected
const DATE_FORMAT = /^\d{4}-\d{2}-\d{2}$/; // what <input type="date"> gives: 2027-01-31

type Filters = { status: PostStatus | null; from: string; to: string };

// The query string for the API. We ask for one post more than we show:
// if it comes back, there is another page, and "load more" appears.
function apiQuery({ status, from, to }: Filters, offset: number): string {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE + 1), offset: String(offset) });
  if (status) params.set("status", status);
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  return params.toString();
}

// useSearchParams must sit inside <Suspense>, or the production build fails (Next docs):
// the page's HTML is prepared ahead of time, before anyone's address bar is known.
export default function LibraryPage() {
  return (
    <Suspense fallback={<LibraryHeading />}>
      <Library />
    </Suspense>
  );
}

function LibraryHeading() {
  return <h1 className="text-3xl font-bold">ספריית התוכן</h1>;
}

function Library() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  // The filters live in the address bar (?status=pending&from=2027-01-01&to=2027-01-31).
  // Anything invalid there is ignored, so a broken link still opens the library.
  const statusParam = searchParams.get("status");
  const status = STATUSES.includes(statusParam as PostStatus) ? (statusParam as PostStatus) : null;
  const fromParam = searchParams.get("from") ?? "";
  const toParam = searchParams.get("to") ?? "";
  const from = DATE_FORMAT.test(fromParam) ? fromParam : "";
  const to = DATE_FORMAT.test(toParam) ? toParam : "";
  const hasFilters = status !== null || from !== "" || to !== "";

  const [brandId, setBrandId] = useState<number | null | undefined>(undefined); // null = no brand yet
  const [posts, setPosts] = useState<Post[] | undefined>(undefined); // undefined while loading
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [failed, setFailed] = useState(false);

  // Load the first page again whenever a filter changes.
  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const brands = await apiFetch<{ id: number }[]>("/brands");
        if (brands.length === 0) {
          if (!ignore) setBrandId(null);
          return;
        }
        const page = await apiFetch<Post[]>(`/brands/${brands[0].id}/posts?${apiQuery({ status, from, to }, 0)}`);
        if (!ignore) {
          setBrandId(brands[0].id);
          setPosts(page.slice(0, PAGE_SIZE));
          setHasMore(page.length > PAGE_SIZE);
          setFailed(false);
        }
      } catch {
        if (!ignore) setFailed(true);
      }
    }
    load();
    return () => {
      ignore = true; // filters clicked fast: an older answer must not replace the newer list
    };
  }, [status, from, to]);

  async function loadMore() {
    if (!brandId || !posts) return;
    setLoadingMore(true);
    try {
      const page = await apiFetch<Post[]>(`/brands/${brandId}/posts?${apiQuery({ status, from, to }, posts.length)}`);
      setPosts([...posts, ...page.slice(0, PAGE_SIZE)]);
      setHasMore(page.length > PAGE_SIZE);
    } catch {
      setFailed(true);
    } finally {
      setLoadingMore(false);
    }
  }

  // Change some filters in the address bar. replace (not push): the back button leaves
  // the library instead of stepping through every filter click.
  function setFilters(changes: Record<string, string | null>) {
    const params = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value) params.set(key, value);
      else params.delete(key);
    }
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <LibraryHeading />

      {failed && <p className="text-destructive">לא הצלחנו לטעון את התוכן, נסו לרענן את הדף.</p>}
      {brandId === null && (
        <p className="text-muted-foreground">
          עוד אין מותג.{" "}
          <Link href="/brand" className="font-semibold text-primary hover:underline">
            לפרופיל המותג
          </Link>
        </p>
      )}

      {brandId !== null && (
        <div className="flex flex-col gap-4 rounded-2xl border bg-card p-4">
          <div className="flex flex-wrap gap-2">
            {[null, ...STATUSES].map((value) => (
              <Button
                key={value ?? "all"}
                size="sm"
                variant={status === value ? "default" : "outline"}
                onClick={() => setFilters({ status: value })}
              >
                {value ? STATUS_LABELS[value] : "הכול"}
              </Button>
            ))}
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <Label htmlFor="from">נוצר מתאריך</Label>
              {/* max / min stop a range that ends before it starts */}
              <Input
                id="from"
                type="date"
                value={from}
                max={to || undefined}
                onChange={(e) => setFilters({ from: e.target.value || null })}
                className="w-auto"
              />
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="to">עד תאריך</Label>
              <Input
                id="to"
                type="date"
                value={to}
                min={from || undefined}
                onChange={(e) => setFilters({ to: e.target.value || null })}
                className="w-auto"
              />
            </div>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={() => setFilters({ status: null, from: null, to: null })}>
                ניקוי סינון
              </Button>
            )}
          </div>
        </div>
      )}

      {!failed && brandId !== null && posts === undefined && <p className="text-muted-foreground">טוען...</p>}

      {posts?.length === 0 && !hasFilters && (
        <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed p-12 text-center">
          <FileText className="size-10 text-muted-foreground" />
          <p className="text-muted-foreground">עוד אין כאן תוכן. הפוסט הראשון מחכה לך.</p>
          <Link href="/new-post" className={buttonVariants()}>
            יצירת תוכן
          </Link>
        </div>
      )}

      {posts?.length === 0 && hasFilters && (
        <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed p-12 text-center">
          <SearchX className="size-10 text-muted-foreground" />
          <p className="text-muted-foreground">אין פוסטים שמתאימים לסינון.</p>
          <Button variant="outline" onClick={() => setFilters({ status: null, from: null, to: null })}>
            ניקוי סינון
          </Button>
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
                  <span className="rounded-full bg-muted px-3 py-1">{STATUS_LABELS[post.status]}</span>
                  {new Date(post.updated_at).toLocaleDateString("he-IL")}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {hasMore && (
        <Button variant="outline" onClick={loadMore} disabled={loadingMore} className="self-center">
          {loadingMore ? "טוען..." : "טעינת עוד"}
        </Button>
      )}
    </div>
  );
}
