"use client";

import type { SubmitEvent } from "react";
import Link from "next/link";
import { ArrowLeft, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function LoginPage() {
  function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    toast.info("החיבור לשרת יתווסף בהמשך");
  }

  return (
    <main className="grid min-h-screen flex-1 lg:grid-cols-2">
      {/* צד המותג */}
      <section className="relative hidden flex-col justify-between overflow-hidden bg-foreground p-12 text-background lg:flex">
        <div className="flex items-center gap-3 text-2xl font-bold">
          <span className="flex size-12 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <Sparkles className="size-6" />
          </span>
          BrandVoice
        </div>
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
      <section className="flex items-center justify-center p-8">
        <form onSubmit={handleSubmit} className="flex w-full max-w-sm flex-col gap-5">
          <div className="flex flex-col gap-2">
            <p className="text-sm font-semibold tracking-wide text-primary">טוב לראות אותך</p>
            <h1 className="text-4xl font-bold">כניסה לחשבון</h1>
            <p className="text-muted-foreground">הכניסו את הפרטים שלכם כדי להמשיך ליצור.</p>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="email">כתובת אימייל</Label>
            <Input id="email" type="email" placeholder="name@business.co.il" className="h-11" required />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="password">סיסמה</Label>
            <Input id="password" type="password" className="h-11" required />
          </div>
          <div className="flex items-center justify-between text-sm">
            <label className="flex items-center gap-2">
              <input type="checkbox" className="size-4 accent-primary" />
              זכרו אותי
            </label>
            <Link href="#" className="font-semibold text-primary hover:underline">
              שכחתי סיסמה
            </Link>
          </div>
          <Button type="submit" className="h-12 text-base">
            כניסה לחשבון
            <ArrowLeft />
          </Button>
          <p className="text-center text-sm text-muted-foreground">
            עדיין אין לכם חשבון?{" "}
            <Link href="/register" className="font-semibold text-primary hover:underline">
              הצטרפו עכשיו
            </Link>
          </p>
        </form>
      </section>
    </main>
  );
}