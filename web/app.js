const PLACEHOLDER_SESSIONS = [
  { id: "chat_1", name: "chat_1", message_count: 0, updated_at: "", placeholder: true },
  { id: "chat_2", name: "chat_2", message_count: 0, updated_at: "", placeholder: true },
];

const state = {
  sessions: [],
  settings: null,
  activeSessionId: localStorage.getItem("paper-research.active-session") || null,
  messagesBySession: {},
  menuSessionId: null,
  renameSessionId: null,
  pendingBySession: {},
  progressOpenById: {},
  loading: false,
};

const progressTimers = {};

const els = {
  sessionList: document.getElementById("session-list"),
  sessionCount: document.getElementById("session-count"),
  newChatBtn: document.getElementById("new-chat-btn"),
  messageList: document.getElementById("message-list"),
  composerForm: document.getElementById("composer-form"),
  composerInput: document.getElementById("composer-input"),
  composerStatus: document.getElementById("composer-status"),
  composerBanner: document.getElementById("composer-banner"),
  chatTitle: document.getElementById("chat-title"),
  chatSubtitle: document.getElementById("chat-subtitle"),
  modelPill: document.getElementById("model-pill"),
  sessionPill: document.getElementById("session-pill"),
  contextMenu: document.getElementById("context-menu"),
  renameModal: document.getElementById("rename-modal"),
  renameForm: document.getElementById("rename-form"),
  renameInput: document.getElementById("rename-input"),
  renameCancelBtn: document.getElementById("rename-cancel-btn"),
  toastRegion: document.getElementById("toast-region"),
  baseUrlInput: document.getElementById("base-url-input"),
  modelSelect: document.getElementById("model-select"),
  saveSettingsBtn: document.getElementById("save-settings-btn"),
  testConnectionBtn: document.getElementById("test-connection-btn"),
  settingsStatus: document.getElementById("settings-status"),
  sendBtn: document.getElementById("send-btn"),
};

function setLoading(flag, label = "Loading") {
  state.loading = flag;
  els.composerStatus.textContent = flag ? label : "Ready";
  els.composerStatus.className = flag ? "composer-status spinner" : "composer-status";
  refreshComposerState();
  els.newChatBtn.disabled = flag;
  els.saveSettingsBtn.disabled = flag;
  els.testConnectionBtn.disabled = flag;
}

function toast(message, kind = "success") {
  const node = document.createElement("div");
  node.className = `toast toast--${kind}`;
  node.textContent = message;
  els.toastRegion.appendChild(node);
  window.setTimeout(() => {
    node.style.opacity = "0";
    node.style.transform = "translateY(6px)";
    node.style.transition = "opacity 0.2s ease, transform 0.2s ease";
  }, 2200);
  window.setTimeout(() => node.remove(), 2600);
}

function getSessionMessages(sessionId) {
  return state.messagesBySession[sessionId] || [];
}

function setSessionMessages(sessionId, messages) {
  state.messagesBySession = {
    ...state.messagesBySession,
    [sessionId]: messages,
  };
  if (sessionId === state.activeSessionId) {
    renderMessages();
    updateHeader();
    refreshComposerState();
  }
}

function appendSessionMessage(sessionId, message) {
  setSessionMessages(sessionId, [...getSessionMessages(sessionId), message]);
}

function pendingSession(sessionId) {
  return state.pendingBySession[sessionId] || null;
}

function setPendingSession(sessionId, pending) {
  if (pending) {
    state.pendingBySession = {
      ...state.pendingBySession,
      [sessionId]: pending,
    };
  } else {
    const next = { ...state.pendingBySession };
    delete next[sessionId];
    state.pendingBySession = next;
  }
  if (sessionId === state.activeSessionId) {
    updateHeader();
    refreshComposerState();
    renderMessages();
  }
}

