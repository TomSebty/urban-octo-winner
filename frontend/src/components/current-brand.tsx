"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { apiFetch } from "@/lib/api";

/** The name of the brand the screens work on (the user's first brand). */
export function CurrentBrand() {
  const pathname = usePathname();
  const [name, setName] = useState<string | null>(null);

  useEffect(() => {
    // Reload on page change, so a brand created a moment ago shows up.
    apiFetch<{ name: string }[]>("/brands")
      .then((brands) => setName(brands[0]?.name ?? "עוד אין מותג"))
      .catch(() => {});
  }, [pathname]);

  return <span className="text-lg font-bold">{name ?? "..."}</span>;
}
