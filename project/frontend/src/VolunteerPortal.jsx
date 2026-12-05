import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  roleApply,
  roleLogin,
  roleDemoEnter,
  roleVolunteerAvailability,
  roleVolunteerDecide,
  roleVolunteerStatus,
} from "./api";
import PageHeader from "./components/PageHeader";
import { saveRole } from "./roleSession";

const LANGUAGES = ["am", "en", "ti", "om"];
const AVAILABILITY = ["weekdays", "evenings", "limited", "unavailable"];
const APPLICATION_STEPS = ["details", "account", "readiness"];
const SECTIONS = ["overview", "requests", "profile", "availability", "guidelines"];

function validContact(kind, value) {
  const cleaned = value.trim();
  if (kind === "email") return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleaned) && cleaned.length <= 120;
  if (kind === "phone") {
    const digits = cleaned.replace(/\D/g, "");
    return /^\+?[0-9][0-9\s().-]{5,24}$/.test(cleaned) && digits.length >= 7 && digits.length <= 15;
  }
  return false;
}

function applicationStatus(home) {
  if (home?.dashboard && home.application_status === "approved") return "approved";
  if (home?.account?.status === "suspended" || home?.application_status === "suspended") return "suspended";
  return home?.application_status || home?.account?.status || "unknown";
}

function statusCopy(status) {
  switch (status) {
    case "pending":
      return "vol.status_pending";
    case "approved":
      return "vol.status_approved";
    case "rejected":
      return "vol.status_rejected";
    case "suspended":
      return "vol.status_suspended";
    default:
      return "vol.status_unknown";
  }
}

export function VolunteerWelcome({ t }) {
  const navigate = useNavigate();
  const [notice, setNotice] = useState("");
  const [loadingDemo, setLoadingDemo] = useState(false);

  async function enterDemo() {
    setNotice("");
    setLoadingDemo(true);
    try {
      const body = await roleDemoEnter("volunteer");
      saveRole(body.token, body.role);
      navigate("/volunteer");
    } catch {
      setNotice(t("enter.closed"));
    } finally {
      setLoadingDemo(false);
    }
  }

  return (
    <div className="volunteer-welcome space-y-6">
      <PageHeader t={t} title={t("vol.title")} subtitle={t("vol.welcome_body")} />
      <div className="volunteer-notice" role="note">
        <p>{t("vol.demo_warning")}</p>
        <p>{t("vol.application_limits")}</p>
      </div>
      <section className="volunteer-welcome-actions">
        <div className="volunteer-surface">
          <h2>{t("vol.apply_heading")}</h2>
          <p>{t("vol.apply_lead")}</p>
          <Link to="/volunteer/apply" className="btn btn-primary">{t("enter.apply")}</Link>
        </div>
        <div className="volunteer-surface">
          <h2>{t("vol.sign_in_heading")}</h2>
          <p>{t("vol.sign_in_body")}</p>
          <Link to="/volunteer/sign-in" className="btn btn-ghost">{t("enter.sign_in")}</Link>
          <details className="volunteer-application-disclosure">
            <summary>{t("vol.demo_entry_heading")}</summary>
            <button type="button" className="btn btn-ghost" onClick={enterDemo} disabled={loadingDemo}>
              {loadingDemo ? t("vol.loading") : t("vol.demo_continue")}
            </button>
          </details>
        </div>
      </section>
      {notice && <p className="volunteer-inline-error" role="alert">{notice}</p>}
    </div>
  );
}

