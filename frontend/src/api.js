import { clearRemembered } from "./theme/themeStore";
import { clearPlace } from "./location/placeMemory";

// The browser keeps only a session id. It never sends a name, a phone number,
// a story, or a file. Links are posted to one endpoint and then forgotten here.

function readCookie(name) {
  if (typeof document === "undefined") return "";
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

async function request(path, options = {}) {
  const csrf = readCookie("tirzah_csrf");
  const seekerTok = sessionStorage.getItem("tirzah_seeker_token") || "";
  const headers = {
    "Content-Type": "application/json",
    ...(csrf ? { "X-CSRF-Token": csrf } : {}),
    ...(seekerTok ? { "X-Seeker-Token": seekerTok } : {}),
    ...(options.headers || {}),
  };
  const response = await fetch(path, {
    credentials: "include",
    ...options,
    headers,
  });
  if (!response.ok) {
    const error = new Error("request");
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) return null;
  return response.json();
}

export function createSession(lang) {
  return request("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ channel: "web", lang }),
  });
}

export function readSession(id) {
  return request(`/api/sessions/${id}`);
}

export function guide(id, body) {
  return request(`/api/sessions/${id}/guide`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function act(id, action) {
  return request(`/api/sessions/${id}/actions`, {
    method: "POST",
    body: JSON.stringify(action),
  });
}

export function wipe(id) {
  return request(`/api/sessions/${id}`, { method: "DELETE", keepalive: true });
}

export function meta() {
  return request("/api/meta");
}

export function locales(lang) {
  return request(`/api/locales/${lang}`);
}

export function content(id, lang) {
  return request(`/api/content/${encodeURIComponent(id)}?lang=${lang}`);
}

export function legalGuideResources() {
  return request("/api/legal-guide/resources");
}

export function askLegalGuide(body) {
  return request("/api/legal-guide", { method: "POST", body: JSON.stringify(body) });
}

export function clearLegalGuideConversation(id) {
  return request(`/api/legal-guide/${encodeURIComponent(id)}`, {
    method: "DELETE",
    keepalive: true,
  });
}

export function ussd(sessionRef, latest, lang) {
  return request("/api/ussd", {
    method: "POST",
    body: JSON.stringify({ session_ref: sessionRef, latest, lang }),
  });
}

export function sms(sessionRef, keyword, lang) {
  return request("/api/sms", {
    method: "POST",
    body: JSON.stringify({ session_ref: sessionRef, keyword, lang }),
  });
}

export function referral(code, token) {
  return roleAuth(`/api/referrals/${encodeURIComponent(code)}`, token);
}

export function services(params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== "" && value != null) query.set(key, String(value));
  });
  const suffix = query.toString();
  return request(suffix ? `/api/services?${suffix}` : "/api/services");
}

