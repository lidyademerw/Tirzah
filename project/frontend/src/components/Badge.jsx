import { CheckIcon } from "./Icons";

export function Badge({ children, quiet = false, verified = false }) {
  const cls = verified ? "seal seal-verified" : quiet ? "seal seal-quiet" : "seal";
  return <span className={cls}>{children}</span>;
}

export function Seal({ status, date, t }) {
  const verified = status === "verified";
  const when = date ? date.slice(0, 10) : "";
  return (
    <Badge verified={verified} quiet={!verified}>
      {verified && <CheckIcon size={13} />}
      <span>{t(`verify.${status}`)}</span>
      {verified && when && (
        <>
          <span aria-hidden="true">·</span>
          <span>{when}</span>
        </>
      )}
    </Badge>
  );
}
