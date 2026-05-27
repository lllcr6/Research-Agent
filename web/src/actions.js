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
  setApprovalRequest,
  clearApprovalRequest,
  getCurrentApproval,
  sessionLabel,
  getActiveSession,
  progressManager,
  createMessageId,
}) {
  function setSettingsStatus(message, kind = "neutral") {
    els.settingsStatus.textContent = message;
    if (kind === "success") {
      els.settingsStatus.style.color = "var(--accent)";
    } else if (kind === "error") {
      els.settingsStatus.style.color = "var(--danger)";
    } else {
      els.settingsStatus.style.color = "var(--muted)";
    }
  }

  function getSettingsTab() {
    return state.settingsTab || state.settings?.backend || "ollama";
  }

  function setSettingsTab(tab) {
    const nextTab = tab === "ollama" ? "ollama" : "llm_api";
    state.settingsTab = nextTab;
    for (const button of els.settingsTabButtons) {
      const isActive = button.dataset.settingsTab === nextTab;
      button.setAttribute("aria-selected", String(isActive));
    }
    if (els.settingsPanelOllama) {
      els.settingsPanelOllama.hidden = nextTab !== "ollama";
    }
    if (els.settingsPanelLlmApi) {
      els.settingsPanelLlmApi.hidden = nextTab !== "llm_api";
    }
  }

  function getSettingsPayload() {
    const backend = getSettingsTab();
    const payload = {
      backend,
      ollama_base_url: els.ollamaBaseUrlInput.value.trim(),
      ollama_model: els.ollamaModelInput.value.trim(),
      api_base_url: els.apiBaseUrlInput.value.trim(),
      api_model: els.apiModelInput.value.trim(),
      api_key: els.apiKeyInput.value.trim(),
    };
    if (backend === "ollama") {
      payload.base_url = payload.ollama_base_url;
      payload.model = payload.ollama_model;
    } else {
      payload.base_url = payload.api_base_url;
      payload.model = payload.api_model;
    }
    return payload;
  }

  function populateModelSelect(select, models, selectedModel, { fallbackWhenEmpty = false } = {}) {
    const availableModels = Array.isArray(models) ? models.map((item) => String(item).trim()).filter(Boolean) : [];
    const currentSelection = String(selectedModel || select.value || "").trim();
    const options = availableModels.slice();
    if (!options.length && fallbackWhenEmpty && currentSelection) {
      options.push(currentSelection);
    }

    select.innerHTML = "";
    if (!options.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "";
      option.selected = true;
      select.appendChild(option);
      select.disabled = false;
      return;
    }

    select.disabled = false;
    for (const modelName of options) {
      const option = document.createElement("option");
      option.value = modelName;
      option.textContent = modelName;
      select.appendChild(option);
    }

    select.value = currentSelection && options.includes(currentSelection) ? currentSelection : options[0];
  }

  function populateModelOptions(listElement, models) {
    if (!listElement) {
      return;
    }
    const availableModels = Array.isArray(models) ? models.map((item) => String(item).trim()).filter(Boolean) : [];
    listElement.innerHTML = "";
    for (const modelName of availableModels) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "model-suggestion";
      button.textContent = modelName;
      button.addEventListener("click", () => {
        els.apiModelInput.value = modelName;
        els.apiModelInput.focus();
      });
      listElement.appendChild(button);
    }
  }

  function setApiModelHelp(message) {
    if (!els.apiModelHelp) {
      return;
    }
    els.apiModelHelp.textContent = message || "You can type a model name manually if the list is empty.";
  }

  function setOllamaModelHelp(message) {
    if (!els.ollamaModelHelp) {
      return;
    }
    els.ollamaModelHelp.textContent = message || "Select a local model for Ollama.";
  }

  function appendComposerText(text) {
    const current = els.composerInput.value;
    const separator = current && !/\s$/.test(current) ? " " : "";
    els.composerInput.value = `${current}${separator}${text}`;
    els.composerInput.focus();
    const end = els.composerInput.value.length;
    els.composerInput.setSelectionRange(end, end);
  }

  function populateSettingsForm(data) {
    const settings = data || {};
    const activeBackend = settings.active_backend || settings.backend || "ollama";
    els.ollamaBaseUrlInput.value = settings.ollama_base_url || settings.base_url || "";
    const ollamaModels = settings.ollama_available_models || (activeBackend === "ollama" ? settings.available_models || [] : []);
    populateModelSelect(
      els.ollamaModelInput,
      ollamaModels,
      settings.ollama_model || (activeBackend === "ollama" ? settings.model : "") || "",
      { fallbackWhenEmpty: false }
    );
    els.apiBaseUrlInput.value = settings.api_base_url || "";
    const apiModels = settings.api_available_models || (activeBackend === "llm_api" ? settings.available_models || [] : []);
    populateModelOptions(els.apiModelSuggestions, apiModels);
    els.apiModelInput.value = settings.api_model || (activeBackend === "llm_api" ? settings.model : "") || "";
    els.apiKeyInput.value = settings.api_key || "";
    setSettingsTab(settings.backend || "ollama");
    if (settings.connection?.ok) {
      setSettingsStatus("Connected", "success");
    } else if (settings.connection?.message) {
      setSettingsStatus(settings.connection.message, "error");
    } else if (settings.connection) {
      setSettingsStatus("Needs attention", "error");
    } else {
      setSettingsStatus("Idle", "neutral");
    }
    if (apiModels.length) {
      setApiModelHelp(`Loaded ${apiModels.length} model${apiModels.length === 1 ? "" : "s"}. You can still type a model name manually.`);
    } else {
      setApiModelHelp("No models available. Check api_base_url and api_key, or type a model name manually.");
    }
    if (ollamaModels.length) {
      setOllamaModelHelp(`Loaded ${ollamaModels.length} local model${ollamaModels.length === 1 ? "" : "s"}.`);
    } else {
      setOllamaModelHelp("No local Ollama models available. Check ollama_base_url and make sure you have pulled a model locally.");
    }
  }

  function focusSettingsField() {
    const tab = getSettingsTab();
    const input = tab === "ollama" ? els.ollamaBaseUrlInput : els.apiBaseUrlInput;
    window.setTimeout(() => input.focus(), 0);
  }

  function openSettingsModal() {
    populateSettingsForm(state.settings || {});
    els.settingsModal.hidden = false;
    focusSettingsField();
  }

  function closeSettingsModal() {
    els.settingsModal.hidden = true;
    state.settingsTab = state.settings?.backend || state.settingsTab || "ollama";
  }

  function syncSessionFromResponse(sessionId, data) {
    if (Array.isArray(data.messages)) {
      setSessionMessages(sessionId, data.messages);
    }
    if (data.session) {
      state.sessions = state.sessions.map((session) => (session.id === sessionId ? data.session : session));
    }
    renderSessions();
    renderMessages();
    updateHeader();
    if (data.approval_required && data.approval) {
      setApprovalRequest(sessionId, data.approval);
    } else {
      clearApprovalRequest(sessionId);
    }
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

  async function pickComposerPath(kind) {
    if (state.loading) {
      return;
    }
    const label = kind === "folder" ? "folder" : ".bib file";
    try {
      const data = await api("/api/file-picker", {
        method: "POST",
        body: JSON.stringify({ kind }),
      });
      if (!data?.path) {
        return;
      }
      appendComposerText(data.path);
    } catch (error) {
      toast(`Could not select ${label}: ${error.message}`, "error");
    }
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
    populateSettingsForm(data);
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
    const activeProgress = [...(data.messages || [])]
      .reverse()
      .find((message) => message.type === "progress" && (message.active || message.approval_required));
    if (activeProgress) {
      setPendingSession(sessionId, {
        progressId: activeProgress.id,
        turnId: activeProgress.turn_id,
        status: activeProgress.status || "Working",
      });
      if (activeProgress.approval_required && activeProgress.approval_id) {
        setApprovalRequest(sessionId, {
          approval_id: activeProgress.approval_id,
          created_at: activeProgress.approval_requested_at || activeProgress.updated_at || "",
          status: activeProgress.status || "Approval required",
          items: Array.isArray(activeProgress.approval_items) ? activeProgress.approval_items : [],
        });
      } else {
        clearApprovalRequest(sessionId);
      }
      progressManager.startProgressPolling(sessionId);
    }
    await progressManager.refreshProgress(sessionId);
  }

  async function respondToApproval(action) {
    const currentApproval = getCurrentApproval();
    if (!currentApproval) {
      toast("No approval request is open.", "error");
      return;
    }

    const { sessionId, approval } = currentApproval;
    if (!approval?.approval_id) {
      toast("Approval request is missing its identifier.", "error");
      return;
    }

    setLoading(true, action === "approve" ? "Approving tool call" : "Denying tool call");
    try {
      const data = await api(
        `/api/sessions/${encodeURIComponent(sessionId)}/approvals/${encodeURIComponent(approval.approval_id)}`,
        {
          method: "POST",
          body: JSON.stringify({ action }),
        }
      );
      syncSessionFromResponse(sessionId, data);
      await progressManager.refreshProgress(sessionId);
      toast(action === "approve" ? "Tool call approved" : "Tool call denied", "success");
    } catch (error) {
      toast(error.message, "error");
    } finally {
      setLoading(false);
    }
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
      clearApprovalRequest(sessionId);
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
    let approvalRequired = false;
    try {
      const data = await api(`/api/sessions/${encodeURIComponent(session.id)}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: outgoing, turn_id: turnId }),
      });
      approvalRequired = Boolean(data.approval_required);
      syncSessionFromResponse(session.id, data);
      await progressManager.refreshProgress(session.id);
      if (!approvalRequired) {
        toast("Response ready");
      }
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function findBibFile() {
    await pickComposerPath("bib");
  }

  async function findFolder() {
    await pickComposerPath("folder");
  }

  async function saveSettings() {
    setLoading(true, "Saving settings");
    try {
      const payload = getSettingsPayload();
      const data = await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.settings = data;
      populateSettingsForm(data);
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
      const data = await api("/api/settings/test", {
        method: "POST",
        body: JSON.stringify(getSettingsPayload()),
      });
      const backend = data.backend || getSettingsTab();
      state.settings = {
        ...(state.settings || {}),
        ...data,
        ...(backend === "ollama"
          ? { ollama_available_models: data.available_models || [] }
          : { api_available_models: data.available_models || [] }),
      };
      setSettingsStatus(data.ok ? "Connected" : "Unreachable", data.ok ? "success" : "error");
      populateSettingsForm(state.settings);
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
    findBibFile,
    findFolder,
    saveSettings,
    testConnection,
    openSettingsModal,
    closeSettingsModal,
    setSettingsTab,
    openContextMenu,
    closeContextMenu,
    openRenameModal,
    closeRenameModal,
    approvePendingApproval: () => respondToApproval("approve"),
    denyPendingApproval: () => respondToApproval("deny"),
  };
}