export function searchServices(body) {
  return request("/api/services/search", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function emergencyContact() {
  return request("/api/emergency");
}

export function areas() {
  return request("/api/areas");
}

export function areaOutline(name) {
  return request(`/api/areas/outline?name=${encodeURIComponent(name)}`);
}

export function reportListing(id) {
  return request(`/api/services/${id}/report`, { method: "POST", body: "{}" });
}

export function checkLink(url) {
  return request("/api/guardian/link-check", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
}

export function connectDirectory() {
  return request("/api/connect");
}

export function connectApply(body) {
  return request("/api/connect/applications", { method: "POST", body: JSON.stringify(body) });
}

export function connectRequest(body) {
  return request("/api/connect/requests", { method: "POST", body: JSON.stringify(body) });
}

export function connectWithdraw(id, sessionId) {
  return request(`/api/connect/requests/${id}/withdraw`, {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId }),
  });
}

export function connectReport(body) {
  return request("/api/connect/reports", { method: "POST", body: JSON.stringify(body) });
}

function connectAuth(path, token, options = {}) {
  return request(path, {
    ...options,
    headers: { "X-Connect-Token": token, ...(options.headers || {}) },
  });
}

export function connectDeskLogin(displayName, password) {
  return request("/api/connect/desk/login", {
    method: "POST",
    body: JSON.stringify({ display_name: displayName, password }),
  });
}

export function connectDesk(token) {
  return connectAuth("/api/connect/desk", token);
}

export function connectAvailability(token, availability) {
  return connectAuth("/api/connect/desk/availability", token, {
    method: "POST",
    body: JSON.stringify({ availability }),
  });
}

export function connectDecideRequest(token, id, accept) {
  return connectAuth(`/api/connect/desk/requests/${id}/${accept ? "accept" : "decline"}`, token, { method: "POST" });
}

export function connectAdminLogin(password) {
  return request("/api/connect/admin/login", {
    method: "POST",
    body: JSON.stringify({ password }),
  });
}

export function connectAdmin(token) {
  return connectAuth("/api/connect/admin", token);
}

export function connectReview(token, id, approve) {
  return connectAuth(`/api/connect/admin/applications/${id}`, token, {
    method: "POST",
    body: JSON.stringify({ approve }),
  });
}

export function connectSuspend(token, id, suspended) {
  return connectAuth(`/api/connect/admin/supporters/${id}`, token, {
    method: "POST",
    body: JSON.stringify({ suspended }),
  });
}

export function connectCloseReport(token, id) {
  return connectAuth(`/api/connect/admin/reports/${id}/close`, token, { method: "POST" });
}

function roleAuth(path, token, options = {}) {
  return request(path, {
    ...options,
    headers: { "X-Role-Token": token, ...(options.headers || {}) },
  });
}

export function roleDemo() {
  return request("/api/roles/demo");
}

export function roleDemoEnter(kind) {
  return request("/api/roles/demo", { method: "POST", body: JSON.stringify({ kind }) });
}

export function roleLogin(handle, password) {
  return request("/api/roles/login", { method: "POST", body: JSON.stringify({ handle, password }) });
}

export function roleApply(body) {
  return request("/api/roles/volunteers", { method: "POST", body: JSON.stringify(body) });
}

export function roleMe(token) {
  return roleAuth("/api/roles/me", token);
}

export function roleMyRequests(token) {
  return roleAuth("/api/roles/me/requests", token);
}

export function roleSendRequest(token, body) {
  return roleAuth("/api/roles/me/requests", token, { method: "POST", body: JSON.stringify(body) });
}

export function roleWithdraw(token, id) {
  return roleAuth(`/api/roles/me/requests/${id}/withdraw`, token, { method: "POST" });
}

export function roleVolunteer(token) {
  return roleAuth("/api/roles/volunteer", token);
}

export function roleVolunteerStatus(token) {
  return roleAuth("/api/roles/volunteer/status", token);
}

export function roleVolunteerAvailability(token, availability) {
  return roleAuth("/api/roles/volunteer/availability", token, {
    method: "POST",
    body: JSON.stringify({ availability }),
  });
}

export function roleVolunteerDecide(token, id, accept) {
  return roleAuth(`/api/roles/volunteer/requests/${id}/${accept ? "accept" : "decline"}`, token, { method: "POST" });
}

export function roleAdmin(token) {
  return roleAuth("/api/roles/admin", token);
}

export function roleReview(token, id, approve) {
  return roleAuth(`/api/roles/admin/applications/${id}`, token, {
    method: "POST",
    body: JSON.stringify({ approve }),
  });
}

export function roleSuspend(token, id) {
  return roleAuth(`/api/roles/admin/accounts/${id}/suspend`, token, { method: "POST" });
}

export async function quickExit(sessionId) {
  // One click, no confirm dialog: a dialog can trap the person on the page.
  // This asks the service to delete the session. It does not erase history.
  try {
    if (sessionId) {
      await fetch(`/api/sessions/${sessionId}`, { method: "DELETE", keepalive: true });
    }
  } catch {
    // The page still leaves. The note on screen already says this is a request.
  }
  sessionStorage.removeItem("tirzah_session");
  sessionStorage.removeItem("tirzah_seeker_token");
  sessionStorage.removeItem("tirzah_connect_desk");
  sessionStorage.removeItem("tirzah_connect_admin");
  sessionStorage.removeItem("tirzah_volunteer_token");
  sessionStorage.removeItem("tirzah_vol_access");
  sessionStorage.removeItem("tirzah_vol_refresh");
  sessionStorage.removeItem("tirzah_adm_access");
  sessionStorage.removeItem("tirzah_adm_refresh");
  sessionStorage.removeItem("tirzah_role");
  sessionStorage.removeItem("tirzah_role_kind");
  clearRemembered();
  clearPlace();
  window.location.replace("https://www.bbc.com/weather");
}

function authHeader(token) {
  if (!token) return {};
  return token.includes(".") ? { Authorization: `Bearer ${token}` } : { "X-Volunteer-Token": token };
}

export async function solvePowChallenge() {
  const { challenge, difficulty_prefix = "00" } = await request("/api/auth/challenge");
  if (!window?.crypto?.subtle) return { pow_challenge: challenge, pow_solution: "0" };
  const enc = new TextEncoder();
  for (let i = 0; i < 20000; i += 1) {
    const sol = String(i);
    const buf = await window.crypto.subtle.digest("SHA-256", enc.encode(`${challenge}:${sol}`));
    const hex = Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
    if (hex.startsWith(difficulty_prefix)) {
      return { pow_challenge: challenge, pow_solution: sol };
    }
  }
  return { pow_challenge: challenge, pow_solution: "0" };
}

export function createSeekerAuthSession(nickname = "") {
  return request("/api/auth/seeker/session", {
    method: "POST",
    body: JSON.stringify({ nickname }),
  });
}

export function getSeekerAuthMe() {
  return request("/api/auth/seeker/me");
}

export function createSeekerResumeCode() {
  return request("/api/auth/seeker/resume-code", { method: "POST", body: "{}" });
}

export function useSeekerResumeCode(resumeCode, nickname = "") {
  return request("/api/auth/seeker/resume", {
    method: "POST",
    body: JSON.stringify({ resume_code: resumeCode, nickname }),
  });
}

export function endAndDeleteSeekerSession() {
  return request("/api/auth/seeker/end-delete", { method: "POST", body: "{}" });
}

export function authLogin(emailOrPhone, password) {
  return request("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email_or_phone: emailOrPhone, password }),
  });
}