export function VolunteerSignIn({ t }) {
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setNotice("");
    setSubmitting(true);
    try {
      const body = await roleLogin(identifier.trim(), password);
      if (body.role !== "volunteer" || !body.token) {
        setNotice(t("vol.volunteer_sign_in_only"));
        return;
      }
      saveRole(body.token, body.role);
      navigate("/volunteer", { replace: true });
    } catch (error) {
      const messageKey = error?.status === 401
        ? "vol.sign_in_invalid"
        : error?.status === 403
          ? "vol.sign_in_forbidden"
          : "enter.closed";
      setNotice(t(messageKey));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-6">
      <PageHeader t={t} title={t("vol.sign_in_heading")} subtitle={t("vol.sign_in_body")} />
      <form className="volunteer-surface space-y-4" onSubmit={submit}>
        <label className="block text-sm" htmlFor="volunteer-handle">
          {t("vol.sign_in_identifier")}
          <input
            id="volunteer-handle"
            className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
            autoComplete="username"
            autoCapitalize="none"
            maxLength={160}
            required
            value={identifier}
            onChange={(event) => setIdentifier(event.target.value)}
          />
          <span className="mt-1 block text-muted">{t("vol.sign_in_identifier_help")}</span>
        </label>
        <div className="block text-sm">
          <label htmlFor="volunteer-password">{t("enter.password")}</label>
          <div className="mt-1 flex items-center gap-2">
            <input
              id="volunteer-password"
              type={showPassword ? "text" : "password"}
              className="min-w-0 flex-1 rounded-lg border border-line/40 bg-surface px-3 py-2"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <button
              type="button"
              className="btn btn-ghost shrink-0"
              aria-pressed={showPassword}
              onClick={() => setShowPassword((visible) => !visible)}
            >
              {t(showPassword ? "vol.password_hide" : "vol.password_show")}
            </button>
          </div>
        </div>
        {notice && <p className="volunteer-inline-error" role="alert">{notice}</p>}
        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? t("ux.chat.loading") : t("enter.sign_in")}
        </button>
      </form>
      <p className="text-sm text-muted">
        {t("vol.no_account")} <Link to="/volunteer/apply">{t("enter.apply")}</Link>
      </p>
    </div>
  );
}

