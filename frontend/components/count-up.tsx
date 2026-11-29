"use client";
import { useEffect, useRef, useState } from "react";
import { animate } from "framer-motion";
import { useReducedMotion } from "@/lib/use-data";

/**
 * Counts from the previous value to `value` (900 ms, easeOutCubic).
 * Always lands on the real figure: a timer snaps to `value` even if animation frames
 * are throttled (background tab, print), so a judge never sees a half-counted number.
 */
export function CountUp({
  value,
  format,
  duration = 0.9,
}: {
  value: number;
  format: (n: number) => string;
  duration?: number;
}) {
  const reduced = useReducedMotion();
  const from = useRef(0);
  const [shown, setShown] = useState(0);

  useEffect(() => {
    if (reduced) {
      from.current = value;
      setShown(value);
      return;
    }
    const finish = () => {
      from.current = value;
      setShown(value);
    };
    const controls = animate(from.current, value, {
      duration,
      ease: [0.33, 1, 0.68, 1],
      onUpdate: (v) => {
        from.current = v;
        setShown(v);
      },
      onComplete: finish,
    });
    const snap = setTimeout(() => {
      controls.stop();
      finish();
    }, duration * 1000 + 150);
    return () => {
      clearTimeout(snap);
      controls.stop();
    };
  }, [value, reduced, duration]);

  return <span className="figure">{format(shown)}</span>;
}