export function authVerifyMfa(mfaTicket, code) {
  return request("/api/auth/mfa/verify", {
    method: "POST",
    body: JSON.stringify({ mfa_ticket: mfaTicket, code }),
  });
}

export function authRefresh(refreshToken = null) {
  return request("/api/auth/refresh", {
    method: "POST",
    body: JSON.stringify(refreshToken ? { refresh_token: refreshToken } : {}),
  });
}

export function authLogout(refreshToken = null) {
  return request("/api/auth/logout", {
    method: "POST",
    body: JSON.stringify(refreshToken ? { refresh_token: refreshToken } : {}),
  });
}

export function authLogoutAll(accessToken) {
  return request("/api/auth/logout-all", {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: "{}",
  });
}

// TIRZAH Connect v2 API helpers
export function listConnectVolunteers(params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== "" && v != null && v !== false) query.set(k, String(v));
  });
  const suffix = query.toString();
  return request(suffix ? `/api/connect/volunteers?${suffix}` : "/api/connect/volunteers");
}

export function matchConnectVolunteers(body) {
  return request("/api/connect/match", { method: "POST", body: JSON.stringify(body) });
}

export function createConnectContactRequest(body) {
  return request("/api/connect/requests", { method: "POST", body: JSON.stringify(body) });
}

export function respondConnectRequest(requestId, accept, volunteerToken) {
  return request(`/api/connect/requests/${encodeURIComponent(requestId)}/respond`, {
    method: "POST",
    headers: authHeader(volunteerToken),
    body: JSON.stringify({ accept }),
  });
}

export function revealConnectContact(requestId, sessionId) {
  return request(`/api/connect/requests/${encodeURIComponent(requestId)}/contact`, {
    headers: sessionId ? { "X-Session-Id": sessionId } : {},
  });
}

export function createConnectConversation(body) {
  return request("/api/connect/conversations", { method: "POST", body: JSON.stringify(body) });
}

export function fetchConnectMessages(conversationId, { sessionId, volunteerToken } = {}) {
  const headers = authHeader(volunteerToken);
  if (sessionId) headers["X-Session-Id"] = sessionId;
  return request(`/api/connect/conversations/${encodeURIComponent(conversationId)}/messages`, { headers });
}

export function sendConnectMessage(conversationId, body, { sessionId, volunteerToken } = {}) {
  const headers = authHeader(volunteerToken);
  if (sessionId) headers["X-Session-Id"] = sessionId;
  return request(`/api/connect/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers,
    body: JSON.stringify({ body, session_id: sessionId || null }),
  });
}

export function endConnectConversation(conversationId, { sessionId, volunteerToken, blockVolunteer = false } = {}) {
  const headers = authHeader(volunteerToken);
  if (sessionId) headers["X-Session-Id"] = sessionId;
  return request(`/api/connect/conversations/${encodeURIComponent(conversationId)}/end`, {
    method: "POST",
    headers,
    body: JSON.stringify({ session_id: sessionId || null, block_volunteer: blockVolunteer }),
  });
}

export function deleteConnectConversation(conversationId, sessionId) {
  return request(`/api/connect/conversations/${encodeURIComponent(conversationId)}`, {
    method: "DELETE",
    headers: sessionId ? { "X-Session-Id": sessionId } : {},
    keepalive: true,
  });
}

export function registerConnectVolunteer(body) {
  return request("/api/volunteers/register", { method: "POST", body: JSON.stringify(body) });
}

export function getVolunteerDashboard(volunteerToken) {
  return request("/api/volunteers/me", { headers: authHeader(volunteerToken) });
}

export function patchVolunteerDashboard(volunteerToken, body) {
  return request("/api/volunteers/me", {
    method: "PATCH",
    headers: authHeader(volunteerToken),
    body: JSON.stringify(body),
  });
}

function connectAdminHeaders(token) {
  if (!token) return {};
  if (token.includes(".")) return { Authorization: `Bearer ${token}` };
  return token.startsWith("adm") || !token.includes("-") ? { "X-Connect-Token": token } : { "X-Role-Token": token, "X-Connect-Token": token };
}

export function getAdminVolunteers(token) {
  return request("/api/admin/volunteers", { headers: connectAdminHeaders(token) });
}

export function patchAdminVolunteer(token, id, body) {
  return request(`/api/admin/volunteers/${id}`, {
    method: "PATCH",
    headers: connectAdminHeaders(token),
    body: JSON.stringify(body),
  });
}

export function freezeAdminConversation(token, conversationId) {
  return request(`/api/admin/conversations/${encodeURIComponent(conversationId)}/freeze`, {
    method: "POST",
    headers: connectAdminHeaders(token),
  });
}

export function adminInspectReportedMessages(token, conversationId) {
  return request(`/api/admin/conversations/${encodeURIComponent(conversationId)}/messages`, {
    headers: connectAdminHeaders(token),
  });
}
