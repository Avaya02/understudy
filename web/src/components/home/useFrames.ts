"use client";

import { useEffect, useRef, useState } from "react";

const FRAME_MS = 1000 / 24;

/**
 * Counts frames while the box is on screen, for a drawing that moves. It stays at `first` for people who ask for less motion.
 * With `start`, `first` is the end of a drawing that plays once, from `start`.
 */
export function useFrames(first: number, start = first) {
  const [frame, setFrame] = useState(first);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!box.current || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let timer: ReturnType<typeof setInterval> | undefined;
    let isReady = false;
    const observer = new IntersectionObserver(([entry]) => {
      clearInterval(timer);
      // The browser calls this once as soon as the page is ready, before the box is on screen.
      if (!isReady) setFrame(start);
      isReady = true;
      if (entry.isIntersecting) timer = setInterval(() => setFrame((current) => current + 1), FRAME_MS);
    });
    observer.observe(box.current);
    return () => {
      clearInterval(timer);
      observer.disconnect();
    };
  }, [start]);

  return [box, frame] as const;
}
