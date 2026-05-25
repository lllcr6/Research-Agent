export function getSessionMessages(state, sessionId) {
  return state.messagesBySession[sessionId] || [];
}

export function setSessionMessages(state, sessionId, messages) {
  state.messagesBySession = {
    ...state.messagesBySession,
    [sessionId]: messages,
  };
}

export function appendSessionMessage(state, sessionId, message) {
  setSessionMessages(state, sessionId, [...getSessionMessages(state, sessionId), message]);
}

export function pendingSession(state, sessionId) {
  return state.pendingBySession[sessionId] || null;
}

export function setPendingSession(state, sessionId, pending) {
  if (pending) {
    state.pendingBySession = {
      ...state.pendingBySession,
      [sessionId]: pending,
    };
    return;
  }
  const next = { ...state.pendingBySession };
  delete next[sessionId];
  state.pendingBySession = next;
}

export function updateMessageInSession(state, sessionId, messageId, patch) {
  const messages = getSessionMessages(state, sessionId).map((message) =>
    message.id === messageId ? { ...message, ...patch } : message
  );
  setSessionMessages(state, sessionId, messages);
}

export function progressIsOpen(state, progressId, fallbackOpen = true) {
  if (Object.prototype.hasOwnProperty.call(state.progressOpenById, progressId)) {
    return Boolean(state.progressOpenById[progressId]);
  }
  return fallbackOpen;
}

export function setProgressIsOpen(state, progressId, isOpen) {
  state.progressOpenById = {
    ...state.progressOpenById,
    [progressId]: isOpen,
  };
}

export function activeSession(state) {
  return state.sessions.find((item) => item.id === state.activeSessionId) || null;
}

export function sessionLabel(session) {
  if (!session) return "No session selected";
  return session.name || session.id;
}

export function syncSessionSelection(state, saveActiveSessionId) {
  if (!state.sessions.length) {
    return;
  }
  if (!state.activeSessionId || !state.sessions.some((item) => item.id === state.activeSessionId)) {
    state.activeSessionId = state.sessions[0].id;
    saveActiveSessionId(state.activeSessionId);
  }
}
