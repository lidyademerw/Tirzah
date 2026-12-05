import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import {
  adminInspectReportedMessages,
  authLogin,
  authLogout,
  authVerifyMfa,
  freezeAdminConversation,
  getAdminVolunteers,
  patchAdminVolunteer,
  quickExit,
} from "./api";
import PageHeader from "./components/PageHeader";

export default function ConnectAdminPage() {
  const { t, view } = useTirzah();
  const [adminToken, setAdminToken] = useState(
    () =>
      sessionStorage.getItem("tirzah_adm_access") ||
      sessionStorage.getItem("tirzah_connect_admin") ||
      sessionStorage.getItem("tirzah_role") ||
      "",
  );
  const [refreshToken, setRefreshToken] = useState(() => sessionStorage.getItem("tirzah_adm_refresh") || "");
  const [tokenDraft, setTokenDraft] = useState(adminToken);
  const [emailOrPhone, setEmailOrPhone] = useState("admin@demo.tirzah.local");
  const [password, setPassword] = useState("");
  const [mfaTicket, setMfaTicket] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [mfaHint, setMfaHint] = useState("");

  const [data, setData] = useState(null);
  const [inspected, setInspected] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async (tok) => {
    if (!tok) {
      setData(null);
      return;
    }
    setError("");
    try {
      const res = await getAdminVolunteers(tok);
      setData(res);
    } catch {
      setData(null);
      setError("Admin 2FA sign-in or token required.");
    }
  }, []);

  useEffect(() => {
    load(adminToken);
  }, [adminToken, load]);

  function saveAdminToken(tok, ref = "") {
    const clean = (tok || "").trim();
    if (!clean) {
      sessionStorage.removeItem("tirzah_adm_access");
      sessionStorage.removeItem("tirzah_adm_refresh");
      sessionStorage.removeItem("tirzah_connect_admin");
      setAdminToken("");
      setRefreshToken("");
      setTokenDraft("");
      return;
    }
    if (clean.includes(".")) {
      sessionStorage.setItem("tirzah_adm_access", clean);
      if (ref) sessionStorage.setItem("tirzah_adm_refresh", ref);
      setRefreshToken(ref);
    } else {
      sessionStorage.setItem("tirzah_connect_admin", clean);
    }
    setAdminToken(clean);
    setTokenDraft(clean);
  }

  async function onStartAdminLogin(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await authLogin(emailOrPhone, password);
      if (res.role !== "admin") {
        setError("Administrator account required.");
        return;
      }
      setMfaTicket(res.mfa_ticket);
      setMfaHint(res.demo_otp_hint || "");
      setPassword("");
    } catch {
      setError("Invalid credentials or unauthorized account.");
    }
  }

  async function onVerifyAdminMfa(event) {
    event.preventDefault();
    setError("");
    try {
      const res = await authVerifyMfa(mfaTicket, mfaCode);
      setMfaTicket("");
      setMfaCode("");
      saveAdminToken(res.access_token, res.refresh_token || "");
      setNotice("Administrator signed in with mandatory 2FA.");
    } catch {
      setError("Invalid or expired verification code.");
    }
  }

  async function onLogoutAdmin() {
    try {
      await authLogout(refreshToken || null);
    } catch {
      // ignore
    }
    saveAdminToken("");
    setInspected(null);
  }

  function onSubmitToken(event) {
    event.preventDefault();
    saveAdminToken(tokenDraft);
  }

  async function decide(id, action, safeguardingTrained) {
    setError("");
    setNotice("");
    await patchAdminVolunteer(adminToken, id, {
      action,
      safeguarding_trained: safeguardingTrained,
    });
    setNotice(`Volunteer #${id} updated (${action}).`);
    await load(adminToken);
  }

  async function freezeChat(conversationId) {
    await freezeAdminConversation(adminToken, conversationId);
    setNotice(`Conversation ${conversationId} frozen.`);
    await load(adminToken);
  }

  async function inspectReported(conversationId) {
    setError("");
    try {
      const res = await adminInspectReportedMessages(adminToken, conversationId);
      setInspected(res);
      setNotice(`Logged audit record for reported chat ${conversationId}.`);
    } catch {
      setError("Only formally reported conversations can be inspected.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader
          t={t}
          title={t("connect_v2.admin_portal")}
          subtitle="Mandatory 2FA review desk: approve, re-verify (90-day cycle), suspend, freeze & audit."
        />
        <div className="flex gap-2">
          <Link to="/connect" className="btn btn-ghost text-sm">
            Seeker view
          </Link>
          <button
            type="button"
            className="btn btn-exit text-sm"
            onClick={() => quickExit(view?.session_id)}
          >
            {t("connect_v2.quick_exit")}
          </button>
        </div>
      </div>

      {/* Admin 2FA Login */}
      <div className="card space-y-3 border-[var(--hairline)] bg-raised p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Admin 2FA Sign-In</h2>
          <span className="pill">{t("connect_v2.demo_badge")}</span>
        </div>

        {!mfaTicket ? (
          <form onSubmit={onStartAdminLogin} className="grid gap-3 sm:grid-cols-3">
            <input
              type="text"
              aria-label="Admin email or phone"
              value={emailOrPhone}
              onChange={(e) => setEmailOrPhone(e.target.value)}
              placeholder="admin@demo.tirzah.local"
              className="field"
            />
            <input
              type="password"
              aria-label="Admin password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (demo: TirzahAdmin#2026)"
              className="field"
            />
            <button type="submit" className="btn btn-primary">
              Continue to 2FA
            </button>
          </form>
        ) : (
          <form onSubmit={onVerifyAdminMfa} className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              aria-label="Admin 6-digit 2FA code"
              maxLength={6}
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
              placeholder={mfaHint || "Enter 6-digit TOTP or Demo OTP"}
              className="field flex-1"
            />
            <button type="submit" className="btn btn-primary">
              Verify 2FA code
            </button>
          </form>
        )}
        {mfaHint && <p className="text-xs text-muted">{mfaHint}</p>}

        <form onSubmit={onSubmitToken} className="flex flex-col gap-2 border-t border-line/15 pt-3 sm:flex-row">
          <input
            type="password"
            aria-label="Administrator token"
            value={tokenDraft}
            onChange={(e) => setTokenDraft(e.target.value)}
            placeholder="Or enter TIRZAH_CONNECT_ADMIN key"
            className="field flex-1"
          />
          <button type="submit" className="btn btn-ghost">
            Unlock with key
          </button>
          {adminToken && (
            <button type="button" className="btn btn-ghost" onClick={onLogoutAdmin}>
              Sign out
            </button>
          )}
        </form>
      </div>

      {error && (
        <p role="alert" className="banner">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="banner">
          {notice}
        </p>
      )}

      {data && (
        <div className="space-y-6">
          <section className="card space-y-3 border-[var(--hairline)] bg-raised p-5">
            <h2 className="text-lg font-semibold text-ink">
              Volunteers ({(data.volunteers || []).length})
            </h2>
            <div className="space-y-3">
              {data.volunteers.map((v) => (
                <div
                  key={v.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line/20 bg-surface p-3.5 text-sm"
                >
                  <div>
                    <p className="font-semibold text-ink">{v.alias}</p>
                    <p className="text-xs text-muted">
                      Status: <strong>{v.status}</strong> · Expired (&gt;90d): {String(v.expired)} · Safeguarding:{" "}
                      {v.safeguarding_trained ? "Yes" : "No"} · Org: {v.organization_ref || "Independent"}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="btn btn-primary text-xs"
                      onClick={() => decide(v.id, v.status === "approved" ? "reverify" : "approve", v.safeguarding_trained)}
                    >
                      {v.status === "approved" ? "Re-verify (90d)" : "Approve"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost text-xs"
                      onClick={() => decide(v.id, "approve", !v.safeguarding_trained)}
                    >
                      {v.safeguarding_trained ? "Remove safeguarding" : "Flag safeguarding"}
                    </button>
                    {v.status !== "suspended" && (
                      <button
                        type="button"
                        className="btn btn-exit text-xs"
                        onClick={() => decide(v.id, "suspend", v.safeguarding_trained)}
                      >
                        Suspend
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="card space-y-3 border-[var(--hairline)] bg-raised p-5">
            <h2 className="text-lg font-semibold text-ink">
              Safety Reports ({(data.reports || []).length})
            </h2>
            {(data.reports || []).length === 0 ? (
              <p className="text-sm text-muted">No open reports.</p>
            ) : (
              <div className="space-y-2">
                {data.reports.map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line/20 bg-surface p-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-ink">
                        Reason: {r.reason} · Status: {r.status}
                      </p>
                      <p className="text-xs text-muted">
                        Conversation: {r.conversation_id || "none"} · Volunteer ID: {r.volunteer_id || "none"}
                      </p>
                    </div>
                    {r.conversation_id && (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          className="btn btn-ghost text-xs"
                          onClick={() => inspectReported(r.conversation_id)}
                        >
                          Inspect reported chat (audited)
                        </button>
                        <button
                          type="button"
                          className="btn btn-exit text-xs"
                          onClick={() => freezeChat(r.conversation_id)}
                        >
                          Freeze chat
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {inspected && (
              <div className="space-y-2 rounded-xl border border-[var(--accent)] bg-surface p-4 text-xs">
                <p className="font-semibold text-ink">
                  Audited read-only transcript for reported chat {inspected.conversation_id} (Report #{inspected.report_id})
                </p>
                {(inspected.messages || []).map((m) => (
                  <p key={m.id}>
                    <strong>{m.sender_role}:</strong> {m.body}
                  </p>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
