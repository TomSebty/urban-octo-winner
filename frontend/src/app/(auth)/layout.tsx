import type { ReactNode } from "react";
import { BrandLogo } from "@/components/brand-logo";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="grid min-h-screen flex-1 lg:grid-cols-2">
      {/* צד המותג */}
      <section className="relative hidden flex-col justify-between overflow-hidden bg-foreground p-12 text-background lg:flex">
        <BrandLogo />
        <div className="flex flex-col gap-6">
          <p className="text-sm font-semibold tracking-wide text-[#F09A72]">סטודיו תוכן מבוסס AI</p>
          <h2 className="text-5xl font-bold leading-tight">
            התוכן של העסק שלך,
            <br />
            <span className="text-[#F09A72]">פשוט מדויק יותר.</span>
          </h2>
          <p className="max-w-md text-lg text-background/70">
            יוצרים תוכן שמרגיש בדיוק כמו המותג שלכם, במהירות, בעקביות ובלי להתחיל כל פעם מחדש.
          </p>
        </div>
        <div className="absolute -bottom-24 -left-24 size-72 rotate-45 bg-primary" aria-hidden />
      </section>

      {/* צד הטופס */}
      <section className="flex items-center justify-center p-8">{children}</section>
    </main>
  );
}