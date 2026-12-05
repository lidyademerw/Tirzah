import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useTirzah } from "./App";
import {
  connectReport,
  createConnectContactRequest,
  createConnectConversation,
  createSeekerAuthSession,
  listConnectVolunteers,
  matchConnectVolunteers,
  quickExit,
  revealConnectContact,
  solvePowChallenge,
  useSeekerResumeCode,
} from "./api";
import { Select } from "./components/Fields";
import PageHeader from "./components/PageHeader";

const NEEDS = [
  "emotional_support",
  "legal_information",
  "online_abuse",
  "accompaniment",
  "helping_someone",
];
const LANGUAGES = [
  { code: "am", label: "አማርኛ / Amharic" },
  { code: "om", label: "Afaan Oromoo" },
  { code: "en", label: "English" },
];
const CHANNELS = ["in_app_chat", "phone", "telegram", "sms"];
const ROLE_LABELS = {
  counsellor: "Counsellor",
  peer_supporter: "Peer supporter",
  legal_aid: "Legal-aid volunteer",
  community_idir: "Community / Idir supporter",
};
const AVAILABILITY_LABELS = {
  available: "Available now",
  limited: "Limited hours",
  offline: "Offline",
};

export default function ConnectPage() {
  const { t, view, lang } = useTirzah();
  const navigate = useNavigate();

  const [need, setNeed] = useState("emotional_support");
  const [prefLang, setPrefLang] = useState(lang === "om" || lang === "am" ? lang : "en");
  const [channel, setChannel] = useState("in_app_chat");
  const [forMinor, setForMinor] = useState(false);
  const [nickname, setNickname] = useState("");
  const [showResume, setShowResume] = useState(false);
  const [resumeCodeInput, setResumeCodeInput] = useState("");
  const [resumedChats, setResumedChats] = useState([]);

  const [volunteers, setVolunteers] = useState([]);
  const [matchedMode, setMatchedMode] = useState(false);
  const [loading, setLoading] = useState(true);
  const [safeguardingNotice, setSafeguardingNotice] = useState("");
  const [limitations, setLimitations] = useState("");
  const [error, setError] = useState("");

  // Consent + contact reveal state (<= 4 taps from landing to reveal)
  const [consentTarget, setConsentTarget] = useState(null);
  const [sharedFields, setSharedFields] = useState(["need", "language"]);
  const [note, setNote] = useState("");
  const [consentChecked, setConsentChecked] = useState(true);
  const [pendingRequest, setPendingRequest] = useState(null);
  const [revealedContact, setRevealedContact] = useState(null);
  const [copiedValue, setCopiedValue] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let gone = false;
    setLoading(true);
    setError("");
    listConnectVolunteers({ for_minor: forMinor })
      .then((data) => {
        if (gone) return;
        setVolunteers(data.volunteers || []);
        setSafeguardingNotice(data.safeguarding_notice || "");
        setLimitations(data.limitations || t("connect_v2.limitations"));
        setMatchedMode(false);
      })
      .catch(() => {
        if (!gone) setError(t("connect.load_error"));
      })
      .finally(() => {
        if (!gone) setLoading(false);
      });
    return () => {
      gone = true;
    };
  }, [forMinor, t]);

  async function onMatchMe() {
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const data = await matchConnectVolunteers({
        need,
        language: prefLang,
        channel,
        for_minor: forMinor,
      });
      setVolunteers(data.matches || []);
      setSafeguardingNotice(data.safeguarding_notice || "");
      setMatchedMode(true);
    } catch {
      setError(t("connect.load_error"));
    } finally {
      setLoading(false);
    }
  }

  async function onBrowseAll() {
    setLoading(true);
    setError("");
    try {
      const data = await listConnectVolunteers({ for_minor: forMinor });
      setVolunteers(data.volunteers || []);
      setSafeguardingNotice(data.safeguarding_notice || "");
      setMatchedMode(false);
    } catch {
      setError(t("connect.load_error"));
    } finally {
      setLoading(false);
    }
  }

  function toggleShareField(field) {
    setSharedFields((prev) =>
      prev.includes(field) ? prev.filter((item) => item !== field) : [...prev, field],
    );
  }

  async function ensureSeekerToken() {
    let tok = sessionStorage.getItem("tirzah_seeker_token") || "";
    if (!tok) {
      const created = await createSeekerAuthSession(nickname);
      if (created?.seeker_token) {
        sessionStorage.setItem("tirzah_seeker_token", created.seeker_token);
        tok = created.seeker_token;
      }
    }
    return tok;
  }

  async function onSubmitResumeCode(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await useSeekerResumeCode(resumeCodeInput, nickname);
      if (res?.seeker_token) {
        sessionStorage.setItem("tirzah_seeker_token", res.seeker_token);
      }
      setResumedChats(res.conversations || []);
      setShowResume(false);
      setResumeCodeInput("");
      setNotice(`Resumed ${(res.conversations || []).length} conversation(s) on this device.`);
    } catch {
      setError("Unable to resume chat with that code. Check the 4 words or wait if locked after 5 failures.");
    }
  }

  async function onSubmitConsentRequest(event) {
    event.preventDefault();
    if (!consentTarget || !consentChecked) return;
    setError("");
    setNotice("");
    try {
      await ensureSeekerToken();
      const req = await createConnectContactRequest({
        session_id: view?.session_id || null,
        volunteer_id: consentTarget.id,
        need,
        preferred_language: prefLang,
        preferred_channel: channel,
        shared_fields: sharedFields,
        note: forMinor ? "" : note,
        for_minor: forMinor,
        confirmed: true,
      });
      setConsentTarget(null);
      if (req.status === "revealed") {
        const revealed = await revealConnectContact(req.id, view?.session_id || "");
        setRevealedContact(revealed);
        setPendingRequest(null);
      } else {
        setPendingRequest(req);
        setRevealedContact(null);
      }
    } catch (err) {
      setError(err?.status === 409 ? "For under-18 sessions, only safeguarding-trained volunteers can be contacted." : "Could not send request.");
    }
  }

  async function onCheckPendingReveal() {
    if (!pendingRequest?.id) return;
    setError("");
    try {
      const revealed = await revealConnectContact(pendingRequest.id, view?.session_id || "");
      setRevealedContact(revealed);
      setPendingRequest(null);
    } catch {
      setNotice("Still waiting for the volunteer to accept your request on their desk.");
    }
  }

  async function onStartChat(volunteer) {
    setError("");
    try {
      await ensureSeekerToken();
      const pow = await solvePowChallenge();
      const conv = await createConnectConversation({
        session_id: view?.session_id || null,
        volunteer_id: volunteer.id,
        seeker_alias: nickname || "Seeker",
        for_minor: forMinor,
        ...pow,
      });
      navigate(`/connect/chat/${conv.id}`);
    } catch {
      setError("Unable to open a chat with this volunteer right now.");
    }
  }

  async function onReportVolunteer(volunteerId) {
    if (!view?.session_id) return;
    await connectReport({
      session_id: view.session_id,
      volunteer_id: volunteerId,
      reason: "safety",
    });
    setNotice("Report noted without storing personal details.");
  }

  function copyText(value) {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(value).catch(() => {});
    }
    setCopiedValue(value);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader t={t} title={t("connect_v2.headline")} subtitle={t("connect_v2.subhead")} />
        <button
          type="button"
          className="btn btn-exit shrink-0"
          onClick={() => quickExit(view?.session_id)}
        >
          {t("connect_v2.quick_exit")}
        </button>
      </div>

      {/* Honesty, Demo Data, Limitations & Role Links */}
      <div className="card space-y-2 border-[var(--hairline)] bg-raised p-4 text-xs text-muted">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="pill font-semibold text-ink">{t("connect_v2.demo_badge")}</span>
            <span className="font-semibold text-ink">
              No account needed. We don&apos;t ask for your name, phone or email.
            </span>
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              className="text-link font-medium underline"
              onClick={() => setShowResume((v) => !v)}
            >
              Resume a saved chat
            </button>
            <Link to="/connect/volunteer" className="text-link font-medium underline">
              {t("connect_v2.volunteer_portal")}
            </Link>
            <Link to="/connect/admin" className="text-link font-medium underline">
              {t("connect_v2.admin_portal")}
            </Link>
          </div>
        </div>
        <p>{limitations || t("connect_v2.limitations")}</p>
        <p>Quick exit leaves immediately; it cannot erase browser history, notifications, or Telegram records.</p>
      </div>

      {showResume && (
        <form onSubmit={onSubmitResumeCode} className="card space-y-3 border-[var(--accent)] bg-raised p-4">
          <h2 className="text-sm font-semibold text-ink">Resume chat with your 4-word code</h2>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              aria-label="4-word resume code"
              required
              value={resumeCodeInput}
              onChange={(e) => setResumeCodeInput(e.target.value)}
              placeholder="Example: cedar-river-olive-dawn"
              className="field flex-1"
            />
            <button type="submit" className="btn btn-primary">
              Resume chat
            </button>
          </div>
        </form>
      )}

      {resumedChats.length > 0 && (
        <div className="card space-y-2 border-[var(--accent)] bg-raised p-4">
          <h2 className="text-sm font-semibold text-ink">Your resumed chats</h2>
          <div className="flex flex-wrap gap-2">
            {resumedChats.map((c) => (
              <Link key={c.id} to={`/connect/chat/${c.id}`} className="btn btn-primary text-xs">
                Open chat with {c.volunteer_alias} ({c.status})
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Tap 1 & 2: Seeker Matching Controls */}
      <div className="card space-y-4 border-[var(--hairline)] bg-raised p-5 sm:p-6">
        <div className="grid gap-4 sm:grid-cols-3">
          <Select
            id="connect-need"
            label={t("connect_v2.need_label")}
            value={need}
            onChange={(e) => setNeed(e.target.value)}
          >
            {NEEDS.map((code) => (
              <option key={code} value={code}>
                {t(`connect_v2.need.${code}`)}
              </option>
            ))}
          </Select>

          <Select
            id="connect-language"
            label={t("connect_v2.lang_label")}
            value={prefLang}
            onChange={(e) => setPrefLang(e.target.value)}
          >
            {LANGUAGES.map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </Select>

          <Select
            id="connect-channel"
            label={t("connect_v2.channel_label")}
            value={channel}
            onChange={(e) => setChannel(e.target.value)}
          >
            {CHANNELS.map((ch) => (
              <option key={ch} value={ch}>
                {t(`connect_v2.channel.${ch}`)}
              </option>
            ))}
          </Select>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm">
            <span className="font-medium text-ink">Optional nickname (shown only as your chat alias)</span>
            <input
              type="text"
              maxLength={40}
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="Optional alias (leave blank for Seeker)"
              className="field mt-1 w-full"
            />
          </label>
          <label className="flex items-start gap-2.5 pt-6 text-sm text-ink">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 accent-[var(--accent)]"
              checked={forMinor}
              onChange={(e) => {
                setForMinor(e.target.checked);
                setConsentTarget(null);
                setRevealedContact(null);
                setPendingRequest(null);
              }}
            />
            <span>{t("connect_v2.for_minor")}</span>
          </label>
        </div>

        {safeguardingNotice && (
          <p role="status" className="banner text-sm">
            {safeguardingNotice}
          </p>
        )}

        <div className="flex flex-wrap gap-3">
          <button type="button" className="btn btn-primary" onClick={onMatchMe} disabled={loading}>
            {t("connect_v2.match_me")}
          </button>
          <button type="button" className="btn btn-ghost" onClick={onBrowseAll} disabled={loading}>
            {t("connect_v2.browse_all")}
          </button>
        </div>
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

      {/* Consent Screen (Tap 3 -> Tap 4) */}
      {consentTarget && (
        <form
          onSubmit={onSubmitConsentRequest}
          className="card space-y-4 border-2 border-[var(--accent)] bg-raised p-5"
        >
          <h2 className="text-lg font-semibold text-ink">{t("connect_v2.consent_title")}</h2>
          <p className="text-sm text-muted">{t("connect_v2.consent_body")}</p>
          <p className="text-sm font-medium text-ink">{consentTarget.alias}</p>

          <div className="flex flex-wrap gap-4 text-sm">
            {[
              ["need", "Selected need"],
              ["language", "Preferred language"],
              ["for_minor", "Under-18 safeguarding flag"],
            ].map(([fieldKey, label]) => (
              <label key={fieldKey} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={sharedFields.includes(fieldKey)}
                  onChange={() => toggleShareField(fieldKey)}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>

          {!forMinor && (
            <label className="block text-sm">
              <span className="font-medium text-ink">Optional short note (no phone/address needed)</span>
              <input
                type="text"
                maxLength={200}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Example: Prefer evening contact"
                className="field mt-1 w-full"
              />
            </label>
          )}

          <label className="flex items-start gap-2.5 text-sm font-medium text-ink">
            <input
              type="checkbox"
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
              required
            />
            <span>I consent to reveal only the selected fields and request this volunteer&apos;s shareable contact.</span>
          </label>

          <div className="flex flex-wrap gap-3">
            <button type="submit" className="btn btn-primary" disabled={!consentChecked}>
              {t("connect_v2.consent_confirm")}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => setConsentTarget(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {/* Pending Acceptance Card */}
      {pendingRequest && (
        <div className="card space-y-3 border-[var(--accent)] bg-raised p-5">
          <h2 className="text-base font-semibold text-ink">
            Request sent to {pendingRequest.volunteer_alias}
          </h2>
          <p className="text-sm text-muted">
            Status: <strong>{pendingRequest.status}</strong>. This volunteer reviews requests before sharing contact details.
          </p>
          <p className="text-xs text-muted">{pendingRequest.safety_note}</p>
          <button type="button" className="btn btn-primary" onClick={onCheckPendingReveal}>
            Check if accepted
          </button>
        </div>
      )}

      {/* Contact Reveal Screen */}
      {revealedContact && (
        <div
          role="region"
          aria-label="Revealed contact details"
          className="card space-y-3 border-2 border-[var(--accent)] bg-raised p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold text-ink">{revealedContact.volunteer_alias}</h2>
            {revealedContact.fictional && <span className="pill">{t("connect_v2.demo_badge")}</span>}
          </div>
          <p className="banner text-sm font-medium text-ink">{revealedContact.safety_note}</p>
          <div className="space-y-2">
            {(revealedContact.contacts || []).map((item) => (
              <div
                key={item.channel}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line/25 bg-surface px-3 py-2"
              >
                <div>
                  <span className="text-xs uppercase tracking-wide text-muted">{item.channel}</span>
                  <p className="font-mono text-sm font-semibold text-ink">{item.value}</p>
                </div>
                <div className="flex gap-2">
                  {(item.channel === "phone" || item.channel === "sms") && (
                    <a
                      href={`tel:${item.value.replace(/[^+\d]/g, "")}`}
                      className="btn btn-primary text-xs"
                    >
                      Call
                    </a>
                  )}
                  <button
                    type="button"
                    className="btn btn-ghost text-xs"
                    onClick={() => copyText(item.value)}
                  >
                    {copiedValue === item.value ? "Copied" : "Copy"}
                  </button>
                </div>
              </div>
            ))}
          </div>
          <p className="text-xs text-muted">{revealedContact.limitations}</p>
        </div>
      )}

      {/* Volunteer Matches / Directory Grid */}
      <div className="space-y-3">
        <p className="text-sm font-medium text-muted">
          {matchedMode
            ? `Showing ${volunteers.length} best-fit volunteers for your choice`
            : `Showing ${volunteers.length} approved, available volunteers`}
        </p>

        {!loading && volunteers.length === 0 ? (
          <div className="card space-y-2 p-5">
            <h3 className="font-semibold text-ink">No matching approved volunteers are available right now</h3>
            <p className="text-sm text-muted">
              Try changing your channel or language, or call Ethiopian Emergency Police (991) for urgent human support.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {volunteers.map((vol) => (
              <article key={vol.id} className="card flex flex-col justify-between gap-4 border-[var(--hairline)] bg-raised p-5">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h3 className="text-base font-semibold text-ink">{vol.alias}</h3>
                      <p className="text-xs text-muted">
                        {ROLE_LABELS[vol.role] || vol.role} · {AVAILABILITY_LABELS[vol.availability] || vol.availability}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {vol.verified && (
                        <span className="pill bg-[var(--accent-soft)] text-xs font-semibold text-ink">
                          {t("connect_v2.verified_badge")}
                        </span>
                      )}
                      {vol.safeguarding_trained && (
                        <span className="pill text-xs">Safeguarding trained</span>
                      )}
                    </div>
                  </div>

                  <p className="text-sm text-ink">{vol.bio}</p>

                  <div className="space-y-1 text-xs text-muted">
                    <p>
                      <strong>Languages:</strong> {(vol.languages || []).join(", ")}
                    </p>
                    <p>
                      <strong>Specialties:</strong>{" "}
                      {(vol.specialties || []).map((s) => t(`connect_v2.need.${s}`)).join(", ")}
                    </p>
                    <p>
                      <strong>{t("connect_v2.last_verified")}:</strong>{" "}
                      {vol.last_verified_at ? vol.last_verified_at.slice(0, 10) : "Pending"}
                    </p>
                  </div>
                </div>

                <div className="space-y-2 border-t border-line/15 pt-3">
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="btn btn-primary text-sm"
                      onClick={() => {
                        setConsentTarget(vol);
                        setRevealedContact(null);
                        setPendingRequest(null);
                      }}
                    >
                      {t("connect_v2.request_contact")}
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost text-sm"
                      onClick={() => onStartChat(vol)}
                    >
                      {t("connect_v2.start_chat")}
                    </button>
                    <button
                      type="button"
                      className="text-btn ml-auto text-xs text-muted underline"
                      onClick={() => onReportVolunteer(vol.id)}
                    >
                      Report
                    </button>
                  </div>
                  {vol.demo_label && <p className="text-[11px] text-muted">{vol.demo_label}</p>}
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
