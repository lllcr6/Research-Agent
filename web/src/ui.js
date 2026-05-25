export function toast(els, message, kind = "success") {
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

export function setLoading(state, els, refreshComposerState, flag, label = "Loading") {
  state.loading = flag;
  els.composerStatus.textContent = flag ? label : "Ready";
  els.composerStatus.className = flag ? "composer-status spinner" : "composer-status";
  refreshComposerState();
  els.newChatBtn.disabled = flag;
  if (els.settingsBtn) {
    els.settingsBtn.disabled = flag;
  }
  if (els.settingsSaveBtn) {
    els.settingsSaveBtn.disabled = flag;
  }
  if (els.settingsTestBtn) {
    els.settingsTestBtn.disabled = flag;
  }
}

export function renderModelOptions(els, models, selectedModel = "") {
  if (!els.modelSelect) {
    return;
  }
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

export function refreshComposerState(state, els, activeSession, pendingSession) {
  const active = activeSession();
  const pending = active ? pendingSession(active.id) : null;
  const isBlocked = Boolean(state.loading || pending);
  els.sendBtn.disabled = isBlocked || !active;
  els.composerStatus.textContent = pending ? pending.status : state.loading ? "Loading" : "Ready";
  els.composerStatus.className = pending || state.loading ? "composer-status spinner" : "composer-status";
}

export function updateHeader(
  state,
  els,
  activeSession,
  pendingSession,
  sessionLabel,
  getSessionMessages,
  refreshComposerState
) {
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
  if (els.sidebarModelStatus) {
    els.sidebarModelStatus.textContent = state.settings?.model ? `Model: ${state.settings.model}` : "Model: -";
  }
  els.composerBanner.textContent = session
    ? pending
      ? `You are chatting in ${sessionLabel(session)}. The assistant is still working, but you can switch sessions anytime.`
      : `You are chatting in ${sessionLabel(session)}. Right-click a session for rename, copy, and delete actions.`
    : "Ask for papers, ask for follow-up edits, or request downloads.";
  refreshComposerState();
}

export function renderSessions(
  state,
  els,
  placeholderSessions,
  formatTimestamp,
  selectSession,
  openContextMenu
) {
  const sessions = state.sessions.length ? state.sessions : placeholderSessions;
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

export function renderMessages(
  state,
  els,
  activeSession,
  getSessionMessages,
  pendingSession,
  progressIsOpen,
  setProgressIsOpen,
  formatTimestamp,
  escapeHtml,
) {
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
    empty.innerHTML = `<strong>${session.name || session.id}</strong><br />No messages yet. Send the first prompt to get started.`;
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
          </div>
        </details>
      `;
      const details = card.querySelector("details");
      if (details) {
        details.addEventListener("toggle", () => {
          setProgressIsOpen(message.id, details.open);
          const summaryState = card.querySelector(".progress-summary");
          if (summaryState) {
            summaryState.textContent = details.open ? "expanded" : "collapsed";
          }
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
