"use client";
import { useEffect, useState } from "react";
import { api, isLive } from "@/lib/api";

/** Render's free tier sleeps: if /health takes > 2 s, say so. */
export function EngineBanner() {
  const [state, setState] = useState<"idle" | "waking" | "down">("idle");
  useEffect(() => {
    if (!isLive) return;
    let done = false;
    const t = setTimeout(() => !done && setState("waking"), 2000);
    api
      .health()
      .then(() => setState("idle"))
      .catch(() => setState("down"))
      .finally(() => {
        done = true;
        clearTimeout(t);
      });
    return () => clearTimeout(t);
  }, []);
  if (state === "idle") return null;
  return (
    <div role="status" className="no-print bg-ink px-4 py-1.5 text-center text-small text-white/85">
      {state === "waking" ? "Waking up the engine…" : "Live engine unavailable, showing cached demo."}
    </div>
  );
}
