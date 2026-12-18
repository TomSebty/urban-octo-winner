import type { ReactNode } from "react";
import { AppSidebar } from "@/components/app-sidebar";
import { AuthGuard } from "@/components/auth-guard";
import { CurrentBrand } from "@/components/current-brand";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <div className="flex min-h-screen flex-1">
        <AppSidebar />
        <div className="flex flex-1 flex-col">
          <header className="flex items-center border-b bg-card px-8 py-4">
            <div className="flex flex-col">
              <span className="text-xs text-muted-foreground">המותג הנוכחי</span>
              <CurrentBrand />
            </div>
          </header>
          <main className="flex-1 p-8">{children}</main>
        </div>
      </div>
    </AuthGuard>
  );
}
