"use client";

import { useState, type SubmitEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiFetch } from "@/lib/api";
import { setAccessToken } from "@/lib/auth-storage";

export default function LoginPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setLoading(true);
    try {
      const { access_token } = await apiFetch<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      setAccessToken(access_token);
      router.push("/library");
    } catch (error) {
      toast.error(
        error instanceof ApiError && error.status === 401
          ? "האימייל או הסיסמה שגויים"
          : "לא הצלחנו להתחבר, נסו שוב בעוד רגע",
      );
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex w-full max-w-sm flex-col gap-5">
      <div className="flex flex-col gap-2">
        <p className="text-sm font-semibold tracking-wide text-primary">טוב לראות אותך</p>
        <h1 className="text-4xl font-bold">כניסה לחשבון</h1>
        <p className="text-muted-foreground">הכניסו את הפרטים שלכם כדי להמשיך ליצור.</p>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="email">כתובת אימייל</Label>
        <Input id="email" name="email" type="email" placeholder="name@business.co.il" className="h-11" required />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="password">סיסמה</Label>
        <Input id="password" name="password" type="password" className="h-11" required />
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
      <Button type="submit" className="h-12 text-base" disabled={loading}>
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
  );
}