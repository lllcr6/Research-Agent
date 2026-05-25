export function createActions({
  api,
  state,
  els,
  toast,
  setLoading,
  renderSessions,
  updateHeader,
  renderMessages,
  refreshComposerState,
  saveActiveSessionId,
  syncSessionSelection,
  setSessionMessages,
  appendSessionMessage,
  setPendingSession,
  setProgressIsOpen,
  sessionLabel,
  getActiveSession,
  renderModelOptions,
  progressManager,
  createMessageId,
}) {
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
    syncSessionSelection(state, saveActiveSessionId);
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
    return data;
  }

  async function loadMessages(sessionId) {
    const data = await api(`/api/sessions/${encodeURIComponent(sessionId)}/messages`);
    setSessionMessages(sessionId, data.messages || []);
    state.sessions = state.sessions.map((session) =>
      session.id === sessionId ? { ...session, ...data.session } : session
    );
    renderSessions();
    renderMessages();
    updateHeader();
    await progressManager.refreshProgress(sessionId);
  }

  async function selectSession(sessionId) {
    state.activeSessionId = sessionId;
    saveActiveSessionId(sessionId);
    renderSessions();
    updateHeader();
    setLoading(true, "Loading chat");
    try {
      await loadMessages(sessionId);
      const pending = state.pendingBySession[sessionId] || null;
      if (pending && pending.progressId) {
        progressManager.startProgressPolling(sessionId);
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
      saveActiveSessionId(session.id);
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
      setSessionMessages(sessionId, []);
      delete state.messagesBySession[sessionId];
      progressManager.stopProgressPolling(sessionId);
      state.sessions = state.sessions.filter((item) => item.id !== sessionId);
      if (state.activeSessionId === sessionId) {
        state.activeSessionId = state.sessions[0]?.id || null;
        if (state.activeSessionId) {
          saveActiveSessionId(state.activeSessionId);
        } else {
          saveActiveSessionId(null);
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
    const session = getActiveSession();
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

    progressManager.startProgressPolling(session.id);
    try {
      const data = await api(`/api/sessions/${encodeURIComponent(session.id)}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: outgoing, turn_id: turnId }),
      });
      setSessionMessages(session.id, data.messages || []);
      state.sessions = state.sessions.map((item) => (item.id === session.id ? data.session : item));
      renderSessions();
      updateHeader();
      await progressManager.refreshProgress(session.id);
      toast("Response ready");
    } catch (error) {
      toast(error.message, "error");
    } finally {
      setPendingSession(session.id, null);
      await progressManager.refreshProgress(session.id);
      progressManager.stopProgressPolling(session.id);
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
      renderSessions();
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
      renderSessions();
      toast(data.ok ? "Connection looks good" : "Connection could not be verified", data.ok ? "success" : "error");
    } catch (error) {
      toast(error.message, "error");
    } finally {
      setLoading(false);
    }
  }

  return {
    loadSessions,
    loadSettings,
    loadMessages,
    selectSession,
    createSession,
    renameActiveSession,
    copySessionId,
    deleteChat,
    sendMessage,
    saveSettings,
    testConnection,
    openContextMenu,
    closeContextMenu,
    openRenameModal,
    closeRenameModal,
  };
}
