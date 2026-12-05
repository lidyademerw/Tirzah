import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import {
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
  const [token, setToken] = useState(() => sessionStorage.getItem("tirzah_volunteer_token") || "");
  const [tokenDraft, setTokenDraft] = useState(token);
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Registration form state
  const [alias, setAlias] = useState("");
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

  function saveToken(nextToken) {
    const clean = (nextToken || "").trim();
    if (clean) sessionStorage.setItem("tirzah_volunteer_token", clean);
    else sessionStorage.removeItem("tirzah_volunteer_token");
    setToken(clean);
    setTokenDraft(clean);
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
      });
      setIssuedToken(res.volunteer_token);
      saveToken(res.volunteer_token);
      setNotice("Registration submitted with status pending. An admin must verify your profile before it appears.");
    } catch {
      setError("Check all required fields, languages, specialties, and agreements.");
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

      {/* Volunteer Sign-In / Demo Desk Switcher */}
      <div className="card space-y-3 border-[var(--hairline)] bg-raised p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Open volunteer desk</h2>
          <span className="pill">{t("connect_v2.demo_badge")}</span>
        </div>
        <div className="flex flex-wrap gap-2">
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
            placeholder="Paste volunteer token (issued at registration)"
            className="field flex-1"
          />
          <button type="submit" className="btn btn-primary">
            Open desk
          </button>
          {token && (
            <button type="button" className="btn btn-ghost" onClick={() => saveToken("")}>
              Sign out
            </button>
          )}
        </form>
        {issuedToken && (
          <p className="text-xs text-muted">
            Your new token: <code>{issuedToken}</code>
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