function refreshComposerState() {
  const active = activeSession();
  const pending = active ? pendingSession(active.id) : null;
  const isBlocked = Boolean(state.loading || pending);
  els.sendBtn.disabled = isBlocked || !active;
  els.composerStatus.textContent = pending ? pending.status : state.loading ? "Loading" : "Ready";
  els.composerStatus.className = pending || state.loading ? "composer-status spinner" : "composer-status";
}

function renderModelOptions(models, selectedModel = "") {
  const existingSelection = selectedModel || els.modelSelect.value;
  els.modelSelect.innerHTML = "";
  if (!models.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No local models found";
    option.disabled = true;
    option.selected = true;
    els.modelSelect.appendChild(option);
    els.modelSelect.disabled = true;
    return;
  }

  els.modelSelect.disabled = false;
  for (const name of models) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    els.modelSelect.appendChild(option);
  }
  if (existingSelection && models.includes(existingSelection)) {
    els.modelSelect.value = existingSelection;
  } else {
    els.modelSelect.selectedIndex = 0;
  }
}

function updateMessageInSession(sessionId, messageId, patch) {
  const messages = getSessionMessages(sessionId).map((message) =>
    message.id === messageId ? { ...message, ...patch } : message
  );
  setSessionMessages(sessionId, messages);
}

function updateProgressMessage(sessionId, progressId, patch) {
  updateMessageInSession(sessionId, progressId, patch);
}

function progressIsOpen(progressId, fallbackOpen = true) {
  if (Object.prototype.hasOwnProperty.call(state.progressOpenById, progressId)) {
    return Boolean(state.progressOpenById[progressId]);
  }
  return fallbackOpen;
}

function setProgressIsOpen(progressId, isOpen) {
  state.progressOpenById = {
    ...state.progressOpenById,
    [progressId]: isOpen,
  };
}

function stopProgressPolling(sessionId) {
  const timerId = progressTimers[sessionId];
  if (timerId) {
    window.clearInterval(timerId);
    delete progressTimers[sessionId];
  }
}

async function refreshProgress(sessionId) {
  try {
    const pending = pendingSession(sessionId);
    const turnId = pending?.turnId || "";
    const data = await api(`/api/sessions/${encodeURIComponent(sessionId)}/messages`);
    const messages = data.messages || [];
    if (!pending?.progressId) {
      return messages.find((message) => message.type === "progress" && message.turn_id === turnId) || null;
    }

    const serverProgress =
      messages.find((message) => message.id === pending.progressId) ||
      messages.find((message) => message.type === "progress" && message.turn_id === turnId) ||
      null;
    if (!serverProgress) {
      return null;
    }

    const isPlaceholderProgress =
      !serverProgress.active &&
      !serverProgress.events?.length &&
      !serverProgress.final_output &&
      !serverProgress.error &&
      (!serverProgress.status || serverProgress.status === "Idle");
    if (isPlaceholderProgress) {
      return serverProgress;
    }

    updateProgressMessage(sessionId, pending.progressId, {
      ...serverProgress,
      active: Boolean(serverProgress.active),
    });
    if (serverProgress.active) {
      setPendingSession(sessionId, {
        ...pending,
        status: serverProgress.status || "Working",
      });
      return serverProgress;
    }

    setPendingSession(sessionId, null);
    stopProgressPolling(sessionId);
    return serverProgress;
  } catch (error) {
    if (pendingSession(sessionId)) {
      return null;
    }
    if (sessionId === state.activeSessionId) {
      toast(error.message, "error");
    }
    return null;
  }
}

