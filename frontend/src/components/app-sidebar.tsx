"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarDays, ClipboardCheck, FileText, LogOut, Plus, Settings, Store, Users } from "lucide-react";
import { BrandLogo } from "@/components/brand-logo";
import { apiFetch } from "@/lib/api";
import { clearAccessToken } from "@/lib/auth-storage";
import { ROLE_LABELS, type Role } from "@/lib/roles";

const navItems = [
  { href: "/library", label: "ספריית התוכן", icon: FileText },
  { href: "/new-post", label: "יצירת תוכן", icon: Plus },
  { href: "/calendar", label: "לוח תוכן", icon: CalendarDays },
  { href: "/brand", label: "פרופיל המותג", icon: Store },
  { href: "/settings", label: "הגדרות", icon: Settings },
];

// Shown only to system admins. The API itself also refuses everyone else (403).
const adminItem = { href: "/admin/users", label: "ניהול משתמשים", icon: Users };

// Shown only to brand owners: they approve or reject their creators' posts (#90).
const ownerItem = { href: "/approvals", label: "תור אישורים", icon: ClipboardCheck };

export function AppSidebar() {
  const pathname = usePathname();
  const [me, setMe] = useState<{ email: string; role: Role } | null>(null);
  const items =
    me?.role === "admin"
      ? [...navItems, adminItem]
      : me?.role === "owner"
        ? [...navItems.slice(0, 2), ownerItem, ...navItems.slice(2)]
        : navItems;

  useEffect(() => {
    apiFetch<{ email: string; role: Role }>("/auth/me")
      .then(setMe)
      .catch(() => {});
  }, []);

  return (
    <aside className="flex w-64 shrink-0 flex-col bg-foreground p-4 text-background">
            <div className="px-2 py-4">
        <BrandLogo />
      </div>

      <nav className="mt-6 flex flex-1 flex-col gap-1">
        {items.map((item) => {
          const isActive = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={
                isActive
                  ? "flex items-center gap-3 rounded-xl bg-background px-3 py-3 font-semibold text-foreground"
                  : "flex items-center gap-3 rounded-xl px-3 py-3 text-background/70 hover:bg-background/10"
              }
            >
              <item.icon className="size-5" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="flex items-center gap-3 border-t border-background/15 px-2 pt-4">
        <span className="flex size-10 items-center justify-center rounded-full bg-primary font-bold uppercase text-primary-foreground">
          {me?.email.slice(0, 2)}
        </span>
        <div className="flex min-w-0 flex-1 flex-col text-sm">
          <span className="font-semibold">{me ? ROLE_LABELS[me.role] : "..."}</span>
          <span className="truncate text-background/60" dir="ltr">
            {me?.email}
          </span>
        </div>
        <Link href="/login" onClick={clearAccessToken} aria-label="התנתקות" className="rounded-lg p-2 hover:bg-background/10">
          <LogOut className="size-5" />
        </Link>
      </div>
    </aside>
  );
}