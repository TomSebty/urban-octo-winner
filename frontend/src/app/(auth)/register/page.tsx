"use client";

import { useLayoutEffect, useRef, useState, type SubmitEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiFetch } from "@/lib/api";
import { setAccessToken } from "@/lib/auth-storage";

export default function RegisterPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);

  // Next.js keeps this page alive (hidden) after we navigate away, state and all.
  // Reset it when it's hidden, so coming back shows a fresh form with a working button.
  useLayoutEffect(() => {
    const form = formRef.current;
    return () => {
      setLoading(false);
      form?.reset();
    };
  }, []);

  async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    if (data.get("password") !== data.get("confirm")) {
      toast.error("הסיסמאות לא תואמות");
      return;
    }
    const email = data.get("email");
    const password = data.get("password");
    const role = data.get("role");
    setLoading(true);
    try {
      await apiFetch("/auth/register", { method: "POST", body: JSON.stringify({ email, password, role }) });
      // Log straight in, so a new user does not type the same details twice.
      const { access_token } = await apiFetch<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setAccessToken(access_token);
      router.push(role === "owner" ? "/brand" : "/library");
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      toast.error(
        status === 409
          ? "האימייל הזה כבר רשום. אפשר להיכנס"
          : status === 422
            ? "בדקו את האימייל. הסיסמה צריכה 8 עד 72 תווים (בעברית עד 36 אותיות)"
            : "לא הצלחנו ליצור את החשבון, נסו שוב",
      );
      setLoading(false);
    }
  }

  return (
    <form ref={formRef} method="post" onSubmit={handleSubmit} className="flex w-full max-w-sm flex-col gap-5">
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
        <Input id="password" name="password" type="password" minLength={8} className="h-11" required />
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
      <Button type="submit" className="h-12 text-base" disabled={loading}>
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