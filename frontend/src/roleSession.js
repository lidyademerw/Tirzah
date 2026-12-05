const ROLE_KEY = "tirzah_role";

export function saveRole(token, role) {
  sessionStorage.setItem(ROLE_KEY, token);
  sessionStorage.setItem("tirzah_role_kind", role);
}

export function readRole() {
  return sessionStorage.getItem(ROLE_KEY) || "";
}