function startProgressPolling(sessionId) {
  stopProgressPolling(sessionId);
  const poll = async () => {
    const progress = await refreshProgress(sessionId);
    if (!pendingSession(sessionId) && (!progress || !progress.active)) {
      stopProgressPolling(sessionId);
    }
  };
  progressTimers[sessionId] = window.setInterval(poll, 900);
  void poll();
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  const isJson = (response.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await response.json() : await response.text();
  if (!response.ok) {
    const message = isJson ? data.error || response.statusText : response.statusText;
    throw new Error(message);
  }
  return data;
}

function sessionLabel(session) {
  if (!session) return "No session selected";
  return session.name || session.id;
}

function formatTimestamp(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function createMessageId(prefix) {
  if (window.crypto && typeof window.crypto.randomUUID === "function") {
    return `${prefix}-${window.crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function syncSessionSelection() {
  if (!state.sessions.length) {
    return;
  }
  if (!state.activeSessionId || !state.sessions.some((item) => item.id === state.activeSessionId)) {
    state.activeSessionId = state.sessions[0].id;
    localStorage.setItem("paper-research.active-session", state.activeSessionId);
  }
}

function activeSession() {
  return state.sessions.find((item) => item.id === state.activeSessionId) || null;
}

function updateHeader() {
  const session = activeSession();
  const pending = session ? pendingSession(session.id) : null;
  els.chatTitle.textContent = session ? sessionLabel(session) : "No session selected";
  els.chatSubtitle.textContent = session
    ? pending
      ? `Session ID ${session.id} · assistant is working`
      : `Session ID ${session.id} · ${getSessionMessages(session.id).filter((message) => message.type !== "progress").length} message${
          getSessionMessages(session.id).filter((message) => message.type !== "progress").length === 1 ? "" : "s"
        }`
    : "Choose a chat to continue or start a new one.";
  els.sessionPill.textContent = session ? session.id : "Session";
  els.modelPill.textContent = state.settings?.model ? `Model: ${state.settings.model}` : "Model";
  els.composerBanner.textContent = session
    ? pending
      ? `You are chatting in ${sessionLabel(session)}. The assistant is still working, but you can switch sessions anytime.`
      : `You are chatting in ${sessionLabel(session)}. Right-click a session for rename, copy, and delete actions.`
    : "Ask for papers, ask for follow-up edits, or request downloads.";
  refreshComposerState();
}

function renderSessions() {
  const sessions = state.sessions.length ? state.sessions : PLACEHOLDER_SESSIONS;
  els.sessionCount.textContent = String(state.sessions.length);
  els.sessionList.innerHTML = "";

  if (!state.sessions.length) {
    const empty = document.createElement("div");
    empty.className = "session-empty";
    empty.textContent = "No saved chats yet. Use New Chat to create the first session.";
    els.sessionList.appendChild(empty);
  }

  for (const session of sessions) {
    const item = document.createElement("button");
    item.className = `session-card${session.id === state.activeSessionId ? " session-card--active" : ""}`;
    item.type = "button";
    item.dataset.sessionId = session.id;
    if (session.placeholder) {
      item.disabled = true;
    }
    item.innerHTML = `
      <div class="session-card__title">
        <span>${session.name}</span>
      </div>
      <div class="session-card__meta">
        <span>${session.placeholder ? "Placeholder" : session.id}</span>
        <span>${session.placeholder ? "Use New Chat" : formatTimestamp(session.updated_at) || "No activity yet"}</span>
      </div>
    `;
    item.addEventListener("click", () => selectSession(session.id));
    item.addEventListener("contextmenu", (event) => {
      event.preventDefault();
      if (session.placeholder) return;
      openContextMenu(session.id, event.clientX, event.clientY);
    });
    els.sessionList.appendChild(item);
  }
}

function renderMessages() {
  const session = activeSession();
  els.messageList.innerHTML = "";
  if (!session) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = "<strong>Pick a session</strong><br />Messages will appear here as chat bubbles.";
    els.messageList.appendChild(empty);
    return;
  }
  const messages = getSessionMessages(session.id);
  if (!messages.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = `<strong>${sessionLabel(session)}</strong><br />No messages yet. Send the first prompt to get started.`;
    els.messageList.appendChild(empty);
    return;
  }

  for (const message of messages) {
    if (message.type === "progress") {
      const detailsOpen = progressIsOpen(message.id, message.active !== false);
      const events = Array.isArray(message.events) ? message.events : [];
      const eventItems = events.length
        ? `<ul class="progress-events">${events
            .map((event) => {
              const title = escapeHtml(event.title || "");
              const detail = event.detail ? `<div class="progress-event__detail">${escapeHtml(event.detail)}</div>` : "";
              const meta = event.created_at
                ? `<div class="progress-event__meta">${escapeHtml(formatTimestamp(event.created_at))}</div>`
                : "";
              return `
                <li class="progress-event progress-event--${escapeHtml(event.level || "info")}">
                  <div class="progress-event__title">${title}</div>
                  ${detail}
                  ${meta}
                </li>
              `;
            })
            .join("")}</ul>`
        : "";
      const errorBlock = message.error ? `<div class="progress-error">${escapeHtml(message.error)}</div>` : "";
      const finalOutputBlock =
        message.final_output && message.active === false
          ? `<div class="progress-final"><strong>Final output</strong><div>${escapeHtml(message.final_output)}</div></div>`
          : "";
      const card = document.createElement("article");
      card.className = `message message--assistant message--progress${message.active ? " message--progress--live" : ""}`;
      const summaryLabel = detailsOpen ? "expanded" : "collapsed";
      card.innerHTML = `
        <details ${detailsOpen ? "open" : ""}>
          <summary>
            <span>Thinking / progress</span>
            <span class="progress-summary">${escapeHtml(summaryLabel)}</span>
          </summary>
          <div class="progress-body">
            <div class="progress-status">${escapeHtml(message.status || (message.active ? "Working" : "Completed"))}</div>
            ${errorBlock}
            ${eventItems}
            ${finalOutputBlock}
          </div>
        </details>
      `;
      const details = card.querySelector("details");
      if (details) {
        details.addEventListener("toggle", () => {
          setProgressIsOpen(message.id, details.open);
        });
      }
      els.messageList.appendChild(card);
      continue;
    }
    const row = document.createElement("article");
    row.className = `message message--${message.role}`;
    row.innerHTML = `
      <div class="message__bubble">${escapeHtml(message.content || "")}</div>
      <div class="message__meta">${message.role === "user" ? "You" : "Assistant"} · ${formatTimestamp(message.created_at)}</div>
    `;
    els.messageList.appendChild(row);
  }

  els.messageList.scrollTop = els.messageList.scrollHeight;
}

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function openContextMenu(sessionId, x, y) {
  state.menuSessionId = sessionId;
  els.contextMenu.hidden = false;
  const rect = els.contextMenu.getBoundingClientRect();
  const maxX = Math.max(12, window.innerWidth - rect.width - 12);
  const maxY = Math.max(12, window.innerHeight - rect.height - 12);
  els.contextMenu.style.left = `${Math.min(x, maxX)}px`;
  els.contextMenu.style.top = `${Math.min(y, maxY)}px`;
}

function closeContextMenu() {
  state.menuSessionId = null;
  els.contextMenu.hidden = true;
}

function openRenameModal(sessionId) {
  const session = state.sessions.find((item) => item.id === sessionId);
  if (!session) return;
  state.renameSessionId = sessionId;
  els.renameInput.value = session.name || session.id;
  els.renameModal.hidden = false;
  window.setTimeout(() => els.renameInput.focus(), 0);
}

function closeRenameModal() {
  state.renameSessionId = null;
  els.renameModal.hidden = true;
}

async function loadSessions() {
  const data = await api("/api/sessions");
  state.sessions = data.sessions || [];
  syncSessionSelection();
  renderSessions();
  updateHeader();
}

async function loadSettings() {
  const data = await api("/api/settings");
  state.settings = data;
  els.baseUrlInput.value = data.base_url || "";
  renderModelOptions(data.available_models || [], data.model || "");
  els.settingsStatus.textContent = data.connection?.ok ? "Connected" : "Needs attention";
  els.settingsStatus.style.color = data.connection?.ok ? "var(--accent)" : "var(--danger)";
  renderSessions();
  updateHeader();
}

async function loadMessages(sessionId) {
  const data = await api(`/api/sessions/${encodeURIComponent(sessionId)}/messages`);
  setSessionMessages(sessionId, data.messages || []);
  state.sessions = state.sessions.map((session) =>
    session.id === sessionId ? { ...session, ...data.session } : session
  );
  renderSessions();
  updateHeader();
  await refreshProgress(sessionId);
}

async function selectSession(sessionId) {
  state.activeSessionId = sessionId;
  localStorage.setItem("paper-research.active-session", sessionId);
  renderSessions();
  updateHeader();
  setLoading(true, "Loading chat");
  try {
    await loadMessages(sessionId);
    const pending = pendingSession(sessionId);
    if (pending && pending.progressId) {
      startProgressPolling(sessionId);
    }
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setLoading(false);
  }
}

async function createSession() {
  if (state.loading) return;
  setLoading(true, "Creating session");
  try {
    const data = await api("/api/sessions", {
      method: "POST",
      body: JSON.stringify({}),
    });
    const session = data.session;
    state.sessions = [session, ...state.sessions.filter((item) => item.id !== session.id)];
    state.activeSessionId = session.id;
    localStorage.setItem("paper-research.active-session", session.id);
    renderSessions();
    updateHeader();
    await loadMessages(session.id);
    toast(`Created ${session.name}`);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setLoading(false);
  }
}

async function renameActiveSession(name) {
  const sessionId = state.renameSessionId;
  if (!sessionId) return;
  setLoading(true, "Renaming session");
  try {
    const data = await api(`/api/sessions/${encodeURIComponent(sessionId)}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    });
    const updated = data.session;
    state.sessions = state.sessions.map((session) => (session.id === updated.id ? updated : session));
    renderSessions();
    updateHeader();
    toast(`Renamed to ${updated.name}`);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setLoading(false);
    closeRenameModal();
  }
}

