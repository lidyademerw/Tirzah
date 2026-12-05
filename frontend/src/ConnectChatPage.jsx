import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useTirzah } from "./App";
import {
  connectReport,
  createSeekerResumeCode,
  deleteConnectConversation,
  endAndDeleteSeekerSession,
  endConnectConversation,
  fetchConnectMessages,
  quickExit,
  sendConnectMessage,
} from "./api";
import PageHeader from "./components/PageHeader";

export default function ConnectChatPage() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { t, view } = useTirzah();

  const asVolunteer = searchParams.get("role") === "volunteer";
  const volunteerToken = asVolunteer
    ? sessionStorage.getItem("tirzah_vol_access") || sessionStorage.getItem("tirzah_volunteer_token") || ""
    : "";
  const seekerSessionId = !asVolunteer ? view?.session_id || "" : "";
  const seekerToken = !asVolunteer ? sessionStorage.getItem("tirzah_seeker_token") || "" : "";

  const [conversation, setConversation] = useState(null);
  const [actorRole, setActorRole] = useState(asVolunteer ? "volunteer" : "seeker");
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [otherTyping, setOtherTyping] = useState(false);
  const [crisisGuidance, setCrisisGuidance] = useState("");
  const [volunteerPrompt, setVolunteerPrompt] = useState("");
  const [resumeInfo, setResumeInfo] = useState(null);
  const [error, setError] = useState("");
  const [statusNotice, setStatusNotice] = useState("");
  const [wsConnected, setWsConnected] = useState(false);

  const wsRef = useRef(null);
  const endRef = useRef(null);
  const typingTimerRef = useRef(null);

  const loadHistory = useCallback(async () => {
    if (!id || (!seekerSessionId && !volunteerToken)) return;
    try {
      const data = await fetchConnectMessages(id, {
        sessionId: seekerSessionId,
        volunteerToken,
      });
      setConversation(data.conversation);
      setActorRole(data.actor_role);
      setMessages(data.messages || []);
      if (data.conversation?.crisis_flagged && !crisisGuidance) {
        setCrisisGuidance(
          "If there is immediate danger, call Ethiopian Emergency Police (991) or go to a trusted place.",
        );
      }
      setError("");
    } catch {
      setError("Could not open this conversation. Sign in as the right participant or return to Connect.");
    }
  }, [id, seekerSessionId, volunteerToken, crisisGuidance]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  useEffect(() => {
    if (!id || (!seekerSessionId && !volunteerToken)) return undefined;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    let authParam = "";
    if (volunteerToken) {
      authParam = volunteerToken.includes(".")
        ? `access_token=${encodeURIComponent(volunteerToken)}`
        : `volunteer_token=${encodeURIComponent(volunteerToken)}`;
    } else if (seekerToken) {
      authParam = `seeker_token=${encodeURIComponent(seekerToken)}`;
    } else {
      authParam = `session_id=${encodeURIComponent(seekerSessionId)}`;
    }
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/connect/${encodeURIComponent(id)}?${authParam}`);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
      ws.send(JSON.stringify({ type: "read" }));
    };
    ws.onclose = () => {
      setWsConnected(false);
    };
    ws.onmessage = (event) => {
      try {
        const frame = JSON.parse(event.data);
        if (frame.type === "typing") {
          setOtherTyping(Boolean(frame.active));
        } else if (frame.type === "message" && frame.message) {
          setOtherTyping(false);
          setMessages((prev) =>
            prev.some((m) => m.id === frame.message.id) ? prev : [...prev, frame.message],
          );
          if (frame.crisis_guidance) setCrisisGuidance(frame.crisis_guidance);
          if (frame.volunteer_prompt) setVolunteerPrompt(frame.volunteer_prompt);
          if (ws.readyState === WebSocket.OPEN && frame.message.sender_role !== actorRole) {
            ws.send(JSON.stringify({ type: "read" }));
          }
        } else if (frame.type === "read") {
          setMessages((prev) =>
            prev.map((m) => (m.read_at ? m : { ...m, read_at: frame.read_at })),
          );
        } else if (frame.type === "status") {
          setConversation((prev) => (prev ? { ...prev, status: frame.status } : prev));
        } else if (frame.type === "deleted") {
          setStatusNotice("Conversation deleted.");
          setMessages([]);
        }
      } catch {
        // Ignore malformed frame
      }
    };

    const poll = setInterval(() => {
      if (ws.readyState !== WebSocket.OPEN) loadHistory();
    }, 3000);

    return () => {
      clearInterval(poll);
      ws.close();
    };
  }, [id, seekerSessionId, volunteerToken, actorRole, loadHistory]);

  function onDraftChange(value) {
    setDraft(value);
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "typing", active: Boolean(value.trim()) }));
      clearTimeout(typingTimerRef.current);
      typingTimerRef.current = setTimeout(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "typing", active: false }));
        }
      }, 1500);
    }
  }

  async function onSendMessage(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setError("");
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "message", body: text }));
      setDraft("");
      return;
    }
    try {
      const res = await sendConnectMessage(id, text, {
        sessionId: seekerSessionId,
        volunteerToken,
      });
      setMessages((prev) => [...prev, res.message]);
      if (res.crisis_guidance) setCrisisGuidance(res.crisis_guidance);
      if (res.volunteer_prompt) setVolunteerPrompt(res.volunteer_prompt);
      setDraft("");
    } catch {
      setError("Message could not be sent (text only, or chat was ended/frozen).");
    }
  }

  async function onEndOrBlock(blockVolunteer) {
    try {
      const next = await endConnectConversation(id, {
        sessionId: seekerSessionId,
        volunteerToken,
        blockVolunteer,
      });
      setConversation(next);
      setStatusNotice(
        blockVolunteer
          ? "Conversation ended and volunteer blocked."
          : "Conversation ended. Messages auto-delete in 7 days unless deleted now.",
      );
    } catch {
      setError("Could not update conversation status.");
    }
  }

  async function onSaveResumeCode() {
    setError("");
    try {
      const data = await createSeekerResumeCode();
      setResumeInfo(data);
    } catch {
      setError("Could not generate a resume code right now.");
    }
  }

  async function onDeleteNow() {
    try {
      if (seekerToken || seekerSessionId) {
        await deleteConnectConversation(id, seekerSessionId);
      }
      if (seekerToken) {
        await endAndDeleteSeekerSession();
        sessionStorage.removeItem("tirzah_seeker_token");
      }
    } finally {
      navigate("/connect");
    }
  }

  async function onReport() {
    if (!seekerSessionId) return;
    await connectReport({
      session_id: seekerSessionId,
      conversation_id: id,
      volunteer_id: conversation?.volunteer_id,
      reason: "safety",
    });
    setStatusNotice("Safety report recorded for admin review.");
  }

  const locked = conversation && ["ended", "frozen", "blocked"].includes(conversation.status);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader
          t={t}
          title={conversation ? `Chat with ${conversation.volunteer_alias}` : "TIRZAH Connect Chat"}
          subtitle={
            asVolunteer
              ? `Volunteer view · ${wsConnected ? "Live" : "Polling"} · Text-only encrypted chat`
              : `No real name required · ${wsConnected ? "Live" : "Polling"} · Text-only encrypted chat`
          }
        />
        <div className="flex gap-2">
          <Link to={asVolunteer ? "/connect/volunteer" : "/connect"} className="btn btn-ghost text-sm">
            Back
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

      <div className="card space-y-1.5 border-[var(--hairline)] bg-raised p-3 text-xs text-muted">
        <div className="flex flex-wrap items-center justify-between gap-2">
          {conversation?.fictional && <span className="pill">{t("connect_v2.demo_badge")}</span>}
          <span>Text only (no images or files accepted). Auto-deletes 7 days after ending.</span>
        </div>
        <p>{t("connect_v2.limitations")}</p>
        <p>Quick exit leaves immediately; it cannot erase browser history, notifications, or Telegram records.</p>
      </div>

      {resumeInfo && (
        <div className="card space-y-1.5 border-[var(--accent)] bg-raised p-4 text-sm">
          <p className="font-semibold text-ink">Save this code to open your chat on another device:</p>
          <p className="font-mono text-base font-bold text-ink">{resumeInfo.resume_code}</p>
          <p className="text-xs text-muted">{resumeInfo.note}</p>
        </div>
      )}

      {conversation?.safeguarding_notice && (
        <p role="status" className="banner text-sm">
          {conversation.safeguarding_notice}
        </p>
      )}

      {crisisGuidance && (
        <div role="alert" className="banner border-2 border-[var(--accent)] bg-raised p-4 text-sm">
          <p className="font-semibold text-ink">Emergency support notice</p>
          <p className="mt-1">{crisisGuidance}</p>
          <p className="mt-2">
            <a href="tel:991" className="btn btn-primary text-xs">
              Call 991 (Ethiopia Police)
            </a>
          </p>
          {asVolunteer && volunteerPrompt && (
            <p className="mt-2 text-xs text-muted">{volunteerPrompt}</p>
          )}
        </div>
      )}

      {error && (
        <p role="alert" className="banner">
          {error}
        </p>
      )}
      {statusNotice && (
        <p role="status" className="banner">
          {statusNotice}
        </p>
      )}

      {/* Messages Window */}
      <div className="card flex h-[380px] flex-col justify-between border-[var(--hairline)] bg-surface p-4">
        <div className="flex-1 space-y-3 overflow-y-auto pr-1">
          {messages.length === 0 && (
            <p className="text-sm text-muted">
              No messages yet. Say hello when you feel ready—you never need to share your real name or location.
            </p>
          )}
          {messages.map((msg) => {
            const mine = msg.sender_role === actorRole;
            return (
              <div key={msg.id} className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm ${
                    mine
                      ? "bg-[var(--accent)] text-[var(--accent-contrast)]"
                      : "border border-line/25 bg-raised text-ink"
                  }`}
                >
                  <p>{msg.body}</p>
                </div>
                <span className="mt-1 text-[11px] text-muted">
                  {mine ? "You" : msg.sender_role} · {msg.sent_at?.slice(11, 16)}
                  {mine ? (msg.read_at ? " · Read" : " · Sent") : ""}
                </span>
              </div>
            );
          })}
          {otherTyping && <p className="text-xs italic text-muted">Typing…</p>}
          <div ref={endRef} />
        </div>

        <form onSubmit={onSendMessage} className="mt-3 flex gap-2 border-t border-line/15 pt-3">
          <input
            type="text"
            aria-label="Message text"
            maxLength={1000}
            disabled={locked}
            value={draft}
            onChange={(e) => onDraftChange(e.target.value)}
            placeholder={
              locked
                ? `Conversation is ${conversation?.status}`
                : "Write a text message (no images or files)…"
            }
            className="field flex-1"
          />
          <button type="submit" className="btn btn-primary shrink-0" disabled={locked || !draft.trim()}>
            Send
          </button>
        </form>
      </div>

      {/* Conversation Safety Controls */}
      <div className="flex flex-wrap gap-2">
        {!locked && (
          <button type="button" className="btn btn-ghost text-sm" onClick={() => onEndOrBlock(false)}>
            End conversation
          </button>
        )}
        {!asVolunteer && (
          <>
            {!locked && (
              <button type="button" className="btn btn-ghost text-sm" onClick={onSaveResumeCode}>
                Save my chat to another device
              </button>
            )}
            {!locked && (
              <button type="button" className="btn btn-ghost text-sm" onClick={() => onEndOrBlock(true)}>
                Block volunteer
              </button>
            )}
            <button type="button" className="btn btn-ghost text-sm" onClick={onReport}>
              Report volunteer
            </button>
            <button type="button" className="btn btn-exit text-sm" onClick={onDeleteNow}>
              End and delete this conversation
            </button>
          </>
        )}
      </div>
    </div>
  );
}
