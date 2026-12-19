"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api";
import { ROLE_LABELS, type Role } from "@/lib/roles";

type AdminUser = { id: number; email: string; role: Role; is_blocked: boolean };
type UserPage = { items: AdminUser[]; total: number; limit: number; offset: number };

const PAGE_SIZE = 20;

const ROLE_BADGE: Record<Role, string> = {
  admin: "bg-primary text-primary-foreground",
  owner: "bg-secondary text-secondary-foreground",
  creator: "bg-muted text-muted-foreground",
};

export default function AdminUsersPage() {
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<UserPage | undefined>(undefined); // undefined while loading
  const [error, setError] = useState<"forbidden" | "failed" | null>(null);
  const [myId, setMyId] = useState<number | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  // Who am I? Used to hide the block button on my own row.
  useEffect(() => {
    apiFetch<{ id: number }>("/auth/me")
      .then((me) => setMyId(me.id))
      .catch(() => {});
  }, []);

  // Load users. Waits 300 ms after typing stops, so we don't call the API on every key.
  useEffect(() => {
    let ignore = false;
    const timer = setTimeout(async () => {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
      if (search.trim()) params.set("search", search.trim());
      try {
        const data = await apiFetch<UserPage>(`/admin/users?${params}`);
        if (!ignore) {
          setPage(data);
          setError(null);
        }
      } catch (err) {
        if (!ignore) setError(err instanceof ApiError && err.status === 403 ? "forbidden" : "failed");
      }
    }, 300);
    return () => {
      ignore = true; // an older, slower answer must not overwrite a newer one
      clearTimeout(timer);
    };
  }, [search, offset]);

  async function toggleBlock(user: AdminUser) {
    const action = user.is_blocked ? "unblock" : "block";
    const question = user.is_blocked
      ? `לבטל את החסימה של ${user.email}?`
      : `לחסום את ${user.email}? לא תהיה אפשרות להתחבר עם החשבון הזה.`;
    if (!window.confirm(question)) return;

    setBusyId(user.id);
    try {
      const updated = await apiFetch<AdminUser>(`/admin/users/${user.id}/${action}`, { method: "POST" });
      setPage((p) => p && { ...p, items: p.items.map((u) => (u.id === updated.id ? updated : u)) });
      toast.success(updated.is_blocked ? "החשבון נחסם" : "החסימה בוטלה");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "הפעולה נכשלה");
    } finally {
      setBusyId(null);
    }
  }

  if (error === "forbidden") {
    return <p className="text-muted-foreground">הדף הזה מיועד למנהלי מערכת בלבד.</p>;
  }

  const from = page && page.total > 0 ? offset + 1 : 0;
  const to = page ? offset + page.items.length : 0;

  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <h1 className="text-3xl font-bold">ניהול משתמשים</h1>

      <Input
        type="search"
        dir="ltr"
        placeholder="חיפוש לפי אימייל"
        value={search}
        onChange={(e) => {
          setSearch(e.target.value);
          setOffset(0); // a new search starts from the first page
        }}
        className="max-w-sm"
      />

      {error === "failed" && <p className="text-destructive">לא הצלחנו לטעון את המשתמשים, נסו לרענן את הדף.</p>}
      {!error && page === undefined && <p className="text-muted-foreground">טוען...</p>}
      {page?.items.length === 0 && <p className="text-muted-foreground">לא נמצאו משתמשים.</p>}

      {page && page.items.length > 0 && (
        <table className="w-full overflow-hidden rounded-xl border bg-card text-sm">
          <thead className="bg-muted text-muted-foreground">
            <tr>
              <th className="p-3 text-start font-medium">אימייל</th>
              <th className="p-3 text-start font-medium">תפקיד</th>
              <th className="p-3 text-start font-medium">סטטוס</th>
              <th className="p-3" />
            </tr>
          </thead>
          <tbody>
            {page.items.map((user) => (
              <tr key={user.id} className="border-t">
                <td className="p-3" dir="ltr">
                  {user.email}
                </td>
                <td className="p-3">
                  <span className={`rounded-full px-3 py-1 text-xs ${ROLE_BADGE[user.role]}`}>
                    {ROLE_LABELS[user.role]}
                  </span>
                </td>
                <td className="p-3">
                  {user.is_blocked ? (
                    <span className="font-semibold text-destructive">חסום</span>
                  ) : (
                    <span className="text-muted-foreground">פעיל</span>
                  )}
                </td>
                <td className="p-3 text-end">
                  {user.id !== myId && (
                    <Button
                      size="sm"
                      variant={user.is_blocked ? "outline" : "destructive"}
                      disabled={busyId === user.id}
                      onClick={() => toggleBlock(user)}
                    >
                      {user.is_blocked ? "ביטול חסימה" : "חסימה"}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {page && page.total > PAGE_SIZE && (
        <div className="flex items-center gap-3 text-sm">
          <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(offset - PAGE_SIZE)}>
            הקודם
          </Button>
          <span className="text-muted-foreground">
            {from}–{to} מתוך {page.total}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={to >= page.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            הבא
          </Button>
        </div>
      )}
    </div>
  );
}
