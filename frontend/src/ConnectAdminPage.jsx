import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTirzah } from "./App";
import {
  freezeAdminConversation,
  getAdminVolunteers,
  patchAdminVolunteer,
  quickExit,
} from "./api";
import PageHeader from "./components/PageHeader";

export default function ConnectAdminPage() {
  const { t, view } = useTirzah();
  const [adminToken, setAdminToken] = useState(
    () => sessionStorage.getItem("tirzah_connect_admin") || sessionStorage.getItem("tirzah_role") || "",
  );
  const [tokenDraft, setTokenDraft] = useState(adminToken);
  const [data, setData] = useState(null);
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
      setError("Admin sign-in token required or unauthorized.");
    }
  }, []);

  useEffect(() => {
    load(adminToken);
  }, [adminToken, load]);

  function onSubmitToken(event) {
    event.preventDefault();
    const clean = tokenDraft.trim();
    if (clean) sessionStorage.setItem("tirzah_connect_admin", clean);
    else sessionStorage.removeItem("tirzah_connect_admin");
    setAdminToken(clean);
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader
          t={t}
          title={t("connect_v2.admin_portal")}
          subtitle="Approve, re-verify (90-day cycle), suspend volunteers, and freeze flagged chats."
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

      <form onSubmit={onSubmitToken} className="card flex flex-col gap-3 border-[var(--hairline)] bg-raised p-5 sm:flex-row">
        <input
          type="password"
          aria-label="Administrator token"
          value={tokenDraft}
          onChange={(e) => setTokenDraft(e.target.value)}
          placeholder="Enter TIRZAH_CONNECT_ADMIN key or admin role token"
          className="field flex-1"
        />
        <button type="submit" className="btn btn-primary">
          Unlock admin desk
        </button>
      </form>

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
                      <button
                        type="button"
                        className="btn btn-exit text-xs"
                        onClick={() => freezeChat(r.conversation_id)}
                      >
                        Freeze chat
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
