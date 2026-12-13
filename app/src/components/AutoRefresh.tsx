"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

/** Re-render server data periodically while the tab is visible. */
export function AutoRefresh({ seconds = 60 }: { seconds?: number }) {
  const router = useRouter();
  const [left, setLeft] = useState(seconds);
  useEffect(() => {
    const id = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      setLeft((l) => {
        if (l <= 1) {
          router.refresh();
          return seconds;
        }
        return l - 1;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [router, seconds]);
  return <span className="muted" aria-live="off">자동 갱신 {left}s</span>;
}
