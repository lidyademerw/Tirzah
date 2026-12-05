import { useId } from "react";

/**
 * Original geometric TIRZAH brand emblem inspired by Ethiopian tibeb diamond
 * motifs and calm protective sanctuary geometry. Adapts automatically to the
 * active theme via `currentColor` and theme CSS custom properties.
 */
export function TirzahEmblem({ size = 28, className = "" }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      {/* Outer protective diamond */}
      <polygon
        points="18,3 33,18 18,33 3,18"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      {/* Inner rotated tibeb lattice square */}
      <rect
        x="10.5"
        y="10.5"
        width="15"
        height="15"
        rx="1.5"
        stroke="var(--moss)"
        strokeWidth="1.2"
      />
      {/* Cardinal stitch accents */}
      <path
        d="M18 6.5v3M18 26.5v3M6.5 18h3M26.5 18h3"
        stroke="var(--accent)"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      {/* Center sanctuary diamond */}
      <polygon
        points="18,13.5 22.5,18 18,22.5 13.5,18"
        fill="var(--accent)"
        fillOpacity="0.32"
        stroke="currentColor"
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      <circle cx="18" cy="18" r="1.4" fill="currentColor" />
    </svg>
  );
}

/**
 * Narrow woven tibeb geometric border strip with parallel decorative lines
 * and repeating diamond/cross-stitch motifs.
 */
export function TibebBorder({ className = "", variant = "subtle" }) {
  const patternId = useId().replace(/:/g, "");
  const accentStroke = variant === "accent" ? "var(--link)" : "var(--accent)";

  return (
    <div className={`tibeb-border ${className}`} aria-hidden="true">
      <svg
        width="100%"
        height="14"
        preserveAspectRatio="none"
        className="block h-[14px] w-full"
      >
        <defs>
          <pattern
            id={patternId}
            width="28"
            height="14"
            patternUnits="userSpaceOnUse"
          >
            {/* Parallel upper and lower woven guide threads */}
            <line
              x1="0"
              y1="2"
              x2="28"
              y2="2"
              stroke="var(--hairline)"
              strokeWidth="1"
            />
            <line
              x1="0"
              y1="12"
              x2="28"
              y2="12"
              stroke="var(--hairline)"
              strokeWidth="1"
            />
            {/* Repeating tibeb diamond motif */}
            <polygon
              points="14,3.5 19.5,7 14,10.5 8.5,7"
              fill="none"
              stroke="var(--moss)"
              strokeWidth="1.15"
            />
            {/* Small center embroidery stitch */}
            <polygon
              points="14,5.5 15.8,7 14,8.5 12.2,7"
              fill={accentStroke}
            />
            {/* Side parallel tick marks */}
            <line
              x1="2"
              y1="7"
              x2="5"
              y2="7"
              stroke="var(--border)"
              strokeWidth="1"
              strokeLinecap="round"
            />
            <line
              x1="23"
              y1="7"
              x2="26"
              y2="7"
              stroke="var(--border)"
              strokeWidth="1"
              strokeLinecap="round"
            />
          </pattern>
        </defs>
        <rect width="100%" height="14" fill={`url(#${patternId})`} />
      </svg>
    </div>
  );
}

/**
 * Editorial section divider combining a quiet horizontal rule with a centered
 * Ethiopian tibeb diamond cluster.
 */
export function TibebDivider({ className = "" }) {
  return (
    <div
      className={`tibeb-divider flex items-center gap-4 ${className}`}
      aria-hidden="true"
    >
      <span className="h-px flex-1 bg-line/20" />
      <svg width="56" height="14" viewBox="0 0 56 14" fill="none">
        <line x1="0" y1="7" x2="10" y2="7" stroke="var(--border)" strokeWidth="1" />
        <polygon points="16,3 20,7 16,11 12,7" stroke="var(--moss)" strokeWidth="1.1" />
        <polygon points="28,1.5 34,7 28,12.5 22,7" stroke="var(--border)" strokeWidth="1.2" />
        <polygon points="28,4.5 30.5,7 28,9.5 25.5,7" fill="var(--accent)" />
        <polygon points="40,3 44,7 40,11 36,7" stroke="var(--moss)" strokeWidth="1.1" />
        <line x1="46" y1="7" x2="56" y2="7" stroke="var(--border)" strokeWidth="1" />
      </svg>
      <span className="h-px flex-1 bg-line/20" />
    </div>
  );
}

/**
 * Reusable editorial frame with subtle cotton-weave texture and narrow top/bottom
 * tibeb accents. Respects lite mode and high-contrast themes via CSS tokens.
 */
export function TibebFrame({ children, className = "", weave = true }) {
  return (
    <div
      className={`tibeb-frame card overflow-hidden ${weave ? "cotton-weave" : ""} ${className}`}
    >
      <TibebBorder />
      <div className="p-6 sm:p-8">{children}</div>
      <TibebBorder />
    </div>
  );
}

/**
 * Editorial photographic mat frame inspired by woven Habesha tibeb selvedges.
 * Frames photography cleanly across all light, dark, and high-contrast themes.
 */
export function TibebPhotoFrame({
  src,
  alt,
  caption,
  aspect = "aspect-[4/5]",
  loading = "lazy",
  className = "",
}) {
  return (
    <figure className={`tibeb-photo-frame ${className}`}>
      <div className="tibeb-photo-mat">
        <div className={`relative overflow-hidden rounded-[8px] ${aspect}`}>
          <img
            src={src}
            alt={alt}
            loading={loading}
            decoding="async"
            className="h-full w-full object-cover"
          />
        </div>
        <div className="mt-3 flex items-center gap-3">
          <TibebBorder className="flex-1" />
        </div>
      </div>
      {caption && (
        <figcaption className="mt-2.5 text-xs tracking-wide text-muted">
          {caption}
        </figcaption>
      )}
    </figure>
  );
}