async function copySessionId(sessionId) {
  try {
    await navigator.clipboard.writeText(sessionId);
    toast(`Copied ${sessionId}`);
  } catch (error) {
    toast("Clipboard access failed", "error");
  }
}

async function deleteChat(sessionId) {
  const session = state.sessions.find((item) => item.id === sessionId);
  const label = sessionLabel(session);
  if (!window.confirm(`Delete "${label}"? This cannot be undone.`)) {
    return;
  }
  setLoading(true, "Deleting session");
  try {
    await api(`/api/sessions/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
    });
    setPendingSession(sessionId, null);
    delete state.messagesBySession[sessionId];
    stopProgressPolling(sessionId);
    state.sessions = state.sessions.filter((item) => item.id !== sessionId);
    if (state.activeSessionId === sessionId) {
      state.activeSessionId = state.sessions[0]?.id || null;
      if (state.activeSessionId) {
        localStorage.setItem("paper-research.active-session", state.activeSessionId);
      } else {
        localStorage.removeItem("paper-research.active-session");
      }
    }
    renderSessions();
    updateHeader();
    renderMessages();
    toast(`Deleted ${label}`);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setLoading(false);
    closeContextMenu();
  }
}

async function sendMessage(content) {
  const session = activeSession();
  if (!session) {
    toast("Create a session first.", "error");
    return;
  }
  const outgoing = content.trim();
  if (!outgoing) {
    return;
  }
  const createdAt = new Date().toISOString();
  const turnId = createMessageId("turn");
  const progressId = `progress-${turnId}`;
  const userMessage = {
    id: createMessageId("user"),
    role: "user",
    content: outgoing,
    created_at: createdAt,
  };
  const progressMessage = {
    id: progressId,
    role: "assistant",
    type: "progress",
    turn_id: turnId,
    status: "Queued request",
    note: "Visible model and tool activity for this turn.",
    events: [
      {
        kind: "user_prompt",
        title: "Queued request",
        detail: outgoing,
        created_at: createdAt,
        level: "info",
      },
    ],
    final_output: "",
    error: "",
    active: true,
    open: true,
    created_at: createdAt,
  };
  appendSessionMessage(session.id, userMessage);
  appendSessionMessage(session.id, progressMessage);
  setProgressIsOpen(progressId, true);
  setPendingSession(session.id, {
    progressId,
    turnId,
    status: "Queued request",
  });
  els.composerInput.value = "";
  renderMessages();
  updateHeader();
  refreshComposerState();

  startProgressPolling(session.id);
  try {
    const data = await api(`/api/sessions/${encodeURIComponent(session.id)}/messages`, {
      method: "POST",
      body: JSON.stringify({ content: outgoing, turn_id: turnId }),
    });
    setSessionMessages(session.id, data.messages || []);
    state.sessions = state.sessions.map((item) => (item.id === session.id ? data.session : item));
    renderSessions();
    updateHeader();
    await refreshProgress(session.id);
    toast("Response ready");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setPendingSession(session.id, null);
    await refreshProgress(session.id);
    stopProgressPolling(session.id);
  }
}

async function saveSettings() {
  setLoading(true, "Saving settings");
  try {
    const data = await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({
        base_url: els.baseUrlInput.value.trim(),
        model: els.modelSelect.value.trim(),
      }),
    });
    state.settings = data;
    els.settingsStatus.textContent = data.connection?.ok ? "Connected" : "Saved";
    els.settingsStatus.style.color = data.connection?.ok ? "var(--accent)" : "var(--muted)";
    renderModelOptions(data.available_models || [], data.model || els.modelSelect.value);
    updateHeader();
    toast("Settings saved");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setLoading(false);
  }
}

async function testConnection() {
  setLoading(true, "Testing connection");
  try {
    const data = await api("/api/settings/test", { method: "POST" });
    state.settings = { ...state.settings, ...data };
    els.settingsStatus.textContent = data.ok ? "Connected" : "Unreachable";
    els.settingsStatus.style.color = data.ok ? "var(--accent)" : "var(--danger)";
    renderModelOptions(data.available_models || [], data.model || els.modelSelect.value);
    toast(data.ok ? "Connection looks good" : "Connection could not be verified", data.ok ? "success" : "error");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setLoading(false);
  }
}

els.newChatBtn.addEventListener("click", createSession);
els.composerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(els.composerInput.value);
});
els.renameForm.addEventListener("submit", (event) => {
  event.preventDefault();
  renameActiveSession(els.renameInput.value.trim());
});
els.renameCancelBtn.addEventListener("click", closeRenameModal);
els.saveSettingsBtn.addEventListener("click", saveSettings);
els.testConnectionBtn.addEventListener("click", testConnection);

els.contextMenu.addEventListener("click", async (event) => {
  const action = event.target.closest("button")?.dataset.action;
  if (!action || !state.menuSessionId) return;
  const sessionId = state.menuSessionId;
  closeContextMenu();
  if (action === "rename") {
    openRenameModal(sessionId);
  }
  if (action === "copy") {
    await copySessionId(sessionId);
  }
  if (action === "delete") {
    await deleteChat(sessionId);
  }
});

document.addEventListener("click", (event) => {
  if (!els.contextMenu.hidden && !event.target.closest("#context-menu")) {
    closeContextMenu();
  }
  if (event.target === els.renameModal.querySelector(".modal__backdrop")) {
    closeRenameModal();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeContextMenu();
    closeRenameModal();
  }
});

window.addEventListener("resize", () => {
  if (els.contextMenu.hidden) return;
  closeContextMenu();
});

async function bootstrap() {
  setLoading(true, "Loading workspace");
  try {
    await Promise.all([loadSessions(), loadSettings()]);
    if (!state.sessions.length) {
      renderMessages();
      updateHeader();
    } else if (state.activeSessionId) {
      await loadMessages(state.activeSessionId);
      const pending = pendingSession(state.activeSessionId);
      if (pending && pending.progressId) {
        startProgressPolling(state.activeSessionId);
      }
    }
  } catch (error) {
    toast(error.message, "error");
    renderMessages();
  } finally {
    setLoading(false);
  }
}

bootstrap();
