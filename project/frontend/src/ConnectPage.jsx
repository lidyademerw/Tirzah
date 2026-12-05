import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useTirzah } from "./App";
import { connectApply, connectDirectory, connectReport, connectRequest, connectWithdraw } from "./api";
import PageHeader from "./components/PageHeader";

const CATEGORIES = ["mental_health", "legal", "organization", "volunteer"];
const TYPES = ["listening", "information", "referral_intro"];

export default function ConnectPage() {
  const { t, view } = useTirzah();
  const applyMode = useLocation().pathname.endsWith("/apply");
  const [rows, setRows] = useState({ profiles: [], organizations: [] });
  const [directoryLoading, setDirectoryLoading] = useState(true);
  const [directoryError, setDirectoryError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState(null);
  const [form, setForm] = useState({ support_type: "listening", note: "", contact_kind: "none", contact_value: "", for_minor: false });
  const [review, setReview] = useState(null);
  const [sent, setSent] = useState(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let gone = false;
    setDirectoryLoading(true);
    setDirectoryError("");
    connectDirectory()
      .then((body) => {
        if (!gone) {
          setRows(body);
          setDirectoryError("");
        }
      })
      .catch(() => {
        if (!gone) setDirectoryError(t("connect.load_error"));
      })
      .finally(() => {
        if (!gone) setDirectoryLoading(false);
      });
    return () => {
      gone = true;
    };
  }, [reloadKey, t]);

  const profiles = rows.profiles.filter((item) => {
    if (category && item.category !== category) return false;
    const needle = query.trim().toLowerCase();
    if (!needle) return true;
    return item.display_name.toLowerCase().includes(needle) || item.role_title.toLowerCase().includes(needle);
  });

  function startReview(event) {
    event.preventDefault();
    if (!picked) return;
    setNotice("");
    setReview({ ...form, supporter_id: picked.id, display_name: picked.display_name });
  }

  async function confirmRequest() {
    if (!review || !view?.session_id) return;
    setNotice("");
    try {
      const body = await connectRequest({
        session_id: view.session_id,
        supporter_id: review.supporter_id,
        support_type: review.support_type,
        note: review.for_minor ? "" : review.note,
        contact_kind: review.for_minor ? "none" : review.contact_kind,
        contact_value: review.for_minor ? "" : review.contact_value,
        confirmed: true,
        for_minor: review.for_minor,
      });
      setSent(body);
      setReview(null);
    } catch (error) {
      setNotice(error.status === 409 ? t("connect.minor") : t("connect.closed"));
    }
  }

  async function withdraw() {
    if (!sent?.id || !view?.session_id) return;
    const body = await connectWithdraw(sent.id, view.session_id);
    setSent(body);
  }

  async function report(supporterId) {
    if (!view?.session_id) return;
    await connectReport({ session_id: view.session_id, supporter_id: supporterId, reason: "safety" });
    setNotice(t("connect.report"));
  }

  return (
    <div className="space-y-8">
      <PageHeader t={t} title={t("connect.title")} subtitle={t("connect.intro")} />
      <p className="text-sm text-muted">{t("connect.fictional")}</p>

      {applyMode ? <ApplyForm t={t} /> : null}

      <div className="space-y-3">
        <label className="block text-sm" htmlFor="connect-search">
          {t("connect.search")}
          <input
            id="connect-search"
            className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <div className="flex flex-wrap gap-2" role="group" aria-label={t("connect.search")}>
          <button type="button" className="btn btn-ghost" onClick={() => setCategory("")}>{t("connect.all")}</button>
          {CATEGORIES.map((code) => (
            <button type="button" key={code} className="btn btn-ghost" aria-pressed={category === code} onClick={() => setCategory(code)}>
              {t(`connect.cat.${code}`)}
            </button>
          ))}
        </div>
      </div>

      {directoryLoading ? (
        <div className="grid gap-4 sm:grid-cols-2" role="status" aria-label={t("connect.loading")}>
          {[0, 1].map((item) => (
            <div key={item} className="connect-skeleton card p-4" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
          ))}
          <span className="sr-only">{t("connect.loading")}</span>
        </div>
      ) : null}
      {directoryError ? (
        <div className="banner flex flex-wrap items-center justify-between gap-3" role="alert">
          <span>{directoryError}</span>
          <button type="button" className="btn btn-ghost" onClick={() => setReloadKey((key) => key + 1)}>
            {t("ux.chat.retry")}
          </button>
        </div>
      ) : null}
      {!directoryLoading && !directoryError && profiles.length === 0 ? <p>{t("connect.empty")}</p> : null}
      {!directoryLoading && !directoryError ? (
        <ul className="grid gap-4 sm:grid-cols-2">
          {profiles.map((item) => (
          <li key={item.id} className="rounded-2xl border border-line/30 bg-surface p-4">
            {item.fictional ? <p className="text-xs text-muted">{t("connect.fictional")}</p> : null}
            <h2 className="font-display text-2xl">{item.display_name}</h2>
            <p>{item.role_title}</p>
            <p className="text-sm text-muted">{t(`connect.cat.${item.category}`)}</p>
            {item.organization ? <p className="text-sm">{item.organization}</p> : null}
            <p className="text-sm">
              {t("connect.level")}: {item.fictional ? t("connect.demo_verification") : t(`connect.level.${item.verification_level}`)}
            </p>
            <p className="text-sm">{item.qualifications}</p>
            <p className="text-sm">{t("connect.languages")}: {item.languages.join(", ")}</p>
            <p className="text-sm">{t("connect.areas")}: {item.support_areas.map((code) => t(`connect.support.${code}`)).join(", ")}</p>
            <p className="text-sm">{t("connect.availability")}: {t(`connect.availability.${item.availability}`)}</p>
            {item.volunteer_limit ? <p className="text-sm">{t("connect.volunteer_limit")}</p> : null}
            {item.fictional ? (
              <p className="mt-3 rounded-lg bg-surface-raised p-3 text-sm text-muted">
                {t("connect.demo_no_request")}
              </p>
            ) : (
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn btn-primary" onClick={() => { setPicked(item); setReview(null); setSent(null); }}>
                  {t("connect.request")}
                </button>
                <button type="button" className="btn btn-ghost" onClick={() => report(item.id)}>{t("connect.report")}</button>
              </div>
            )}
          </li>
          ))}
        </ul>
      ) : null}

      <section className="space-y-3">
        <h2 className="font-display text-2xl">{t("connect.organizations")}</h2>
        {!directoryLoading && !directoryError && rows.organizations.length === 0 ? <p>{t("connect.empty")}</p> : null}
        {!directoryLoading && !directoryError ? <ul className="grid gap-4 sm:grid-cols-2">
          {rows.organizations.map((org) => (
            <li key={org.id} className="rounded-2xl border border-line/30 bg-surface p-4">
              {org.fictional ? <p className="text-xs text-muted">{t("connect.fictional")}</p> : null}
              <h3 className="font-display text-xl">{org.display_name}</h3>
              <p className="text-sm">{org.summary}</p>
              <p className="text-sm">{t("connect.languages")}: {org.languages.join(", ")}</p>
            </li>
          ))}
        </ul> : null}
      </section>

      {picked ? (
        <form className="space-y-3 rounded-2xl border border-line/30 bg-surface p-4" onSubmit={startReview}>
          <h2 className="font-display text-2xl">{t("connect.request")}: {picked.display_name}</h2>
          <label className="block text-sm" htmlFor="support-type">
            {t("connect.areas")}
            <select
              id="support-type"
              className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
              value={form.support_type}
              onChange={(event) => setForm({ ...form, support_type: event.target.value })}
            >
              {TYPES.map((code) => (
                <option key={code} value={code}>{t(`connect.support.${code}`)}</option>
              ))}
            </select>
          </label>
          <label className="block text-sm" htmlFor="request-note">
            {t("connect.note")}
            <input
              id="request-note"
              className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
              maxLength={280}
              value={form.note}
              onChange={(event) => setForm({ ...form, note: event.target.value })}
            />
          </label>
          <fieldset className="space-y-1 text-sm">
            <legend>{t("connect.share")}</legend>
            {["none", "phone", "email"].map((kind) => (
              <label key={kind} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="contact"
                  checked={form.contact_kind === kind}
                  onChange={() => setForm({ ...form, contact_kind: kind, contact_value: kind === "none" ? "" : form.contact_value })}
                />
                {t(`connect.share_${kind}`)}
              </label>
            ))}
          </fieldset>
          {form.contact_kind !== "none" ? (
            <label className="block text-sm" htmlFor="contact-value">
              {t(`connect.share_${form.contact_kind}`)}
              <input
                id="contact-value"
                className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                value={form.contact_value}
                onChange={(event) => setForm({ ...form, contact_value: event.target.value })}
              />
            </label>
          ) : null}
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.for_minor}
              onChange={(event) => setForm({ ...form, for_minor: event.target.checked })}
            />
            {t("connect.minor")}
          </label>
          <button type="submit" className="btn btn-primary">{t("connect.review")}</button>
        </form>
      ) : null}

      {review ? (
        <section className="space-y-2 rounded-2xl border border-line/30 bg-surface p-4">
          <h2 className="font-display text-2xl">{t("connect.review")}</h2>
          <p>{review.display_name}</p>
          <p>{t(`connect.support.${review.support_type}`)}</p>
          {review.note ? <p>{review.note}</p> : null}
          <p>{t(`connect.share_${review.contact_kind}`)}{review.contact_value ? `: ${review.contact_value}` : ""}</p>
          <button type="button" className="btn btn-primary" onClick={confirmRequest}>{t("connect.confirm")}</button>
        </section>
      ) : null}

      {sent ? (
        <section className="space-y-2">
          <p>{t("connect.sent")}: {t(`connect.${sent.status}`) || sent.status}</p>
          {sent.status === "pending" ? (
            <button type="button" className="btn btn-ghost" onClick={withdraw}>{t("connect.withdraw")}</button>
          ) : null}
        </section>
      ) : null}
      {notice ? <p role="status">{notice}</p> : null}
    </div>
  );
}

