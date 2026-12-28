"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { getAccessToken } from "@/lib/auth-storage";

// Always render children so Next.js can validate the page segment. The token lives in
// sessionStorage, so the redirect can only run in the browser.
export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();

  useEffect(() => {
    if (!getAccessToken()) router.replace("/login");
  }, [router]);

  return children;
}
