export function Card({ muted = false, className = "", children }) {
  return <article className={`${muted ? "card card-muted" : "card"} ${className}`}>{children}</article>;
}

export function Paper({ className = "", children }) {
  return <div className={`paper ${className}`}>{children}</div>;
}