function ApplyForm({ t }) {
  const [form, setForm] = useState({
    display_name: "",
    category: "volunteer",
    role_title: "",
    organization_name: "",
    verification_type: "training",
    summary: "",
    languages: "am",
    support_areas: "listening",
    availability: "limited",
  });
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      await connectApply({
        ...form,
        languages: form.languages.split(",").map((item) => item.trim()).filter(Boolean),
        support_areas: form.support_areas.split(",").map((item) => item.trim()).filter(Boolean),
      });
      setDone(true);
    } catch {
      setError(t("connect.closed"));
    }
  }

  if (done) return <p role="status">{t("connect.application_sent")}</p>;

  return (
    <form className="space-y-3 rounded-2xl border border-line/30 bg-surface p-4" onSubmit={submit}>
      <h2 className="font-display text-2xl">{t("connect.apply")}</h2>
      <p className="text-sm">{t("connect.apply_lead")}</p>
      <p className="text-sm">{t("connect.no_documents")}</p>
      {[
        ["display_name", "connect.name"],
        ["role_title", "connect.role"],
        ["organization_name", "connect.organizations"],
        ["summary", "connect.note"],
      ].map(([key, label]) => (
        <label key={key} className="block text-sm">
          {t(label)}
          <input
            className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
            required={key !== "organization_name"}
            maxLength={key === "summary" ? 400 : 160}
            value={form[key]}
            onChange={(event) => setForm({ ...form, [key]: event.target.value })}
          />
        </label>
      ))}
      <label className="block text-sm">
        {t("connect.cat.volunteer")}
        <select className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
          {CATEGORIES.map((code) => <option key={code} value={code}>{t(`connect.cat.${code}`)}</option>)}
        </select>
      </label>
      <label className="block text-sm">
        {t("connect.level")}
        <select className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2" value={form.verification_type} onChange={(event) => setForm({ ...form, verification_type: event.target.value })}>
          {["identity", "credentials", "organization", "training"].map((code) => (
            <option key={code} value={code}>{t(`connect.level.${code}`)}</option>
          ))}
        </select>
      </label>
      <button type="submit" className="btn btn-primary">{t("connect.apply")}</button>
      {error ? <p role="status">{error}</p> : null}
    </form>
  );
}
