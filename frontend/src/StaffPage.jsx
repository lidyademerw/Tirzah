import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { referral, roleMe } from "./api";
import { useTirzah } from "./App";
import { Button } from "./components/Button";
import { Field } from "./components/Fields";
import PageHeader from "./components/PageHeader";
import { readRole } from "./roleSession";

export default function StaffPage() {
  const { t } = useTirzah();
  const [access, setAccess] = useState("checking");
  const [loading, setLoading] = useState(false);
  const [code, setCode] = useState("");
  const [row, setRow] = useState(null);
  const [missing, setMissing] = useState(false);
  const [lookupError, setLookupError] = useState(false);
  const token = readRole();

  useEffect(() => {
    let gone = false;
    if (!token) {
      setAccess("sign-in");
      return () => { gone = true; };
    }
    roleMe(token)
      .then((account) => {
        if (!gone) setAccess(account.role === "admin" && account.status === "active" ? "allowed" : "denied");
      })
      .catch((error) => {
        if (gone) return;
        if (error.status === 401) setAccess("sign-in");
        else if (error.status === 403) setAccess("denied");
        else setAccess("error");
      });
    return () => { gone = true; };
  }, [token]);

  async function onSubmit(event) {
    event.preventDefault();
    setMissing(false);
    setLookupError(false);
    setLoading(true);
    try {
      setRow(await referral(code.trim(), token));
    } catch (error) {
      setRow(null);
      if (error.status === 401) setAccess("sign-in");
      else if (error.status === 403) setAccess("denied");
      else if (error.status === 404) setMissing(true);
      else setLookupError(true);
    } finally {
      setLoading(false);
    }
  }

  if (access === "checking") {
    return <p role="status" className="text-sm text-muted">{t("staff.auth_checking")}</p>;
  }

  if (access !== "allowed") {
    const message = access === "sign-in"
      ? t("staff.auth_required")
      : access === "denied"
        ? t("staff.admin_required")
        : t("staff.load_error");
    return (
      <div className="mx-auto max-w-3xl space-y-5">
        <PageHeader t={t} title={t("staff.title")} subtitle={t("staff.lead")} />
        <p role="alert" className="rounded-xl border border-line/30 bg-surface p-4 text-sm text-muted">{message}</p>
        <Link to="/enter" className="btn btn-primary">{t("enter.cta")}</Link>
      </div>
    );
  }

  const rows = row
    ? [
        {
          code: row.code,
          categories: Object.entries(row.selections || {})
            .flatMap(([, codes]) => codes)
            .join(", "),
          expires: row.expires_at,
          status: row.fictional ? t("banner.fictional") : t("verify.verified"),
        },
      ]
    : [];

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader t={t} title={t("staff.title")} subtitle={t("staff.lead")} />

      <form onSubmit={onSubmit} className="grid max-w-xl gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
        <Field
          id="slip-code"
          label={t("staff.code")}
          value={code}
          autoComplete="off"
          onChange={(event) => setCode(event.target.value)}
        />
        <Button type="submit" disabled={loading || !code.trim()}>
          {loading ? t("staff.loading") : t("staff.lookup")}
        </Button>
      </form>

      {missing && <p role="status" className="text-sm text-muted">{t("staff.missing")}</p>}
      {lookupError && <p role="alert" className="text-sm text-muted">{t("staff.lookup_error")}</p>}

      <div className="overflow-auto rounded-xl border border-line/30">
        <table className="w-full min-w-[36rem] border-collapse text-left text-sm">
          <thead className="bg-surface">
            <tr>
              {[t("staff.code"), t("staff.categories"), t("staff.expires"), t("staff.status")].map((heading) => (
                <th key={heading} className="border-b border-line/20 px-4 py-3 font-semibold">
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="bg-bg text-muted">
              <td className="px-4 py-3">TZ-SAMPLE</td>
              <td className="px-4 py-3">{t("staff.sample")}</td>
              <td className="px-4 py-3">—</td>
              <td className="px-4 py-3">
                <span className="seal seal-quiet">{t("staff.sample")}</span>
              </td>
            </tr>
            {rows.map((item) => (
              <tr key={item.code}>
                <td className="px-4 py-3 font-semibold">{item.code}</td>
                <td className="px-4 py-3">{item.categories}</td>
                <td className="px-4 py-3">{item.expires}</td>
                <td className="px-4 py-3">
                  <span className="seal seal-quiet">{item.status}</span>
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td className="px-4 py-6 text-muted" colSpan={4}>
                  {t("staff.empty")}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
