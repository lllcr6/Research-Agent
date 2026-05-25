const ACTIVE_SESSION_KEY = "paper-research.active-session";

export function loadActiveSessionId() {
  return localStorage.getItem(ACTIVE_SESSION_KEY) || null;
}

export function saveActiveSessionId(sessionId) {
  if (sessionId) {
    localStorage.setItem(ACTIVE_SESSION_KEY, sessionId);
    return;
  }
  localStorage.removeItem(ACTIVE_SESSION_KEY);
}
