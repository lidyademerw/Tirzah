import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import {
  connectDirectory,
  roleAdmin,
  roleMe,
  roleMyRequests,
  roleReview,
  roleSendRequest,
  roleSuspend,
  roleWithdraw,
} from "./api";
import PageHeader from "./components/PageHeader";
import { readRole } from "./roleSession";
import {
  VolunteerApplication,
  VolunteerHome,
  VolunteerSignIn,
  VolunteerWelcome,
} from "./VolunteerPortal";

export default function RoleHome({ mode }) {
  const { t, view } = useTirzah();
  const token = readRole();
  const [me, setMe] = useState(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!token || mode === "apply" || mode === "volunteer-sign-in") return;
    let gone = false;
    roleMe(token)
      .then((body) => {
        if (!gone) setMe(body);
      })
      .catch(() => {
        if (!gone) setNotice(t("enter.closed"));
      });
    return () => {
      gone = true;
    };
  }, [token, mode, t]);

  if (mode === "apply") return <VolunteerApplication t={t} />;
  if (mode === "volunteer-sign-in") return <VolunteerSignIn t={t} />;
  if (!token) {
    if (mode === "volunteer") return <VolunteerWelcome t={t} />;
    return (
      <div className="space-y-4">
        <PageHeader t={t} title={t("enter.title")} />
        <Link to="/enter" className="btn btn-primary">{t("enter.sign_in")}</Link>
      </div>
    );
  }

  if (mode === "user") return <UserHome t={t} token={token} view={view} me={me} />;
  if (mode === "volunteer") return <VolunteerHome t={t} token={token} />;
  return <AdminHome t={t} token={token} me={me} />;
}

