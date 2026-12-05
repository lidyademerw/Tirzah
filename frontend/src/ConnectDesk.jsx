import { useEffect, useState } from "react";
import { useTirzah } from "./App";
import {
  connectAdmin,
  connectAdminLogin,
  connectAvailability,
  connectCloseReport,
  connectDecideRequest,
  connectDesk,
  connectDeskLogin,
  connectReview,
  connectSuspend,
} from "./api";
import PageHeader from "./components/PageHeader";

const DESK_KEY = "tirzah_connect_desk";
const ADMIN_KEY = "tirzah_connect_admin";

export default function ConnectDesk({ mode }) {
  const { t } = useTirzah();
  const storageKey = mode === "admin" ? ADMIN_KEY : DESK_KEY;
  const [token, setToken] = useState(() => sessionStorage.getItem(storageKey) || "");
  const [home, setHome] = useState(null);
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!token) return;
    let gone = false;
    const read = mode === "admin" ? connectAdmin(token) : connectDesk(token);
    read
      .then((next) => {
        if (!gone) setHome(next);
      })
      .catch(() => {
        sessionStorage.removeItem(storageKey);
        if (!gone) {
          setToken("");
          setNotice("");
        }
      });
    return () => {
      gone = true;
    };
  }, [token, mode, storageKey]);

  async function signIn(event) {
    event.preventDefault();
    setNotice("");
    try {
      const body = mode === "admin"
        ? await connectAdminLogin(password)
        : await connectDeskLogin(name, password);
      sessionStorage.setItem(storageKey, body.token);
      setToken(body.token);
      setPassword("");
      const next = mode === "admin" ? await connectAdmin(body.token) : await connectDesk(body.token);
      setHome(next);
    } catch {
      setNotice(t("connect.closed"));
    }
  }

  async function load(current = token) {
    const next = mode === "admin" ? await connectAdmin(current) : await connectDesk(current);
    setHome(next);
  }

  if (!token || !home) {
    return (
      <div className="space-y-6">
        <PageHeader t={t} title={t(mode === "admin" ? "connect.admin" : "connect.desk")} subtitle={t("connect.fictional")} />
        <form className="space-y-3" onSubmit={signIn}>
          {mode === "desk" ? (
            <label className="block text-sm" htmlFor="desk-name">
              {t("connect.name")}
              <input id="desk-name" className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2" value={name} onChange={(event) => setName(event.target.value)} required />
            </label>
          ) : null}
          <label className="block text-sm" htmlFor="desk-pass">
            {t("connect.password")}
            <input id="desk-pass" type="password" className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} required />
          </label>
          {mode === "desk" ? <p className="text-sm text-muted">{t("connect.demo_pass")}</p> : null}
          <button type="submit" className="btn btn-primary">{t("connect.sign_in")}</button>
        </form>
        {notice ? <p role="status">{notice}</p> : null}
      </div>
    );
  }

  if (mode === "admin") return <AdminHome t={t} home={home} token={token} reload={load} />;
  return <DeskHome t={t} home={home} token={token} reload={load} />;
}

function DeskHome({ t, home, token, reload }) {
  const groups = ["pending", "accepted", "declined"];
  return (
    <div className="space-y-6">
      <PageHeader t={t} title={home.profile.display_name} subtitle={t(`connect.cat.${home.profile.category}`)} />
      <p>{t("connect.level")}: {t(`connect.level.${home.profile.verification_level}`)} · {t("connect.status.approved")}</p>
      {home.profile.volunteer_limit ? <p>{t("connect.volunteer_limit")}</p> : null}
      <label className="block text-sm" htmlFor="availability">
        {t("connect.availability")}
        <select
          id="availability"
          className="mt-1 rounded-lg border border-line/40 bg-surface px-3 py-2"
          value={home.availability}
          onChange={async (event) => {
            await connectAvailability(token, event.target.value);
            await reload();
          }}
        >
          {["weekdays", "evenings", "limited"].map((code) => (
            <option key={code} value={code}>{t(`connect.availability.${code}`)}</option>
          ))}
        </select>
      </label>
      {groups.map((status) => (
        <section key={status} className="space-y-2">
          <h2 className="font-display text-xl">{t(`connect.${status}`)}</h2>
          <ul className="space-y-2">
            {home.requests.filter((item) => item.status === status).map((item) => (
              <li key={item.id} className="rounded-xl border border-line/30 p-3 text-sm">
                <p>{t(`connect.support.${item.support_type}`)}</p>
                {item.note ? <p>{item.note}</p> : null}
                {item.contact_value ? <p>{t("connect.contact_kept")}: {item.contact_value}</p> : null}
                {status === "pending" ? (
                  <div className="mt-2 flex gap-2">
                    <button type="button" className="btn btn-primary" onClick={async () => { await connectDecideRequest(token, item.id, true); await reload(); }}>{t("connect.accept")}</button>
                    <button type="button" className="btn btn-ghost" onClick={async () => { await connectDecideRequest(token, item.id, false); await reload(); }}>{t("connect.decline")}</button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function AdminHome({ t, home, token, reload }) {
  return (
    <div className="space-y-6">
      <PageHeader t={t} title={t("connect.admin")} subtitle={t("connect.no_documents")} />
      <section className="space-y-2">
        <h2 className="font-display text-xl">{t("connect.applications")}</h2>
        <ul className="space-y-2">
          {home.applications.filter((item) => item.status === "pending").map((item) => (
            <li key={item.id} className="rounded-xl border border-line/30 p-3 text-sm">
              <p>{item.display_name} · {t(`connect.cat.${item.category}`)}</p>
              <p>{item.summary}</p>
              <div className="mt-2 flex gap-2">
                <button type="button" className="btn btn-primary" onClick={async () => { await connectReview(token, item.id, true); await reload(); }}>{t("connect.approve")}</button>
                <button type="button" className="btn btn-ghost" onClick={async () => { await connectReview(token, item.id, false); await reload(); }}>{t("connect.reject")}</button>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section className="space-y-2">
        <h2 className="font-display text-xl">{t("connect.desk")}</h2>
        <ul className="space-y-2">
          {home.supporters.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span>{item.display_name}{item.suspended ? ` · ${t("connect.suspend")}` : ""}</span>
              <button type="button" className="btn btn-ghost" onClick={async () => { await connectSuspend(token, item.id, !item.suspended); await reload(); }}>
                {t("connect.suspend")}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section className="space-y-2">
        <h2 className="font-display text-xl">{t("connect.audit")}</h2>
        <ul className="space-y-1 text-sm">
          {(home.audit || []).map((item, index) => (
            <li key={`${item.action}-${item.record_reference}-${index}`}>{item.actor} · {item.action}</li>
          ))}
        </ul>
      </section>
      <section className="space-y-2">
        <h2 className="font-display text-xl">{t("connect.reports")}</h2>
        <ul className="space-y-2">
          {home.reports.filter((item) => item.status === "open").map((item) => (
            <li key={item.id} className="flex items-center justify-between text-sm">
              <span>{item.reason}</span>
              <button type="button" className="btn btn-ghost" onClick={async () => { await connectCloseReport(token, item.id); await reload(); }}>{t("connect.close_report")}</button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
