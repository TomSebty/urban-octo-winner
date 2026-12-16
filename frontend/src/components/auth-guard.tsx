"use client";

import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { getAccessToken } from "@/lib/auth-storage";

const noSubscribe = () => () => {};

// The token lives in sessionStorage, which only the browser can read, so the check runs on the client.
export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const token = useSyncExternalStore(noSubscribe, getAccessToken, () => null);

  useEffect(() => {
    // Read storage directly: on the first (hydration) render `token` is still the server's null.
    if (!getAccessToken()) router.replace("/login");
  }, [token, router]);

  if (!token) {
    return <p className="p-8 text-muted-foreground">טוען...</p>;
  }
  return children;
}