function UserHome({ t, token, view, me }) {
  const [rows, setRows] = useState([]);
  const [profiles, setProfiles] = useState([]);
  const [picked, setPicked] = useState("");
  const [note, setNote] = useState("");
  const [kind, setKind] = useState("none");
  const [contact, setContact] = useState("");
  const [requestsLoading, setRequestsLoading] = useState(true);
  const [profilesLoading, setProfilesLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [requestError, setRequestError] = useState("");
  const [profilesError, setProfilesError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    setRequestsLoading(true);
    setRequestError("");
    try {
      const body = await roleMyRequests(token);
      setRows(body.requests || []);
    } catch {
      setRequestError(t("error.generic"));
    } finally {
      setRequestsLoading(false);
    }
  }

  useEffect(() => {
    load();
    connectDirectory()
      .then((body) => setProfiles((body.profiles || []).filter((item) => item.support_areas.includes("listening") && !item.fictional)))
      .catch(() => setProfilesError(t("error.generic")))
      .finally(() => setProfilesLoading(false));
  }, [token]);

  async function send(event) {
    event.preventDefault();
    if (!view?.session_id || !picked) return;
    setNotice("");
    setSending(true);
    try {
      await roleSendRequest(token, {
        session_id: view.session_id,
        supporter_id: Number(picked),
        support_type: "listening",
        note,
        contact_kind: kind,
        contact_value: kind === "none" ? "" : contact,
        for_minor: false,
      });
      setNote("");
      setNotice(t("connect.sent"));
      await load();
    } catch {
      setNotice(t("error.generic"));
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="user-dashboard space-y-6">
      <PageHeader t={t} title={me?.display_name || t("enter.user")} subtitle={t("me.share")} />
      <nav className="user-dashboard-shortcuts" aria-label={t("nav.main")}>
        <Link to="/assistant" className="card-interactive">
          <span>{t("me.assistant")}</span>
          <span aria-hidden="true">→</span>
        </Link>
        <Link to="/find" className="card-interactive">
          <span>{t("me.resources")}</span>
          <span aria-hidden="true">→</span>
        </Link>
        <Link to="/connect" className="card-interactive">
          <span>{t("me.supporters")}</span>
          <span aria-hidden="true">→</span>
        </Link>
      </nav>

      <div className="user-dashboard-grid">
        <section className="card space-y-4 p-5 sm:p-6">
          <div>
            <h2 className="font-display text-2xl">{t("me.title")}</h2>
            <p className="mt-1 text-sm text-muted">{t("me.share")}</p>
          </div>
          {requestsLoading ? (
            <div className="connect-skeleton card p-4" role="status" aria-label={t("connect.loading")}>
              <span />
              <span />
              <span />
            </div>
          ) : requestError ? (
            <div className="space-y-2">
              <p role="alert" className="text-sm text-muted">{requestError}</p>
              <button type="button" className="btn btn-ghost" onClick={load}>{t("ux.chat.retry")}</button>
            </div>
          ) : rows.length === 0 ? (
            <p className="rounded-xl bg-surface p-4 text-sm text-muted">{t("me.empty")}</p>
          ) : (
            <ul className="space-y-3">
              {rows.map((item) => (
                <li key={item.id} className="rounded-xl border border-line/30 bg-surface p-4 text-sm">
                  <p className="font-medium text-ink">{item.supporter}</p>
                  <p className="mt-1 text-muted">
                    {t(`connect.support.${item.support_type}`)} · {t(`connect.${item.status}`)}
                  </p>
                  {item.status === "pending" ? (
                    <button
                      type="button"
                      className="btn btn-ghost mt-3"
                      onClick={async () => {
                        try {
                          await roleWithdraw(token, item.id);
                          await load();
                        } catch {
                          setNotice(t("error.generic"));
                        }
                      }}
                    >
                      {t("connect.withdraw")}
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </section>

        <form className="card space-y-4 p-5 sm:p-6" onSubmit={send}>
          <div>
            <h2 className="font-display text-2xl">{t("connect.request")}</h2>
            <p className="mt-1 text-sm text-muted">{t("me.share")}</p>
          </div>
          <label className="block text-sm" htmlFor="supporter-pick">
            {t("me.supporters")}
            <select
              id="supporter-pick"
              className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
              value={picked}
              onChange={(event) => setPicked(event.target.value)}
              disabled={profilesLoading || profiles.length === 0}
              required
            >
              <option value="">{profilesLoading ? t("connect.loading") : t("connect.all")}</option>
              {profiles.map((item) => (
                <option key={item.id} value={item.id}>{item.display_name}</option>
              ))}
            </select>
          </label>
          {profilesError ? <p role="alert" className="text-sm text-muted">{profilesError}</p> : null}
          {!profilesLoading && !profilesError && profiles.length === 0 ? <p className="text-sm text-muted">{t("connect.no_live_profiles")}</p> : null}
          <label className="block text-sm" htmlFor="user-note">
            {t("connect.note")}
            <input
              id="user-note"
              className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
              maxLength={280}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
          <label className="block text-sm" htmlFor="share-kind">
            {t("connect.share")}
            <select
              id="share-kind"
              className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
              value={kind}
              onChange={(event) => setKind(event.target.value)}
            >
              <option value="none">{t("connect.share_none")}</option>
              <option value="phone">{t("connect.share_phone")}</option>
              <option value="email">{t("connect.share_email")}</option>
            </select>
          </label>
          {kind !== "none" ? (
            <label className="block text-sm" htmlFor="contact-value">
              {t(`connect.share_${kind}`)}
              <input
                id="contact-value"
                type={kind === "phone" ? "tel" : "email"}
                className="mt-1 w-full rounded-lg border border-line/40 bg-surface px-3 py-2"
                value={contact}
                onChange={(event) => setContact(event.target.value)}
                required
              />
            </label>
          ) : null}
          <button type="submit" className="btn btn-primary" disabled={sending || profilesLoading || profiles.length === 0}>
            {sending ? t("ux.chat.loading") : t("connect.confirm")}
          </button>
          {notice ? <p role="status" className="text-sm text-muted">{notice}</p> : null}
        </form>
      </div>
    </div>
  );
}

function AdminHome({ t, token }) {
  const [home, setHome] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [section, setSection] = useState("overview");
  const [applicationSearch, setApplicationSearch] = useState("");
  const [applicationStatus, setApplicationStatus] = useState("all");
  const [applicationPage, setApplicationPage] = useState(1);
  const [volunteerSearch, setVolunteerSearch] = useState("");
  const [volunteerStatus, setVolunteerStatus] = useState("all");
  const [volunteerPage, setVolunteerPage] = useState(1);
  const [selectedApplicationId, setSelectedApplicationId] = useState(null);
  const [selectedVolunteerId, setSelectedVolunteerId] = useState(null);
  const [confirmAction, setConfirmAction] = useState(null);
  const [saving, setSaving] = useState(false);
  const confirmDialog = useRef(null);
  const pageSize = 10;

  const sections = [
    ["overview", t("admin.nav_overview")],
    ["applications", t("admin.nav_applications")],
    ["volunteers", t("admin.nav_volunteers")],
    ["verification", t("admin.nav_verification")],
    ["reports", t("admin.nav_reports")],
    ["settings", t("admin.nav_settings")],
  ];

  async function load({ quiet = false } = {}) {
    if (!quiet) setLoading(true);
    setError("");
    try {
      setHome(await roleAdmin(token));
    } catch {
      setError(t("admin.load_error"));
    } finally {
      if (!quiet) setLoading(false);
    }
  }

  useEffect(() => {
    load();
    const interval = window.setInterval(() => load({ quiet: true }), 30000);
    return () => window.clearInterval(interval);
  }, [token]);

  useEffect(() => {
    if (confirmAction && confirmDialog.current && !confirmDialog.current.open) {
      confirmDialog.current.showModal();
    } else if (!confirmAction && confirmDialog.current?.open) {
      confirmDialog.current.close();
    }
  }, [confirmAction]);

  if (loading && !home) {
    return (
      <div className="admin-loading" role="status" aria-label={t("admin.loading")}>
        <span />
        <span />
        <span />
      </div>
    );
  }
  if (error && !home) {
    return (
      <div className="admin-error-panel" role="alert">
        <p>{error}</p>
        <button type="button" className="btn btn-ghost" onClick={() => load()}>{t("admin.retry")}</button>
      </div>
    );
  }
  if (!home) return null;

  const stats = home.stats || {};
  const applications = home.applications || [];
  const volunteers = home.volunteers || [];
  const selectedApplication = applications.find((item) => item.id === selectedApplicationId);
  const selectedVolunteer = volunteers.find((item) => item.id === selectedVolunteerId);
  const selectedVolunteerApplication = selectedVolunteer
    ? applications.find((item) => item.user_id === selectedVolunteer.id)
    : null;
  const searchApplications = applications.filter((item) => {
    const query = applicationSearch.trim().toLowerCase();
    const matchesText = !query || item.display_name.toLowerCase().includes(query);
    const matchesStatus = applicationStatus === "all" || item.status === applicationStatus;
    return matchesText && matchesStatus;
  });
  const applicationPages = Math.max(1, Math.ceil(searchApplications.length / pageSize));
  const visibleApplications = searchApplications.slice((applicationPage - 1) * pageSize, applicationPage * pageSize);
  const searchVolunteers = volunteers.filter((item) => {
    const query = volunteerSearch.trim().toLowerCase();
    const matchesText = !query || item.display_name.toLowerCase().includes(query);
    const matchesStatus = volunteerStatus === "all" || item.status === volunteerStatus;
    return matchesText && matchesStatus;
  });
  const volunteerPages = Math.max(1, Math.ceil(searchVolunteers.length / pageSize));
  const visibleVolunteers = searchVolunteers.slice((volunteerPage - 1) * pageSize, volunteerPage * pageSize);
  const pendingCount = applications.filter((item) => item.status === "pending").length;
  const suspendedCount = volunteers.filter((item) => item.status === "suspended").length;

  async function performConfirmedAction() {
    if (!confirmAction || saving) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      let result;
      let expectedStatus;
      if (confirmAction.kind === "review") {
        expectedStatus = confirmAction.approve ? "approved" : "rejected";
        result = await roleReview(token, confirmAction.application.id, confirmAction.approve);
      } else {
        expectedStatus = "suspended";
        result = await roleSuspend(token, confirmAction.volunteer.id);
      }
      if (result.status !== expectedStatus) throw new Error("Unexpected admin action response");
      setConfirmAction(null);
      setSelectedApplicationId(null);
      setSelectedVolunteerId(null);
      setNotice(t("admin.action_saved"));
      await load({ quiet: true });
    } catch (error) {
      const messageKey = error?.status === 401
        ? "admin.session_invalid"
        : error?.status === 403
          ? "admin.action_forbidden"
          : error?.status === 422 && confirmAction.kind === "review"
            ? "admin.application_changed"
            : "admin.action_error";
      setError(t(messageKey));
    } finally {
      setSaving(false);
    }
  }

  function statusLabel(status) {
    const key = `admin.status_${status}`;
    const value = t(key);
    return value === key ? status : value;
  }

  function statusBadge(status) {
    return <span className={`admin-status-badge admin-status-${status}`}>{statusLabel(status)}</span>;
  }

  function pager(page, pages, changePage) {
    return (
      <nav className="admin-pager" aria-label={t("admin.pagination")}>
        <button type="button" className="btn btn-ghost" onClick={() => changePage(page - 1)} disabled={page <= 1}>
          {t("admin.previous")}
        </button>
        <span>{page} / {pages}</span>
        <button type="button" className="btn btn-ghost" onClick={() => changePage(page + 1)} disabled={page >= pages}>
          {t("admin.next")}
        </button>
      </nav>
    );
  }

  function applicationDetails(application) {
    const identity = application.verification?.identity || "not_recorded";
    const safeguarding = application.verification?.safeguarding || "not_recorded";
    return (
      <section className="admin-detail-panel" aria-labelledby="admin-application-detail-title">
        <div className="admin-detail-heading">
          <div>
            <p className="admin-eyebrow">{t("admin.application_detail")}</p>
            <h2 id="admin-application-detail-title">{application.display_name}</h2>
          </div>
          {statusBadge(application.status)}
        </div>
        <dl className="admin-detail-grid">
          <div><dt>{t("admin.category")}</dt><dd>{t(`vol.category.${application.category}`)}</dd></div>
          <div><dt>{t("admin.submitted")}</dt><dd>{formatAdminDate(application.submitted_at) || t("admin.not_recorded")}</dd></div>
          <div><dt>{t("admin.languages")}</dt><dd>{(application.languages || []).map((code) => t(`lang.${code}`)).join(", ") || t("admin.not_recorded")}</dd></div>
          <div><dt>{t("admin.availability")}</dt><dd>{t(`connect.availability.${application.availability}`)}</dd></div>
          <div><dt>{t("admin.contact")}</dt><dd>{application.contact_value ? `${t(`vol.contact_${application.contact_kind}`)} · ${application.contact_value}` : t("admin.not_recorded")}</dd></div>
          <div>
            <dt>{t("admin.reference")}</dt>
            <dd>{application.reference_permission
              ? `${application.reference_name} · ${application.reference_contact_value}`
              : t("admin.no_reference")}</dd>
          </div>
        </dl>
        <div className="admin-detail-section">
          <h3>{t("admin.experience")}</h3>
          <p>{application.summary || t("admin.not_recorded")}</p>
        </div>
        <div className="admin-detail-section">
          <h3>{t("admin.verification")}</h3>
          <dl className="admin-detail-grid">
            <div><dt>{t("admin.identity")}</dt><dd>{statusBadge(identity)}</dd></div>
            <div><dt>{t("admin.safeguarding")}</dt><dd>{statusBadge(safeguarding)}</dd></div>
            <div><dt>{t("admin.code_agreement")}</dt><dd>{application.conduct_agreed ? t("admin.agreed") : t("admin.not_recorded")}</dd></div>
            <div><dt>{t("admin.agreement_version")}</dt><dd>{application.conduct_version || t("admin.not_recorded")}</dd></div>
            <div><dt>{t("admin.agreement_recorded")}</dt><dd>{formatAdminDate(application.conduct_agreed_at) || t("admin.not_recorded")}</dd></div>
          </dl>
          <p className="admin-inline-note">{t("admin.training_not_recorded")}</p>
        </div>
        <div className="admin-detail-section">
          <h3>{t("admin.application_history")}</h3>
          <ol className="admin-history-list">
            <li><span>{t("admin.submitted")}</span><time dateTime={application.submitted_at || undefined}>{formatAdminDate(application.submitted_at) || t("admin.not_recorded")}</time></li>
            {application.decided_at ? (
              <li><span>{statusLabel(application.status)} · {application.reviewer || t("admin.not_recorded")}</span><time dateTime={application.decided_at}>{formatAdminDate(application.decided_at)}</time></li>
            ) : null}
          </ol>
        </div>
        <div className="admin-detail-section">
          <h3>{t("admin.reviewer_notes")}</h3>
          <p>{t("admin.reviewer_notes_unavailable")}</p>
        </div>
        <div className="admin-action-row">
          {application.status === "pending" ? (
            <>
              <button type="button" className="btn btn-primary" onClick={() => setConfirmAction({ kind: "review", application, approve: true })}>
                {t("admin.approve")}
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setConfirmAction({ kind: "review", application, approve: false })}>
                {t("admin.reject")}
              </button>
              <button type="button" className="btn btn-ghost" disabled title={t("admin.additional_info_unavailable")}>
                {t("admin.request_information")}
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setSelectedApplicationId(null)}>
                {t("admin.keep_pending")}
              </button>
            </>
          ) : null}
          <button type="button" className="btn btn-ghost" onClick={() => setSelectedApplicationId(null)}>
            {t("admin.close_detail")}
          </button>
        </div>
      </section>
    );
  }

  return (
    <div className="admin-experience">
      <PageHeader t={t} title={t("admin.welcome")} subtitle={t("admin.overview_intro")} />
      <div className="admin-session-bar">
        <span>{t("admin.signed_in_as")}: <strong>{home.actor}</strong></span>
        <span className="admin-secure-label">{t("admin.admin_access_only")}</span>
      </div>
      {error ? <p className="admin-inline-error" role="alert">{error}</p> : null}
      {notice ? <p className="admin-inline-notice" role="status">{notice}</p> : null}

      <div className="admin-layout">
        <nav className="admin-section-nav" aria-label={t("admin.navigation")}>
          {sections.map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-current={section === key ? "page" : undefined}
              onClick={() => setSection(key)}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="admin-content">
          {section === "overview" ? (
            <section aria-labelledby="admin-overview-title">
              <div className="admin-section-heading">
                <div>
                  <p className="admin-eyebrow">{t("admin.section_overview")}</p>
                  <h2 id="admin-overview-title">{t("admin.overview_title")}</h2>
                </div>
              </div>
              <div className="admin-stat-grid">
                <article className="admin-stat-card"><span>{t("admin.total_applicants")}</span><strong>{applications.length}</strong></article>
                <article className="admin-stat-card"><span>{t("admin.pending_count")}</span><strong>{pendingCount}</strong></article>
                <article className="admin-stat-card"><span>{t("admin.approved_count")}</span><strong>{stats.approved_volunteers ?? 0}</strong></article>
                <article className="admin-stat-card"><span>{t("admin.suspended_count")}</span><strong>{suspendedCount}</strong></article>
              </div>
              <section className="admin-panel">
                <div className="admin-section-heading">
                  <div>
                    <h3>{t("admin.notifications_title")}</h3>
                    <p>{t("admin.notifications_help")}</p>
                  </div>
                </div>
                {home.notifications?.length ? (
                  <ul className="admin-compact-list">
                    {home.notifications.map((item) => {
                      const application = applications.find((entry) => entry.id === item.application_id);
                      return (
                        <li key={item.id}>
                          <div>
                            <strong>{t("admin.notification_submitted")}</strong>
                            <span>{application?.display_name || t("admin.applicant")}</span>
                          </div>
                          <button
                            type="button"
                            className="text-btn"
                            onClick={() => {
                              setSelectedApplicationId(item.application_id);
                              setSection("applications");
                            }}
                          >
                            {t("admin.notification_review")}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                ) : <p className="admin-empty-state">{t("admin.notifications_empty")}</p>}
              </section>
              <section className="admin-panel">
                <div className="admin-section-heading">
                  <div>
                    <h3>{t("admin.recent_applications")}</h3>
                    <p>{t("admin.recent_applications_help")}</p>
                  </div>
                  <button type="button" className="btn btn-ghost" onClick={() => setSection("applications")}>
                    {t("admin.view_all")}
                  </button>
                </div>
                {applications.filter((item) => item.status === "pending").slice(0, 5).length ? (
                  <ul className="admin-compact-list">
                    {applications.filter((item) => item.status === "pending").slice(0, 5).map((item) => (
                      <li key={item.id}>
                        <div><strong>{item.display_name}</strong><span>{t(`vol.category.${item.category}`)}</span></div>
                        <button type="button" className="text-btn" onClick={() => { setSelectedApplicationId(item.id); setSection("applications"); }}>
                          {t("admin.review")}
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : <p className="admin-empty-state">{t("admin.no_pending_applications")}</p>}
              </section>
            </section>
          ) : null}

          {section === "applications" ? (
            <section aria-labelledby="admin-applications-title">
              <div className="admin-section-heading">
                <div>
                  <p className="admin-eyebrow">{t("admin.section_applications")}</p>
                  <h2 id="admin-applications-title">{t("admin.applications_title")}</h2>
                  <p>{t("admin.applications_help")}</p>
                </div>
              </div>
              <div className="admin-filter-bar">
                <label htmlFor="admin-application-search">{t("admin.search_applicants")}
                  <input id="admin-application-search" type="search" value={applicationSearch} onChange={(event) => { setApplicationSearch(event.target.value); setApplicationPage(1); }} />
                </label>
                <label htmlFor="admin-application-status">{t("admin.filter_status")}
                  <select id="admin-application-status" value={applicationStatus} onChange={(event) => { setApplicationStatus(event.target.value); setApplicationPage(1); }}>
                    {["all", "pending", "approved", "rejected", "more_information_required", "suspended"].map((status) => (
                      <option key={status} value={status}>{t(`admin.filter_${status}`)}</option>
                    ))}
                  </select>
                </label>
              </div>
              <p className="admin-inline-note">{t("admin.review_limitations")}</p>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead><tr>
                    <th scope="col">{t("admin.applicant")}</th>
                    <th scope="col">{t("admin.category")}</th>
                    <th scope="col">{t("admin.submitted")}</th>
                    <th scope="col">{t("admin.status")}</th>
                    <th scope="col">{t("admin.verification_progress")}</th>
                    <th scope="col"><span className="sr-only">{t("admin.actions")}</span></th>
                  </tr></thead>
                  <tbody>
                    {visibleApplications.map((item) => (
                      <tr key={item.id}>
                        <td data-label={t("admin.applicant")}>{item.display_name}</td>
                        <td data-label={t("admin.category")}>{t(`vol.category.${item.category}`)}</td>
                        <td data-label={t("admin.submitted")}>{formatAdminDate(item.submitted_at) || t("admin.not_recorded")}</td>
                        <td data-label={t("admin.status")}>{statusBadge(item.status)}</td>
                        <td data-label={t("admin.verification_progress")}>
                          {t("admin.identity_short")}: {statusLabel(item.verification?.identity || "not_recorded")} · {t("admin.safeguarding_short")}: {statusLabel(item.verification?.safeguarding || "not_recorded")}
                        </td>
                        <td data-label={t("admin.actions")}><button type="button" className="text-btn" onClick={() => setSelectedApplicationId(item.id)}>{t("admin.review")}</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!visibleApplications.length ? <p className="admin-empty-state">{t("admin.no_applications_match")}</p> : null}
              </div>
              {pager(applicationPage, applicationPages, setApplicationPage)}
              {selectedApplication ? applicationDetails(selectedApplication) : null}
            </section>
          ) : null}

          {section === "volunteers" ? (
            <section aria-labelledby="admin-volunteers-title">
              <div className="admin-section-heading">
                <div>
                  <p className="admin-eyebrow">{t("admin.section_volunteers")}</p>
                  <h2 id="admin-volunteers-title">{t("admin.volunteers_title")}</h2>
                  <p>{t("admin.volunteers_help")}</p>
                </div>
              </div>
              <div className="admin-filter-bar">
                <label htmlFor="admin-volunteer-search">{t("admin.search_volunteers")}
                  <input id="admin-volunteer-search" type="search" value={volunteerSearch} onChange={(event) => { setVolunteerSearch(event.target.value); setVolunteerPage(1); }} />
                </label>
                <label htmlFor="admin-volunteer-status">{t("admin.filter_status")}
                  <select id="admin-volunteer-status" value={volunteerStatus} onChange={(event) => { setVolunteerStatus(event.target.value); setVolunteerPage(1); }}>
                    {["all", "active", "suspended", "pending", "rejected"].map((status) => (
                      <option key={status} value={status}>{t(`admin.filter_${status}`)}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead><tr>
                    <th scope="col">{t("admin.volunteer")}</th>
                    <th scope="col">{t("admin.category")}</th>
                    <th scope="col">{t("admin.account_status")}</th>
                    <th scope="col">{t("admin.public_listing")}</th>
                    <th scope="col"><span className="sr-only">{t("admin.actions")}</span></th>
                  </tr></thead>
                  <tbody>
                    {visibleVolunteers.map((item) => {
                      const application = applications.find((entry) => entry.user_id === item.id);
                      return (
                        <tr key={item.id}>
                          <td data-label={t("admin.volunteer")}>{item.display_name}</td>
                          <td data-label={t("admin.category")}>{application ? t(`vol.category.${application.category}`) : t("admin.not_recorded")}</td>
                          <td data-label={t("admin.account_status")}>{statusBadge(item.status)}</td>
                          <td data-label={t("admin.public_listing")}>{item.public ? t("admin.listed") : t("admin.not_listed")}</td>
                          <td data-label={t("admin.actions")} className="admin-action-row">
                            <button type="button" className="text-btn" onClick={() => setSelectedVolunteerId(item.id)}>{t("admin.view_profile")}</button>
                            {item.status === "active" ? (
                              <button type="button" className="text-btn admin-danger-link" onClick={() => setConfirmAction({ kind: "suspend", volunteer: item })}>{t("admin.suspend")}</button>
                            ) : null}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {!visibleVolunteers.length ? <p className="admin-empty-state">{t("admin.no_volunteers_match")}</p> : null}
              </div>
              {pager(volunteerPage, volunteerPages, setVolunteerPage)}
              {selectedVolunteer ? (
                <section className="admin-detail-panel" aria-labelledby="admin-volunteer-detail-title">
                  <div className="admin-detail-heading">
                    <div><p className="admin-eyebrow">{t("admin.volunteer_profile")}</p><h2 id="admin-volunteer-detail-title">{selectedVolunteer.display_name}</h2></div>
                    {statusBadge(selectedVolunteer.status)}
                  </div>
                  <dl className="admin-detail-grid">
                    <div><dt>{t("admin.category")}</dt><dd>{selectedVolunteerApplication ? t(`vol.category.${selectedVolunteerApplication.category}`) : t("admin.not_recorded")}</dd></div>
                    <div><dt>{t("admin.public_listing")}</dt><dd>{selectedVolunteer.public ? t("admin.listed") : t("admin.not_listed")}</dd></div>
                    <div><dt>{t("admin.identity")}</dt><dd>{statusLabel(selectedVolunteerApplication?.verification?.identity || "not_recorded")}</dd></div>
                    <div><dt>{t("admin.safeguarding")}</dt><dd>{statusLabel(selectedVolunteerApplication?.verification?.safeguarding || "not_recorded")}</dd></div>
                  </dl>
                  {selectedVolunteer.status === "suspended" ? <p className="admin-inline-note">{t("admin.reactivation_unavailable")}</p> : null}
                  <button type="button" className="btn btn-ghost" onClick={() => setSelectedVolunteerId(null)}>{t("admin.close_detail")}</button>
                </section>
              ) : null}
            </section>
          ) : null}

          {section === "verification" ? (
            <section aria-labelledby="admin-verification-title">
              <div className="admin-section-heading">
                <div>
                  <p className="admin-eyebrow">{t("admin.section_verification")}</p>
                  <h2 id="admin-verification-title">{t("admin.verification_title")}</h2>
                  <p>{t("admin.verification_help")}</p>
                </div>
              </div>
              <div className="admin-verification-grid">
                <article className="admin-panel"><h3>{t("admin.identity")}</h3><p>{t("admin.identity_scope")}</p></article>
                <article className="admin-panel"><h3>{t("admin.safeguarding")}</h3><p>{t("admin.safeguarding_scope")}</p></article>
                <article className="admin-panel"><h3>{t("admin.credentials")}</h3><p>{t("admin.credentials_scope")}</p></article>
                <article className="admin-panel"><h3>{t("admin.organization_verification")}</h3><p>{t("admin.organization_scope")}</p></article>
              </div>
              <div className="admin-table-wrap">
                <table className="admin-table">
                  <thead><tr>
                    <th scope="col">{t("admin.applicant")}</th>
                    <th scope="col">{t("admin.application_status")}</th>
                    <th scope="col">{t("admin.identity")}</th>
                    <th scope="col">{t("admin.safeguarding")}</th>
                    <th scope="col">{t("admin.training")}</th>
                  </tr></thead>
                  <tbody>
                    {applications.map((item) => (
                      <tr key={item.id}>
                        <td data-label={t("admin.applicant")}>{item.display_name}</td>
                        <td data-label={t("admin.application_status")}>{statusBadge(item.status)}</td>
                        <td data-label={t("admin.identity")}>{statusLabel(item.verification?.identity || "not_recorded")}</td>
                        <td data-label={t("admin.safeguarding")}>{statusLabel(item.verification?.safeguarding || "not_recorded")}</td>
                        <td data-label={t("admin.training")}>{t("admin.not_recorded")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!applications.length ? <p className="admin-empty-state">{t("admin.no_applications_match")}</p> : null}
              </div>
              <p className="admin-inline-note">{t("admin.verification_read_only")}</p>
              <Link to="/connect/admin" className="btn btn-ghost">{t("admin.open_restricted_desk")}</Link>
            </section>
          ) : null}

          {section === "reports" ? (
            <section className="admin-panel" aria-labelledby="admin-reports-title">
              <p className="admin-eyebrow">{t("admin.section_reports")}</p>
              <h2 id="admin-reports-title">{t("admin.reports_title")}</h2>
              <p>{t("admin.reports_restricted")}</p>
              <Link to="/connect/admin" className="btn btn-primary">{t("admin.open_restricted_desk")}</Link>
            </section>
          ) : null}

          {section === "settings" ? (
            <section className="admin-panel" aria-labelledby="admin-settings-title">
              <p className="admin-eyebrow">{t("admin.section_settings")}</p>
              <h2 id="admin-settings-title">{t("admin.settings_title")}</h2>
              <p>{t("admin.settings_unavailable")}</p>
            </section>
          ) : null}
        </div>
      </div>

      <dialog ref={confirmDialog} className="admin-confirmation" aria-labelledby="admin-confirm-title" onClose={() => setConfirmAction(null)}>
        {confirmAction ? (
          <div className="space-y-4">
            <p className="admin-eyebrow">{t("admin.confirm_action")}</p>
            <h2 id="admin-confirm-title">
              {confirmAction.kind === "suspend"
                ? t("admin.confirm_suspend_title")
                : t(confirmAction.approve ? "admin.confirm_approve_title" : "admin.confirm_reject_title")}
            </h2>
            <p>
              {confirmAction.kind === "suspend"
                ? t("admin.confirm_suspend_body")
                : t(confirmAction.approve ? "admin.confirm_approve_body" : "admin.confirm_reject_body")}
            </p>
            {confirmAction.kind === "review" ? <p className="admin-inline-note">{t("admin.confirm_review_effect")}</p> : null}
            <div className="admin-action-row">
              <button type="button" className="btn btn-ghost" onClick={() => setConfirmAction(null)} disabled={saving}>{t("admin.cancel")}</button>
              <button type="button" className="btn btn-primary" onClick={performConfirmedAction} disabled={saving}>
                {saving ? t("admin.saving") : t("admin.confirm")}
              </button>
            </div>
          </div>
        ) : null}
      </dialog>
    </div>
  );
}

function formatAdminDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

