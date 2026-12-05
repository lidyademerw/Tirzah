export function Field({ id, label, ...props }) {
  return (
    <label className="block text-sm" htmlFor={id}>
      {label}
      <input id={id} className="field mt-1" {...props} />
    </label>
  );
}

export function Select({ id, label, children, ...props }) {
  return (
    <label className="block text-sm" htmlFor={id}>
      {label}
      <select id={id} className="select mt-1" {...props}>
        {children}
      </select>
    </label>
  );
}

export function Switch({ label, note, ...props }) {
  return (
    <label className="switch text-sm leading-6">
      <input type="checkbox" {...props} />
      <span>
        {label}
        {note && <span className="mt-1 block text-muted">{note}</span>}
      </span>
    </label>
  );
}
