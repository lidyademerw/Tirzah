export function Button({ variant = "primary", className = "", type = "button", ...props }) {
  return <button type={type} className={`btn btn-${variant} ${className}`} {...props} />;
}

export function ButtonLink({ variant = "ghost", className = "", ...props }) {
  return <a className={`btn btn-${variant} ${className}`} {...props} />;
}
