import { clearRemembered } from "./theme/themeStore";
import { clearPlace } from "./location/placeMemory";

// The browser keeps only a session id. It never sends a name, a phone number,
// a story, or a file. Links are posted to one endpoint and then forgotten here.

async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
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
  sessionStorage.removeItem("tirzah_connect_desk");
  sessionStorage.removeItem("tirzah_connect_admin");
  sessionStorage.removeItem("tirzah_role");
  sessionStorage.removeItem("tirzah_role_kind");
  clearRemembered();
  clearPlace();
  window.location.replace("https://www.bbc.com/weather");
}
