"use client";

import { useState, useEffect } from "react";

const BREAKPOINT = 1280; // matches Tailwind xl:

/** Returns true when viewport width ≥ 1280px (xl breakpoint). */
export function useIsWide(): boolean {
  const [wide, setWide] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia(`(min-width: ${BREAKPOINT}px)`);
    setWide(mq.matches);
    const handler = (e: MediaQueryListEvent) => setWide(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  return wide;
}
