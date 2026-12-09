"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { FileText, LogOut, Plus, Settings, Sparkles, Store } from "lucide-react";

const navItems = [
  { href: "/library", label: "ספריית התוכן", icon: FileText },
  { href: "/new-post", label: "יצירת תוכן", icon: Plus },
  { href: "/brand", label: "פרופיל המותג", icon: Store },
  { href: "/settings", label: "הגדרות", icon: Settings },
];

export function AppSidebar() {
  const pathname = usePathname();

  return (
    <aside className="flex w-64 shrink-0 flex-col bg-foreground p-4 text-background">
      <div className="flex items-center gap-3 px-2 py-4 text-xl font-bold">
        <span className="flex size-10 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <Sparkles className="size-5" />
        </span>
        BrandVoice
      </div>

      <nav className="mt-6 flex flex-1 flex-col gap-1">
        {navItems.map((item) => {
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
        <span className="flex size-10 items-center justify-center rounded-full bg-primary font-bold text-primary-foreground">
          דנ
        </span>
        <div className="flex flex-1 flex-col text-sm">
          <span className="font-semibold">דנה כהן</span>
          <span className="text-background/60">dana@bakery.co.il</span>
        </div>
        <Link href="/login" aria-label="התנתקות" className="rounded-lg p-2 hover:bg-background/10">
          <LogOut className="size-5" />
        </Link>
      </div>
    </aside>
  );
}