import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import {
  authLogin,
  authLogout,
  authLogoutAll,
  authVerifyMfa,
  getVolunteerDashboard,
  patchVolunteerDashboard,
  quickExit,
  registerConnectVolunteer,
  respondConnectRequest,
} from "./api";
import { Select } from "./components/Fields";
import PageHeader from "./components/PageHeader";

const ROLES = [
  { value: "counsellor", label: "Counsellor" },
  { value: "peer_supporter", label: "Peer supporter" },
  { value: "legal_aid", label: "Legal-aid volunteer" },
  { value: "community_idir", label: "Community / Idir supporter" },
];
const SPECIALTIES = [
  "emotional_support",
  "legal_information",
  "online_abuse",
  "accompaniment",
  "helping_someone",
];
const DEMO_TOKENS = [
  { token: "demo-vol-rahel", label: "Rahel T. (Counsellor, Safeguarding)" },
  { token: "demo-vol-dawit", label: "Dawit M. (Legal aid, Instant share)" },
  { token: "demo-vol-betelhem", label: "Betelhem K. (Peer supporter)" },
];

export default function ConnectVolunteerPage() {
  const { t, view } = useTirzah();
  const [token, setToken] = useState(
    () => sessionStorage.getItem("tirzah_vol_access") || sessionStorage.getItem("tirzah_volunteer_token") || "",
  );
  const [refreshToken, setRefreshToken] = useState(() => sessionStorage.getItem("tirzah_vol_refresh") || "");
  const [tokenDraft, setTokenDraft] = useState(token);
  const [loginId, setLoginId] = useState("rahel@demo.tirzah.local");
  const [loginPassword, setLoginPassword] = useState("");
  const [mfaTicket, setMfaTicket] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [mfaHint, setMfaHint] = useState("");
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Registration form state
  const [alias, setAlias] = useState("");
  const [regLogin, setRegLogin] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [role, setRole] = useState("peer_supporter");
  const [languages, setLanguages] = useState(["am", "en"]);
  const [specialties, setSpecialties] = useState(["emotional_support"]);
  const [bio, setBio] = useState("");
  const [orgRef, setOrgRef] = useState("");
  const [availHours, setAvailHours] = useState("Mon-Fri 09:00-17:00 EAT");
  const [phone, setPhone] = useState("");
  const [telegram, setTelegram] = useState("");
  const [sms, setSms] = useState("");
  const [shareable, setShareable] = useState(["phone"]);
  const [safeguardingTrained, setSafeguardingTrained] = useState(false);
  const [conductAgreed, setConductAgreed] = useState(false);
  const [confidentialityAgreed, setConfidentialityAgreed] = useState(false);
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedTotp, setIssuedTotp] = useState("");

  const loadDashboard = useCallback(async (activeToken) => {
    if (!activeToken) {
      setDashboard(null);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await getVolunteerDashboard(activeToken);
      setDashboard(data);
    } catch {
      setDashboard(null);
      setError("Volunteer token was not recognized.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard(token);
  }, [token, loadDashboard]);

  function saveToken(nextToken, nextRefresh = "") {
    const clean = (nextToken || "").trim();
    if (!clean) {
      sessionStorage.removeItem("tirzah_volunteer_token");
      sessionStorage.removeItem("tirzah_vol_access");
      sessionStorage.removeItem("tirzah_vol_refresh");
      setToken("");
      setRefreshToken("");
      setTokenDraft("");
      return;
    }
    if (clean.includes(".")) {
      sessionStorage.setItem("tirzah_vol_access", clean);
      if (nextRefresh) sessionStorage.setItem("tirzah_vol_refresh", nextRefresh);
      setRefreshToken(nextRefresh);
    } else {
      sessionStorage.setItem("tirzah_volunteer_token", clean);
    }
    setToken(clean);
    setTokenDraft(clean);
  }

  async function onStartLogin(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await authLogin(loginId, loginPassword);
      setMfaTicket(res.mfa_ticket);
      setMfaHint(res.demo_otp_hint || "");
      setLoginPassword("");
    } catch {
      setError("Invalid credentials or unapproved/expired account.");
    }
  }

  async function onVerifyMfa(event) {
    event.preventDefault();
    setError("");
    try {
      const res = await authVerifyMfa(mfaTicket, mfaCode);
      setMfaTicket("");
      setMfaCode("");
      saveToken(res.access_token, res.refresh_token || "");
      setNotice("Signed in with 2FA.");
    } catch {
      setError("Invalid or expired verification code.");
    }
  }

  async function onLogout(allDevices = false) {
    try {
      if (allDevices && token.includes(".")) {
        await authLogoutAll(token);
      } else {
        await authLogout(refreshToken || null);
      }
    } catch {
      // Clear local session regardless
    }
    saveToken("");
    setNotice(allDevices ? "Logged out from all devices." : "Signed out.");
  }

  function toggleArray(list, setter, item) {
    setter(list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  }

  async function onRegister(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await registerConnectVolunteer({
        alias,
        role,
        languages,
        specialties,
        bio,
        organization_ref: orgRef,
        availability_hours: availHours,
        contacts: { phone, telegram, sms },
        shareable_channels: shareable,
        safeguarding_trained: safeguardingTrained,
        conduct_agreed: conductAgreed,
        confidentiality_agreed: confidentialityAgreed,
        email_or_phone: regLogin,
        password: regPassword,
      });
      setIssuedToken(res.volunteer_token);
      setIssuedTotp(res.totp_secret || "");
      saveToken(res.volunteer_token);
      setNotice("Registration submitted with status pending. An admin must verify your profile before login is enabled.");
    } catch {
      setError("Check all required fields, minimum 10-character password, languages, specialties, and agreements.");
    }
  }

  async function onUpdateSettings(patch) {
    if (!token) return;
    const updated = await patchVolunteerDashboard(token, patch);
    setDashboard(updated);
    setNotice("Settings saved.");
  }

  async function onDecideRequest(reqId, accept) {
    if (!token) return;
    await respondConnectRequest(reqId, accept, token);
    await loadDashboard(token);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader
          t={t}
          title={t("connect_v2.volunteer_portal")}
          subtitle="Register as a verified responder or manage your volunteer desk."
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

      <p className="text-xs text-muted">{t("connect_v2.limitations")}</p>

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

      {/* Volunteer Sign-In (Password + Mandatory 2FA + Demo Desk Switcher) */}
      <div className="card space-y-4 border-[var(--hairline)] bg-raised p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Volunteer 2FA Sign-In</h2>
          <span className="pill">{t("connect_v2.demo_badge")}</span>
        </div>

        {!mfaTicket ? (
          <form onSubmit={onStartLogin} className="grid gap-3 sm:grid-cols-3">
            <input
              type="text"
              aria-label="Volunteer email or phone"
              value={loginId}
              onChange={(e) => setLoginId(e.target.value)}
              placeholder="Email or phone (e.g. rahel@demo.tirzah.local)"
              className="field"
            />
            <input
              type="password"
              aria-label="Volunteer password"
              value={loginPassword}
              onChange={(e) => setLoginPassword(e.target.value)}
              placeholder="Password (demo: TirzahDemo#2026)"
              className="field"
            />
            <button type="submit" className="btn btn-primary">
              Continue to 2FA
            </button>
          </form>
        ) : (
          <form onSubmit={onVerifyMfa} className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              type="text"
              aria-label="6-digit 2FA code"
              maxLength={6}
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
              placeholder={mfaHint || "Enter 6-digit TOTP or Demo OTP"}
              className="field flex-1"
            />
            <button type="submit" className="btn btn-primary">
              Verify 2FA code
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setMfaTicket("")}>
              Cancel
            </button>
          </form>
        )}
        {mfaHint && <p className="text-xs text-muted">{mfaHint}</p>}

        <div className="flex flex-wrap items-center gap-2 border-t border-line/15 pt-3">
          {DEMO_TOKENS.map((item) => (
            <button
              key={item.token}
              type="button"
              className="btn btn-ghost text-xs"
              onClick={() => saveToken(item.token)}
            >
              {item.label}
            </button>
          ))}
          {token && (
            <>
              <button type="button" className="btn btn-ghost text-xs" onClick={() => onLogout(false)}>
                Sign out
              </button>
              {token.includes(".") && (
                <button type="button" className="btn btn-exit text-xs" onClick={() => onLogout(true)}>
                  Log out of all devices
                </button>
              )}
            </>
          )}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveToken(tokenDraft);
          }}
          className="flex flex-col gap-2 sm:flex-row"
        >
          <input
            type="text"
            aria-label="Volunteer access token"
            value={tokenDraft}
            onChange={(e) => setTokenDraft(e.target.value)}
            placeholder="Or paste demo volunteer token"
            className="field flex-1"
          />
          <button type="submit" className="btn btn-ghost">
            Open with token
          </button>
        </form>
        {issuedToken && (
          <p className="text-xs text-muted">
            Your desk token: <code>{issuedToken}</code>
            {issuedTotp ? ` · Setup TOTP secret: ${issuedTotp}` : ""}
          </p>
        )}
      </div>

      {/* Volunteer Dashboard when authenticated */}
      {!loading && dashboard && (
        <div className="space-y-5">
          <div className="card space-y-4 border-[var(--hairline)] bg-raised p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-semibold text-ink">{dashboard.profile.alias}</h2>
                <p className="text-xs text-muted">
                  Status: <strong>{dashboard.profile.status}</strong> · Organization/ref:{" "}
                  {dashboard.profile.organization_ref || "Independent"}
                </p>
              </div>
              <Select
                id="vol-availability"
                label="Availability"
                value={dashboard.profile.availability}
                onChange={(e) => onUpdateSettings({ availability: e.target.value })}
              >
                <option value="available">Available now</option>
                <option value="limited">Limited hours</option>
                <option value="offline">Offline</option>
              </Select>
            </div>

            <label className="flex items-start gap-2.5 text-sm text-ink">
              <input
                type="checkbox"
                checked={dashboard.profile.instant_share}
                onChange={(e) => onUpdateSettings({ instant_share: e.target.checked })}
              />
              <span>
                Allow instant share (off by default; lets adult seekers see shareable channels immediately after consent, never enabled for under-18 sessions)
              </span>
            </label>

            <div className="space-y-2 border-t border-line/15 pt-3">
              <h3 className="text-sm font-semibold text-ink">Shareable contact channels</h3>
              <div className="grid gap-2 sm:grid-cols-3">
                {(dashboard.profile.contacts || []).map((c) => (
                  <label
                    key={c.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-line/20 bg-surface px-3 py-2 text-xs"
                  >
                    <span>
                      <strong className="uppercase">{c.channel}:</strong> {c.value}
                    </span>
                    <input
                      type="checkbox"
                      checked={c.shareable}
                      onChange={(e) =>
                        onUpdateSettings({ shareable_channels: { [c.channel]: e.target.checked } })
                      }
                    />
                  </label>
                ))}
              </div>
            </div>
          </div>

          <div className="card space-y-3 border-[var(--hairline)] bg-raised p-5">
            <h3 className="text-base font-semibold text-ink">
              Incoming contact requests ({(dashboard.requests || []).length})
            </h3>
            {(dashboard.requests || []).length === 0 ? (
              <p className="text-sm text-muted">No contact requests yet.</p>
            ) : (
              <div className="space-y-2">
                {dashboard.requests.map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line/20 bg-surface p-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-ink">
                        Need: {r.need || "not shared"} · Language: {r.preferred_language || "not shared"}
                      </p>
                      <p className="text-xs text-muted">
                        Status: {r.status} · Channel: {r.preferred_channel}
                        {r.for_minor ? " · Under-18 safeguarding session" : ""}
                      </p>
                      {r.note && <p className="mt-1 text-xs text-ink">Note: {r.note}</p>}
                    </div>
                    {r.status === "pending" && (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          className="btn btn-primary text-xs"
                          onClick={() => onDecideRequest(r.id, true)}
                        >
                          Accept
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost text-xs"
                          onClick={() => onDecideRequest(r.id, false)}
                        >
                          Decline
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card space-y-3 border-[var(--hairline)] bg-raised p-5">
            <h3 className="text-base font-semibold text-ink">
              Active & demo conversations ({(dashboard.conversations || []).length})
            </h3>
            {(dashboard.conversations || []).length === 0 ? (
              <p className="text-sm text-muted">No active chats yet.</p>
            ) : (
              <div className="space-y-2">
                {dashboard.conversations.map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line/20 bg-surface p-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-ink">
                        {c.seeker_alias} · Status: {c.status}
                        {c.crisis_flagged ? " · Crisis notice" : ""}
                      </p>
                      <p className="text-xs text-muted">Conversation ID: {c.id}</p>
                    </div>
                    <Link
                      to={`/connect/chat/${c.id}?role=volunteer`}
                      className="btn btn-primary text-xs"
                    >
                      Open chat as volunteer
                    </Link>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Volunteer Registration Form */}
      <form onSubmit={onRegister} className="card space-y-4 border-[var(--hairline)] bg-raised p-5 sm:p-6">
        <h2 className="text-lg font-semibold text-ink">Register as a Connect volunteer</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm">
            <span className="font-medium text-ink">First name or alias</span>
            <input
              type="text"
              required
              value={alias}
              onChange={(e) => setAlias(e.target.value)}
              className="field mt-1 w-full"
            />
          </label>
          <Select id="reg-role" label="Role" value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </Select>
          <label className="text-sm">
            <span className="font-medium text-ink">Organization or community reference</span>
            <input
              type="text"
              value={orgRef}
              onChange={(e) => setOrgRef(e.target.value)}
              className="field mt-1 w-full"
            />
          </label>
          <label className="text-sm">
            <span className="font-medium text-ink">Login email or phone (for 2FA sign-in)</span>
            <input
              type="text"
              required
              value={regLogin}
              onChange={(e) => setRegLogin(e.target.value)}
              placeholder="name@example.org or +251..."
              className="field mt-1 w-full"
            />
          </label>
          <label className="text-sm">
            <span className="font-medium text-ink">Password (min 10 characters, Argon2id hashed)</span>
            <input
              type="password"
              required
              minLength={10}
              value={regPassword}
              onChange={(e) => setRegPassword(e.target.value)}
              className="field mt-1 w-full"
            />
          </label>
          <label className="text-sm">
            <span className="font-medium text-ink">Availability hours</span>
            <input
              type="text"
              value={availHours}
              onChange={(e) => setAvailHours(e.target.value)}
              className="field mt-1 w-full"
            />
          </label>
        </div>

        <label className="block text-sm">
          <span className="font-medium text-ink">Short bio (visible after approval)</span>
          <input
            type="text"
            maxLength={350}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            className="field mt-1 w-full"
          />
        </label>

        <div className="space-y-2 text-sm">
          <p className="font-medium text-ink">Languages</p>
          <div className="flex flex-wrap gap-4">
            {[
              ["am", "Amharic"],
              ["om", "Afaan Oromo"],
              ["en", "English"],
            ].map(([code, lbl]) => (
              <label key={code} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={languages.includes(code)}
                  onChange={() => toggleArray(languages, setLanguages, code)}
                />
                <span>{lbl}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="space-y-2 text-sm">
          <p className="font-medium text-ink">Specialties</p>
          <div className="flex flex-wrap gap-4">
            {SPECIALTIES.map((sp) => (
              <label key={sp} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={specialties.includes(sp)}
                  onChange={() => toggleArray(specialties, setSpecialties, sp)}
                />
                <span>{t(`connect_v2.need.${sp}`)}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <label className="text-sm">
            <span className="font-medium text-ink">Phone (stored encrypted)</span>
            <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} className="field mt-1 w-full" />
          </label>
          <label className="text-sm">
            <span className="font-medium text-ink">Telegram username</span>
            <input type="text" value={telegram} onChange={(e) => setTelegram(e.target.value)} className="field mt-1 w-full" />
          </label>
          <label className="text-sm">
            <span className="font-medium text-ink">SMS number</span>
            <input type="text" value={sms} onChange={(e) => setSms(e.target.value)} className="field mt-1 w-full" />
          </label>
        </div>

        <div className="flex flex-wrap gap-4 text-xs text-muted">
          {["phone", "telegram", "sms"].map((ch) => (
            <label key={ch} className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={shareable.includes(ch)}
                onChange={() => toggleArray(shareable, setShareable, ch)}
              />
              <span>Shareable: {ch}</span>
            </label>
          ))}
        </div>

        <div className="space-y-2 border-t border-line/15 pt-3 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={safeguardingTrained}
              onChange={(e) => setSafeguardingTrained(e.target.checked)}
            />
            <span>Completed youth/minor safeguarding training</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              required
              checked={conductAgreed}
              onChange={(e) => setConductAgreed(e.target.checked)}
            />
            <span>I agree to the TIRZAH volunteer code of conduct (no diagnosis, no victim-blaming).</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              required
              checked={confidentialityAgreed}
              onChange={(e) => setConfidentialityAgreed(e.target.checked)}
            />
            <span>I agree to the volunteer confidentiality agreement.</span>
          </label>
        </div>

        <button type="submit" className="btn btn-primary">
          Submit registration for review
        </button>
      </form>
    </div>
  );
}