export function VolunteerApplication({ t }) {
  const [form, setForm] = useState({
    handle: "",
    display_name: "",
    password: "",
    summary: "",
    languages: ["am"],
    availability: "limited",
    category: "general_support",
    contact_kind: "email",
    contact_value: "",
    reference_name: "",
    reference_contact_kind: "email",
    reference_contact_value: "",
    reference_permission: false,
  });
  const [showPassword, setShowPassword] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submittedStatus, setSubmittedStatus] = useState("");
  const [notice, setNotice] = useState("");
  const [step, setStep] = useState(0);
  const stepHeading = useRef(null);
  const hasReference = Boolean(form.reference_name.trim() || form.reference_contact_value.trim());

  useEffect(() => {
    if (step > 0) stepHeading.current?.focus();
  }, [step]);

  function update(key, value) {
    setNotice("");
    setForm((current) => ({ ...current, [key]: value }));
  }

  function toggleLanguage(code) {
    setNotice("");
    setForm((current) => ({
      ...current,
      languages: current.languages.includes(code)
        ? current.languages.filter((item) => item !== code)
        : [...current.languages, code],
    }));
  }

  function validateStep() {
    setNotice("");
    if (step === 0) {
      if (form.display_name.trim().length < 2) {
        setNotice(t("vol.name_invalid"));
        return false;
      }
      if (!validContact(form.contact_kind, form.contact_value)) {
        setNotice(t("vol.contact_invalid"));
        return false;
      }
      if (!form.languages.length) {
        setNotice(t("vol.language_required"));
        return false;
      }
    }
    if (step === 1) {
      const handle = form.handle.trim().toLowerCase();
      if (!/^[a-z][a-z0-9.]{2,32}$/.test(handle) || handle.startsWith("demo.")) {
        setNotice(t("vol.handle_invalid"));
        return false;
      }
      if (form.password.length < 8) {
        setNotice(t("vol.password_short"));
        return false;
      }
    }
    if (step === 2) {
      if (form.summary.trim().length < 8) {
        setNotice(t("vol.summary_invalid"));
        return false;
      }
      if (hasReference && (!form.reference_name.trim() || !validContact(form.reference_contact_kind, form.reference_contact_value))) {
        setNotice(t("vol.reference_incomplete"));
        return false;
      }
      if (hasReference && !form.reference_permission) {
        setNotice(t("vol.reference_permission_required"));
        return false;
      }
      if (!agreed) {
        setNotice(t("vol.consent_required"));
        return false;
      }
    }
    return true;
  }

  function continueApplication() {
    if (validateStep()) setStep((current) => current + 1);
  }

  async function submit(event) {
    event.preventDefault();
    if (step < APPLICATION_STEPS.length - 1) {
      continueApplication();
      return;
    }
    if (!validateStep()) return;
    setSubmitting(true);
    try {
      const result = await roleApply({ ...form, conduct_agreed: agreed });
      if (
        result.role !== "volunteer" ||
        !result.token ||
        !["pending", "approved", "rejected", "suspended"].includes(result.status)
      ) {
        throw new Error("Unexpected volunteer application response");
      }
      saveRole(result.token, result.role);
      setSubmittedStatus(result.status);
    } catch (error) {
      setNotice(error?.status === 422 ? t("vol.application_submit_error") : t("enter.closed"));
    } finally {
      setSubmitting(false);
    }
  }

  if (submittedStatus) {
    const pending = submittedStatus === "pending";
    return (
      <div className="mx-auto max-w-2xl space-y-6">
        <PageHeader
          t={t}
          title={t("vol.application_submitted")}
          subtitle={t(submittedStatus === "pending" ? "vol.application_next" : statusCopy(submittedStatus))}
        />
        <div className="volunteer-status-panel" role="status">
          <span className="volunteer-status-badge">{t(`vol.status_label_${submittedStatus}`) || t("vol.status_label_unknown")}</span>
          <p>{t(statusCopy(submittedStatus))}</p>
          {pending && <p>{t("vol.application_sign_in_next")}</p>}
        </div>
        <div className="flex flex-wrap gap-3">
          <Link to="/volunteer" className="btn btn-primary">{t("vol.view_status")}</Link>
        </div>
      </div>
    );
  }

  const currentStep = APPLICATION_STEPS[step];

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/volunteer" className="text-sm text-muted hover:underline">{t("vol.back_to_portal")}</Link>
        <p className="text-sm text-muted">
          {t("vol.already_applied")} <Link to="/volunteer/sign-in">{t("enter.sign_in")}</Link>
        </p>
      </div>
      <PageHeader t={t} title={t("enter.apply")} subtitle={t("vol.apply_intro")} />
      <div className="volunteer-notice" role="note">
        <details className="volunteer-application-disclosure">
          <summary>{t("vol.application_privacy_summary")}</summary>
          <div className="space-y-2">
            <p>{t("vol.application_limits")}</p>
            <p>{t("vol.contact_gap")}</p>
            <p>{t("vol.category_references_gap")}</p>
            <p>{t("vol.consent_gap")}</p>
          </div>
        </details>
      </div>

      <div className="volunteer-application-progress">
        <div>
          <span>{t("vol.step_label")} {step + 1}/{APPLICATION_STEPS.length}</span>
          <strong>{t(`vol.step_${currentStep}`)}</strong>
        </div>
        <div
          className="volunteer-progress"
          role="progressbar"
          aria-label={t("vol.application_progress")}
          aria-valuemin={1}
          aria-valuemax={APPLICATION_STEPS.length}
          aria-valuenow={step + 1}
          aria-valuetext={`${t("vol.step_label")} ${step + 1}/${APPLICATION_STEPS.length}`}
        >
          <span style={{ width: `${((step + 1) / APPLICATION_STEPS.length) * 100}%` }} />
        </div>
      </div>

      <form className="volunteer-surface space-y-5" onSubmit={submit} noValidate>
        <section aria-labelledby="volunteer-step-heading" className="space-y-5">
          <div>
            <h2 id="volunteer-step-heading" ref={stepHeading} tabIndex={-1} className="volunteer-step-heading">
              {t(`vol.step_${currentStep}`)}
            </h2>
          </div>

          {step === 0 && (
            <div className="space-y-5">
              <label className="block text-sm" htmlFor="volunteer-name">
                {t("vol.full_name")}
                <input
                  id="volunteer-name"
                  className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                  autoComplete="name"
                  maxLength={160}
                  required
                  value={form.display_name}
                  onChange={(event) => update("display_name", event.target.value)}
                />
              </label>

              <fieldset className="space-y-3">
                <legend className="mb-2 text-sm font-medium text-ink">{t("vol.primary_contact")}</legend>
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="block text-sm" htmlFor="volunteer-contact-method">
                    {t("vol.contact_method")}
                    <select
                      id="volunteer-contact-method"
                      className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                      value={form.contact_kind}
                      onChange={(event) => update("contact_kind", event.target.value)}
                    >
                      <option value="email">{t("vol.contact_email")}</option>
                      <option value="phone">{t("vol.contact_phone")}</option>
                    </select>
                  </label>
                  <label className="block text-sm" htmlFor="volunteer-contact-value">
                    {t("vol.contact_value")}
                    <input
                      id="volunteer-contact-value"
                      type={form.contact_kind === "email" ? "email" : "tel"}
                      className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                      autoComplete={form.contact_kind === "email" ? "email" : "tel"}
                      maxLength={120}
                      required
                      value={form.contact_value}
                      onChange={(event) => update("contact_value", event.target.value)}
                    />
                  </label>
                </div>
              </fieldset>
              <p className="volunteer-field-help">{t("vol.contact_gap")}</p>

              <label className="block text-sm" htmlFor="volunteer-category">
                {t("vol.category_label")}
                <select
                  id="volunteer-category"
                  className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                  value={form.category}
                  onChange={(event) => update("category", event.target.value)}
                >
                  {["general_support", "digital_safety", "community_outreach"].map((category) => (
                    <option key={category} value={category}>{t(`vol.category.${category}`)}</option>
                  ))}
                </select>
              </label>

              <fieldset className="space-y-2">
                <legend className="text-sm font-medium text-ink">{t("vol.languages_label")}</legend>
                <div className="volunteer-language-options">
                  {LANGUAGES.map((code) => (
                    <label key={code} className="volunteer-check-option">
                      <input
                        type="checkbox"
                        checked={form.languages.includes(code)}
                        onChange={() => toggleLanguage(code)}
                      />
                      <span>{t(`lang.${code}`)}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-5">
              <label className="block text-sm" htmlFor="volunteer-new-handle">
                {t("enter.handle")}
                <input
                  id="volunteer-new-handle"
                  className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                  autoComplete="username"
                  autoCapitalize="none"
                  maxLength={40}
                  required
                  value={form.handle}
                  onChange={(event) => update("handle", event.target.value.toLowerCase())}
                  aria-describedby="volunteer-handle-help"
                />
                <span id="volunteer-handle-help" className="volunteer-field-help">{t("vol.handle_help")}</span>
              </label>
              <div className="block text-sm">
                <label htmlFor="volunteer-new-password">{t("enter.password")}</label>
                <div className="mt-1 flex items-center gap-2">
                  <input
                    id="volunteer-new-password"
                    type={showPassword ? "text" : "password"}
                    className="min-w-0 flex-1 rounded-lg border border-line/40 bg-surface px-3 py-2"
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={80}
                    required
                    value={form.password}
                    onChange={(event) => update("password", event.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-ghost shrink-0"
                    aria-pressed={showPassword}
                    onClick={() => setShowPassword((visible) => !visible)}
                  >
                    {t(showPassword ? "vol.password_hide" : "vol.password_show")}
                  </button>
                </div>
              </div>
              <label className="block text-sm" htmlFor="volunteer-availability">
                {t("connect.availability")}
                <select
                  id="volunteer-availability"
                  className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                  value={form.availability}
                  onChange={(event) => update("availability", event.target.value)}
                >
                  {AVAILABILITY.map((code) => (
                    <option key={code} value={code}>{t(`connect.availability.${code}`)}</option>
                  ))}
                </select>
              </label>
              <p className="volunteer-field-help">{t("vol.availability_gap")}</p>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-5">
              <label className="block text-sm" htmlFor="volunteer-summary">
                {t("vol.experience_motivation")}
                <textarea
                  id="volunteer-summary"
                  className="mt-1 min-h-32 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                  maxLength={400}
                  required
                  value={form.summary}
                  onChange={(event) => update("summary", event.target.value)}
                />
                <span className="volunteer-field-help">{t("vol.summary_help")}</span>
              </label>

              <details className="volunteer-application-disclosure">
                <summary>{t("vol.references_heading")}</summary>
                <p>{t("vol.references_optional")}</p>
                <div className="mt-3 grid gap-4 sm:grid-cols-2">
                  <label className="block text-sm" htmlFor="volunteer-reference-name">
                    {t("vol.reference_name")}
                    <input
                      id="volunteer-reference-name"
                      className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                      maxLength={160}
                      value={form.reference_name}
                      onChange={(event) => update("reference_name", event.target.value)}
                    />
                  </label>
                  <label className="block text-sm" htmlFor="volunteer-reference-method">
                    {t("vol.reference_contact_method")}
                    <select
                      id="volunteer-reference-method"
                      className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                      value={form.reference_contact_kind}
                      onChange={(event) => update("reference_contact_kind", event.target.value)}
                    >
                      <option value="email">{t("vol.contact_email")}</option>
                      <option value="phone">{t("vol.contact_phone")}</option>
                    </select>
                  </label>
                  <label className="block text-sm sm:col-span-2" htmlFor="volunteer-reference-contact">
                    {t("vol.reference_contact_value")}
                    <input
                      id="volunteer-reference-contact"
                      type={form.reference_contact_kind === "email" ? "email" : "tel"}
                      className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                      autoComplete="off"
                      maxLength={120}
                      value={form.reference_contact_value}
                      onChange={(event) => update("reference_contact_value", event.target.value)}
                    />
                  </label>
                </div>
                <label className="volunteer-check-option mt-3">
                  <input
                    type="checkbox"
                    checked={form.reference_permission}
                    onChange={(event) => update("reference_permission", event.target.checked)}
                  />
                  <span>{t("vol.reference_permission")}</span>
                </label>
              </details>

              <section className="volunteer-guideline-summary" aria-labelledby="volunteer-code-heading">
                <h3 id="volunteer-code-heading">{t("vol.code_heading")}</h3>
                <p>{t("vol.code_body")}</p>
                <p>{t("vol.boundaries_body")}</p>
                <label className="volunteer-check-option mt-3">
                  <input
                    type="checkbox"
                    required
                    checked={agreed}
                    onChange={(event) => setAgreed(event.target.checked)}
                  />
                  <span>{t("vol.consent_checkbox")}</span>
                </label>
              </section>
            </div>
          )}
        </section>

        {notice && <p className="volunteer-inline-error" role="alert">{notice}</p>}
        <div className="flex flex-wrap justify-between gap-3 border-t border-line/20 pt-4">
          {step > 0 ? (
            <button type="button" className="btn btn-ghost" onClick={() => { setNotice(""); setStep((current) => current - 1); }}>
              {t("vol.back")}
            </button>
          ) : <span />}
          {step < APPLICATION_STEPS.length - 1 ? (
            <button type="button" className="btn btn-primary" onClick={continueApplication}>
              {t("vol.continue")}
            </button>
          ) : (
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? t("ux.chat.loading") : t("vol.submit_application")}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

export function VolunteerHome({ t, token }) {
  const [home, setHome] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeSection, setActiveSection] = useState("overview");
  const [busyRequest, setBusyRequest] = useState("");
  const [savingAvailability, setSavingAvailability] = useState(false);
  const [notice, setNotice] = useState("");

  async function load({ quiet = false } = {}) {
    if (!quiet) setError("");
    try {
      setHome(await roleVolunteerStatus(token));
    } catch {
      if (!quiet) setError(t("vol.load_error"));
    } finally {
      if (!quiet) setLoading(false);
    }
  }

  useEffect(() => {
    setLoading(true);
    load();
    const interval = window.setInterval(() => load({ quiet: true }), 30000);
    return () => window.clearInterval(interval);
  }, [token]);

  const requests = home?.requests || [];
  const pendingCount = requests.filter((request) => request.status === "pending").length;
  const acceptedCount = requests.filter((request) => request.status === "accepted").length;
  const isApproved = Boolean(
    home?.dashboard &&
    home?.account?.role === "volunteer" &&
    home?.account?.status === "active" &&
    home?.application_status === "approved" &&
    home?.verification?.identity === "verified" &&
    home?.verification?.safeguarding === "verified",
  );
  const status = applicationStatus(home);

  const profileChecklist = useMemo(() => {
    const fields = [
      Boolean(home?.account?.display_name),
      Boolean(home?.application_profile?.category),
      Boolean(home?.application_profile?.languages?.length),
      Boolean(home?.application_profile?.experience),
      Boolean(home?.availability),
    ];
    const complete = fields.filter(Boolean).length;
    return { complete, total: fields.length, percent: Math.round((complete / fields.length) * 100) };
  }, [home]);

  async function decide(requestId, accept) {
    setBusyRequest(requestId);
    setNotice("");
    try {
      await roleVolunteerDecide(token, requestId, accept);
      await load();
      setNotice(t(accept ? "vol.request_accepted" : "vol.request_declined"));
    } catch {
      setNotice(t("vol.action_error"));
    } finally {
      setBusyRequest("");
    }
  }

  async function updateAvailability(value) {
    setSavingAvailability(true);
    setNotice("");
    try {
      const result = await roleVolunteerAvailability(token, value);
      setHome((current) => current ? { ...current, availability: result.availability } : current);
      setNotice(t("vol.availability_saved"));
    } catch {
      setNotice(t("vol.action_error"));
    } finally {
      setSavingAvailability(false);
    }
  }

  if (loading && !home) {
    return (
      <div className="volunteer-loading" role="status" aria-label={t("vol.loading")}>
        <span />
        <span />
        <span />
      </div>
    );
  }

  if (!home) {
    return (
      <section className="mx-auto max-w-2xl space-y-4">
        <PageHeader t={t} title={t("vol.title")} />
        <p className="volunteer-inline-error" role="alert">{error || t("vol.load_error")}</p>
        <div className="flex flex-wrap gap-3">
          <button type="button" className="btn btn-primary" onClick={() => { setLoading(true); load(); }}>{t("ux.chat.retry")}</button>
          <Link to="/volunteer/sign-in" className="btn btn-ghost">{t("enter.sign_in")}</Link>
        </div>
      </section>
    );
  }

  if (!isApproved) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <PageHeader t={t} title={home.account?.display_name || t("vol.title")} subtitle={t("vol.status_page_intro")} />
        {error && <p className="volunteer-inline-error" role="alert">{error}</p>}
        {home.account?.fictional && <p className="volunteer-notice">{t("vol.demo_warning")}</p>}
        <section className="volunteer-status-panel" aria-live="polite">
          <p className="volunteer-eyebrow">{t("vol.application_status")}</p>
          <span className="volunteer-status-badge">{t(`vol.status_label_${status}`) || t("vol.status_label_unknown")}</span>
          <p>{t(statusCopy(status))}</p>
          <div className="volunteer-verification-list">
            <p>{t("vol.identity_status")}: {t(`vol.verification_${home.verification?.identity || "unknown"}`)}</p>
            <p>{t("vol.safeguarding_status")}: {t(`vol.verification_${home.verification?.safeguarding || "unknown"}`)}</p>
          </div>
          {home.notifications?.length ? (
            <section className="volunteer-notice" aria-labelledby="volunteer-notification-heading">
              <h2 id="volunteer-notification-heading">{t("vol.notification_title")}</h2>
              {home.notifications.map((item) => (
                <p key={item.id}>
                  {t(item.kind === "application_approved" ? "vol.notification_approved" : "vol.notification_rejected")}
                </p>
              ))}
            </section>
          ) : null}
        </section>
        <p className="text-sm text-muted">{t("vol.status_admin_only")}</p>
        <Link to="/volunteer/sign-in" className="btn btn-ghost">{t("vol.switch_account")}</Link>
      </div>
    );
  }

  return (
    <div className="volunteer-portal">
      <header className="volunteer-hero">
        <div>
          <p className="volunteer-eyebrow">{t("vol.title")}</p>
          <h1>{t("vol.home_welcome")}</h1>
          <p>{t("vol.home_intro")}</p>
        </div>
        <div className="volunteer-hero-status">
          <span className="volunteer-status-badge">{t("vol.status_label_approved")}</span>
          <span>{t("vol.role_label")}: {home.account.display_name}</span>
        </div>
      </header>

      {home.account.fictional && <p className="volunteer-notice">{t("vol.demo_warning")}</p>}
      <div className="volunteer-layout">
        <nav className="volunteer-section-nav" aria-label={t("vol.portal_navigation")}>
          {SECTIONS.map((section) => (
            <button
              key={section}
              type="button"
              aria-current={activeSection === section ? "page" : undefined}
              onClick={() => setActiveSection(section)}
            >
              <span>{t(`vol.section_${section}`)}</span>
              {section === "requests" && pendingCount > 0 && <span className="volunteer-nav-count">{pendingCount}</span>}
            </button>
          ))}
        </nav>

        <main className="volunteer-content">
          {notice && <p role="status" className="volunteer-inline-notice">{notice}</p>}

          {activeSection === "overview" && (
            <section className="space-y-5">
              <div className="volunteer-section-heading">
                <div>
                  <p className="volunteer-eyebrow">{t("vol.section_overview")}</p>
                  <h2>{t("vol.overview_heading")}</h2>
                </div>
              </div>
              <div className="volunteer-overview-grid">
                <article className="volunteer-metric">
                  <span>{t("vol.pending_requests")}</span>
                  <strong>{pendingCount}</strong>
                </article>
                <article className="volunteer-metric">
                  <span>{t("vol.accepted_requests")}</span>
                  <strong>{acceptedCount}</strong>
                </article>
                <article className="volunteer-metric">
                  <span>{t("connect.availability")}</span>
                  <strong>{t(`connect.availability.${home.availability}`)}</strong>
                </article>
              </div>
              <section className="volunteer-surface volunteer-completion" aria-labelledby="volunteer-completion-title">
                <div className="volunteer-completion-heading">
                  <h3 id="volunteer-completion-title">{t("vol.profile_completion")}</h3>
                  <strong>{profileChecklist.complete}/{profileChecklist.total} · {profileChecklist.percent}%</strong>
                </div>
                <div
                  className="volunteer-progress"
                  role="progressbar"
                  aria-label={t("vol.profile_completion")}
                  aria-valuemin={0}
                  aria-valuemax={profileChecklist.total}
                  aria-valuenow={profileChecklist.complete}
                >
                  <span style={{ width: `${profileChecklist.percent}%` }} />
                </div>
                <p className="volunteer-field-help">{t("vol.profile_completion_note")}</p>
              </section>
              <section className="volunteer-surface space-y-3">
                <h3>{t("vol.recent_activity")}</h3>
                {requests.length ? (
                  <ul className="volunteer-activity-list">
                    {requests.slice(0, 4).map((request) => (
                      <li key={request.id}>
                        <span>{t(`connect.support.${request.support_type}`)}</span>
                        <span className="volunteer-status-badge">{t(`connect.${request.status}`)}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-sm text-muted">{t("vol.no_requests")}</p>}
                <p className="volunteer-field-help">{t("vol.activity_limit")}</p>
              </section>
            </section>
          )}

          {activeSection === "requests" && (
            <section className="space-y-4">
              <div className="volunteer-section-heading">
                <div>
                  <p className="volunteer-eyebrow">{t("vol.section_requests")}</p>
                  <h2>{t("vol.requests_heading")}</h2>
                </div>
              </div>
              {requests.length === 0 ? (
                <div className="volunteer-empty-state">
                  <h3>{t("vol.no_requests")}</h3>
                  <p>{t("vol.requests_empty_help")}</p>
                </div>
              ) : (
                <ul className="volunteer-request-list">
                  {requests.map((request) => {
                    const canDecide = request.status === "pending";
                    const sharedContact = request.status === "accepted" && request.contact_value;
                    return (
                      <li key={request.id} className="volunteer-request">
                        <div className="volunteer-request-heading">
                          <div>
                            <p className="volunteer-eyebrow">{t("vol.connection_request")}</p>
                            <h3>{t(`connect.support.${request.support_type}`)}</h3>
                          </div>
                          <span className="volunteer-status-badge">{t(`connect.${request.status}`)}</span>
                        </div>
                        {request.note && (
                          <div className="volunteer-shared-detail">
                            <span>{t("vol.shared_note")}</span>
                            <p>{request.note}</p>
                          </div>
                        )}
                        {sharedContact && (
                          <div className="volunteer-shared-detail">
                            <span>{t("vol.shared_contact")}</span>
                            <p>{request.contact_value}</p>
                          </div>
                        )}
                        <p className="volunteer-field-help">{t("vol.request_privacy")}</p>
                        {canDecide && (
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              className="btn btn-primary"
                              disabled={busyRequest === request.id}
                              onClick={() => decide(request.id, true)}
                            >
                              {busyRequest === request.id ? t("ux.chat.loading") : t("connect.accept")}
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost"
                              disabled={busyRequest === request.id}
                              onClick={() => decide(request.id, false)}
                            >
                              {t("connect.decline")}
                            </button>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          )}

          {activeSection === "profile" && (
            <section className="space-y-4">
              <div className="volunteer-section-heading">
                <div>
                  <p className="volunteer-eyebrow">{t("vol.section_profile")}</p>
                  <h2>{t("vol.profile_heading")}</h2>
                </div>
              </div>
              <div className="volunteer-surface">
                <dl className="volunteer-profile-list">
                  <div><dt>{t("vol.display_name")}</dt><dd>{home.account.display_name}</dd></div>
                  <div><dt>{t("vol.category_label")}</dt><dd>{t(`vol.category.${home.application_profile?.category}`) || t("vol.general_volunteer")}</dd></div>
                  <div>
                    <dt>{t("vol.languages_label")}</dt>
                    <dd>{(home.application_profile?.languages || []).map((code) => t(`lang.${code}`)).join(", ") || t("vol.profile_not_available")}</dd>
                  </div>
                  <div>
                    <dt>{t("vol.support_areas_label")}</dt>
                    <dd>{(home.application_profile?.support_areas || []).map((area) => t(`connect.support.${area}`)).join(", ") || t("vol.profile_not_available")}</dd>
                  </div>
                  <div><dt>{t("vol.experience_motivation")}</dt><dd>{home.application_profile?.experience || t("vol.profile_not_available")}</dd></div>
                  <div><dt>{t("connect.availability")}</dt><dd>{t(`connect.availability.${home.availability}`)}</dd></div>
                  <div><dt>{t("vol.identity_status")}</dt><dd>{t(`vol.verification_${home.verification?.identity || "unknown"}`)}</dd></div>
                  <div><dt>{t("vol.safeguarding_status")}</dt><dd>{t(`vol.verification_${home.verification?.safeguarding || "unknown"}`)}</dd></div>
                </dl>
              </div>
              <div className="volunteer-notice" role="note">{t("vol.profile_gap")}</div>
            </section>
          )}

          {activeSection === "availability" && (
            <section className="space-y-4">
              <div className="volunteer-section-heading">
                <div>
                  <p className="volunteer-eyebrow">{t("vol.section_availability")}</p>
                  <h2>{t("vol.availability_heading")}</h2>
                </div>
              </div>
              <div className="volunteer-surface space-y-4">
                <label className="block text-sm" htmlFor="volunteer-current-availability">
                  {t("connect.availability")}
                  <select
                    id="volunteer-current-availability"
                    className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                    value={home.availability}
                    disabled={savingAvailability}
                    onChange={(event) => updateAvailability(event.target.value)}
                  >
                    {AVAILABILITY.map((code) => (
                      <option key={code} value={code}>{t(`connect.availability.${code}`)}</option>
                    ))}
                  </select>
                </label>
                <p className="text-sm text-muted">{t("vol.availability_gap")}</p>
              </div>
            </section>
          )}

          {activeSection === "guidelines" && (
            <section className="space-y-4">
              <div className="volunteer-section-heading">
                <div>
                  <p className="volunteer-eyebrow">{t("vol.section_guidelines")}</p>
                  <h2>{t("vol.guidelines_heading")}</h2>
                </div>
              </div>
              <p className="volunteer-notice">{t("vol.training_notice")}</p>
              {["code", "confidentiality", "safeguarding", "boundaries", "escalation"].map((topic) => (
                <article key={topic} className="volunteer-guideline">
                  <h3>{t(`vol.${topic}_heading`)}</h3>
                  <p>{t(`vol.${topic}_body`)}</p>
                </article>
              ))}
            </section>
          )}
        </main>
      </div>
    </div>
  );
}
