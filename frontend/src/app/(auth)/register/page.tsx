"use client";

import type { SubmitEvent } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function RegisterPage() {
  function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    if (data.get("password") !== data.get("confirm")) {
      toast.error("הסיסמאות לא תואמות");
      return;
    }
    toast.info("החיבור לשרת יתווסף בהמשך");
  }

  return (
    <form onSubmit={handleSubmit} className="flex w-full max-w-sm flex-col gap-5">
      <div className="flex flex-col gap-2">
        <p className="text-sm font-semibold tracking-wide text-primary">ברוכים הבאים</p>
        <h1 className="text-4xl font-bold">יצירת חשבון</h1>
        <p className="text-muted-foreground">כמה פרטים, ואפשר להתחיל ליצור.</p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="email">כתובת אימייל</Label>
        <Input id="email" name="email" type="email" placeholder="name@business.co.il" className="h-11" required />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="password">סיסמה</Label>
        <Input id="password" name="password" type="password" className="h-11" required />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="confirm">אימות סיסמה</Label>
        <Input id="confirm" name="confirm" type="password" className="h-11" required />
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">אני...</legend>
        <div className="grid grid-cols-2 gap-3">
          <label className="flex cursor-pointer items-center gap-2 rounded-xl border p-3 has-checked:border-primary has-checked:bg-primary/5">
            <input type="radio" name="role" value="owner" className="accent-primary" defaultChecked />
            בעל/ת עסק
          </label>
          <label className="flex cursor-pointer items-center gap-2 rounded-xl border p-3 has-checked:border-primary has-checked:bg-primary/5">
            <input type="radio" name="role" value="creator" className="accent-primary" />
            יוצר/ת תוכן
          </label>
        </div>
      </fieldset>
      <Button type="submit" className="h-12 text-base">
        יצירת חשבון
        <ArrowLeft />
      </Button>
      <p className="text-center text-sm text-muted-foreground">
        כבר יש לכם חשבון?{" "}
        <Link href="/login" className="font-semibold text-primary hover:underline">
          כניסה
        </Link>
      </p>
    </form>
  );
}