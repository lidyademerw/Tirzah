import { useEffect, useRef } from "react";

export function Torn({ className = "" }) {
  return (
    <svg className={`torn ${className}`} viewBox="0 0 1440 48" preserveAspectRatio="none" aria-hidden="true">
      <path
        fill="currentColor"
        d="M0 28c40-14 70 10 120 4s80-20 130-8 70 16 120 6 90-22 140-10 80 18 130 8 90-16 140-6 70 14 120 4 100-18 150-6 80 16 130 6 90-20 140-8 80 12 120 2V48H0Z"
      />
    </svg>
  );
}

export function Thread() {
  const ref = useRef(null);

  useEffect(() => {
    const node = ref.current;
    if (!node) return undefined;
    const mark = () => node.classList.add("is-drawn");
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      mark();
      return undefined;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          mark();
          observer.disconnect();
        }
      },
      { threshold: 0.2 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <svg className="pointer-events-none absolute left-0 top-0 hidden h-full w-24 md:block" viewBox="0 0 80 800" preserveAspectRatio="none" aria-hidden="true">
      <path
        ref={ref}
        className="thread"
        d="M40 10 C 70 120, 10 220, 46 340 S 12 520, 40 640 S 68 740, 36 790"
        fill="none"
        stroke="var(--moss)"
        strokeWidth="1.6"
        pathLength="1"
      />
    </svg>
  );
}

export function Rise({ className = "", children }) {
  const ref = useRef(null);
  useEffect(() => {
    const node = ref.current;
    if (!node) return undefined;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          node.classList.add("rise");
          observer.disconnect();
        }
      },
      { threshold: 0.15 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
}
