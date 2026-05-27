import { api } from "./src/api.js";
import { createMessageId, escapeHtml, formatTimestamp } from "./src/format.js";
import { loadActiveSessionId, saveActiveSessionId } from "./src/storage.js";
import {
  activeSession,
  appendSessionMessage,
  getSessionMessages,
  pendingSession,
  progressIsOpen,
  sessionLabel,
  setPendingSession,
  setProgressIsOpen,
  setSessionMessages,
  syncSessionSelection,
  updateMessageInSession,
} from "./src/state.js";
import { createProgressManager } from "./src/progress.js";
import { createActions } from "./src/actions.js";
import {
  refreshComposerState as refreshComposerStateUI,
  renderMessages as renderMessagesUI,
  renderModelOptions as renderModelOptionsUI,
  renderSessions as renderSessionsUI,
  setLoading as setLoadingUI,
  toast as showToast,
  updateHeader as updateHeaderUI,
} from "./src/ui.js";

const state = {
  sessions: [],
  settings: null,
  settingsTab: "ollama",
  activeSessionId: loadActiveSessionId(),
  messagesBySession: {},
  menuSessionId: null,
  renameSessionId: null,
  pendingBySession: {},
  approvalBySession: {},
  activeApprovalSessionId: null,
  progressOpenById: {},
  loading: false,
};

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
  sidebarModelStatus: document.getElementById("sidebar-model-status"),
  settingsBtn: document.getElementById("settings-btn"),
  contextMenu: document.getElementById("context-menu"),
  renameModal: document.getElementById("rename-modal"),
  renameForm: document.getElementById("rename-form"),
  renameInput: document.getElementById("rename-input"),
  renameCancelBtn: document.getElementById("rename-cancel-btn"),
  settingsModal: document.getElementById("settings-modal"),
  approvalModal: document.getElementById("approval-modal"),
  settingsCloseBtn: document.getElementById("settings-close-btn"),
  settingsSaveBtn: document.getElementById("settings-save-btn"),
  settingsTestBtn: document.getElementById("settings-test-btn"),
  settingsStatus: document.getElementById("settings-status"),
  settingsTabButtons: Array.from(document.querySelectorAll("[data-settings-tab]")),
  settingsPanelOllama: document.getElementById("settings-panel-ollama"),
  settingsPanelLlmApi: document.getElementById("settings-panel-llm-api"),
  ollamaBaseUrlInput: document.getElementById("ollama-base-url-input"),
  ollamaModelInput: document.getElementById("ollama-model-input"),
  ollamaModelHelp: document.getElementById("ollama-model-help"),
  apiBaseUrlInput: document.getElementById("api-base-url-input"),
  apiModelInput: document.getElementById("api-model-input"),
  apiModelSuggestions: document.getElementById("api-model-suggestions"),
  apiModelHelp: document.getElementById("api-model-help"),
  apiKeyInput: document.getElementById("api-key-input"),
  approvalSessionLabel: document.getElementById("approval-session-label"),
  approvalStatus: document.getElementById("approval-status"),
  approvalRequestedAt: document.getElementById("approval-requested-at"),
  approvalRequestList: document.getElementById("approval-request-list"),
  approvalApproveBtn: document.getElementById("approval-approve-btn"),
  approvalDenyBtn: document.getElementById("approval-deny-btn"),
  toastRegion: document.getElementById("toast-region"),
  findBibBtn: document.getElementById("find-bib-btn"),
  findFolderBtn: document.getElementById("find-folder-btn"),
  sendBtn: document.getElementById("send-btn"),
};

const getActiveSession = () => activeSession(state);
const getSessionMessagesForSession = (sessionId) => getSessionMessages(state, sessionId);
const getPendingSessionForSession = (sessionId) => pendingSession(state, sessionId);
const setSessionMessagesForSession = (sessionId, messages) => setSessionMessages(state, sessionId, messages);
const appendSessionMessageForSession = (sessionId, message) => appendSessionMessage(state, sessionId, message);
const setPendingSessionForSession = (sessionId, pending) => setPendingSession(state, sessionId, pending);
const progressIsOpenForSession = (progressId, fallbackOpen = true) => progressIsOpen(state, progressId, fallbackOpen);
const setProgressIsOpenForSession = (progressId, isOpen) => setProgressIsOpen(state, progressId, isOpen);

let actions;

const progressManager = createProgressManager({
  api,
  state,
  getPendingSession: getPendingSessionForSession,
  setPendingSession: setPendingSessionForSession,
  setProgressIsOpen: setProgressIsOpenForSession,
  updateProgressMessage,
  renderMessages,
  updateHeader,
  refreshComposerState,
  toast,
  onApprovalRequired: handleApprovalRequired,
});

function setLoading(flag, label = "Loading") {
  setLoadingUI(state, els, refreshComposerState, flag, label);
}

function toast(message, kind = "success") {
  showToast(els, message, kind);
}

function refreshComposerState() {
  refreshComposerStateUI(state, els, getActiveSession, getPendingSessionForSession);
}

function renderModelOptions(models, selectedModel = "") {
  renderModelOptionsUI(els, models, selectedModel);
}

function updateProgressMessage(sessionId, progressId, patch) {
  updateMessageInSession(state, sessionId, progressId, patch);
}

function updateHeader() {
  updateHeaderUI(
    state,
    els,
    getActiveSession,
    getPendingSessionForSession,
    sessionLabel,
    getSessionMessagesForSession,
    refreshComposerState
  );
}

function getCurrentApproval() {
  if (
    state.activeApprovalSessionId &&
    state.approvalBySession[state.activeApprovalSessionId]
  ) {
    return {
      sessionId: state.activeApprovalSessionId,
      approval: state.approvalBySession[state.activeApprovalSessionId],
    };
  }
  const [sessionId, approval] = Object.entries(state.approvalBySession)[0] || [];
  if (!sessionId || !approval) {
    return null;
  }
  return { sessionId, approval };
}

function renderApprovalModal() {
  const current = getCurrentApproval();
  if (!current) {
    els.approvalModal.hidden = true;
    return;
  }

  const session = state.sessions.find((item) => item.id === current.sessionId) || null;
  const approval = current.approval || {};
  const approvalItems = Array.isArray(approval.items) ? approval.items : [];

  els.approvalModal.hidden = false;
  els.approvalSessionLabel.textContent = sessionLabel(session);
  els.approvalStatus.textContent = approval.status || "Approval required";
  els.approvalRequestedAt.textContent = approval.created_at ? `Requested ${formatTimestamp(approval.created_at)}` : "";
  els.approvalRequestList.innerHTML = approvalItems.length
    ? approvalItems
        .map((item) => {
          const argumentsBlock = item.arguments
            ? `<pre class="approval-item__arguments">${escapeHtml(item.arguments)}</pre>`
            : '<div class="approval-item__arguments approval-item__arguments--empty">No arguments</div>';
          return `
            <article class="approval-item">
              <div class="approval-item__title">${escapeHtml(item.title || item.tool_name || "Tool call")}</div>
              ${argumentsBlock}
            </article>
          `;
        })
        .join("")
    : '<div class="approval-empty">No tool calls were captured for this request.</div>';
  els.approvalApproveBtn.disabled = false;
  els.approvalDenyBtn.disabled = false;
}

function setApprovalRequest(sessionId, approval) {
  if (!approval) {
    const next = { ...state.approvalBySession };
    delete next[sessionId];
    state.approvalBySession = next;
    if (state.activeApprovalSessionId === sessionId) {
      state.activeApprovalSessionId = Object.keys(next)[0] || null;
    }
    renderApprovalModal();
    return;
  }
  state.approvalBySession = {
    ...state.approvalBySession,
    [sessionId]: approval,
  };
  state.activeApprovalSessionId = sessionId;
  renderApprovalModal();
}

function clearApprovalRequest(sessionId) {
  setApprovalRequest(sessionId, null);
}

function handleApprovalRequired(sessionId, progress) {
  if (!progress?.approval_required) {
    return;
  }
  setApprovalRequest(sessionId, {
    approval_id: progress.approval_id || "",
    created_at: progress.approval_requested_at || progress.updated_at || "",
    status: progress.status || "Approval required",
    items: Array.isArray(progress.approval_items) ? progress.approval_items : [],
  });
}

function renderSessions() {
  renderSessionsUI(state, els, formatTimestamp, selectSession, openContextMenu);
}

function renderMessages() {
  renderMessagesUI(
    state,
    els,
    getActiveSession,
    getSessionMessagesForSession,
    getPendingSessionForSession,
    progressIsOpenForSession,
    setProgressIsOpenForSession,
    formatTimestamp,
    escapeHtml
  );
}

actions = createActions({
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
  setSessionMessages: setSessionMessagesForSession,
  appendSessionMessage: appendSessionMessageForSession,
  setPendingSession: setPendingSessionForSession,
  setProgressIsOpen: setProgressIsOpenForSession,
  setApprovalRequest,
  clearApprovalRequest,
  getCurrentApproval,
  sessionLabel,
  getActiveSession,
  renderModelOptions,
  progressManager,
  createMessageId,
});

function openContextMenu(sessionId, x, y) {
  return actions.openContextMenu(sessionId, x, y);
}

function closeContextMenu() {
  return actions.closeContextMenu();
}

function openRenameModal(sessionId) {
  return actions.openRenameModal(sessionId);
}

function closeRenameModal() {
  return actions.closeRenameModal();
}

function loadSessions() {
  return actions.loadSessions();
}

function loadSettings() {
  return actions.loadSettings();
}

function openSettingsModal() {
  return actions.openSettingsModal();
}

function closeSettingsModal() {
  return actions.closeSettingsModal();
}

function setSettingsTab(tab) {
  return actions.setSettingsTab(tab);
}

function approveApproval() {
  return actions.approvePendingApproval();
}

function denyApproval() {
  return actions.denyPendingApproval();
}

function loadMessages(sessionId) {
  return actions.loadMessages(sessionId);
}

function selectSession(sessionId) {
  return actions.selectSession(sessionId);
}

function createSession() {
  return actions.createSession();
}

function renameActiveSession(name) {
  return actions.renameActiveSession(name);
}

function copySessionId(sessionId) {
  return actions.copySessionId(sessionId);
}

function deleteChat(sessionId) {
  return actions.deleteChat(sessionId);
}

function sendMessage(content) {
  return actions.sendMessage(content);
}

function findBibFile() {
  return actions.findBibFile();
}

function findFolder() {
  return actions.findFolder();
}

function saveSettings() {
  return actions.saveSettings();
}

function testConnection() {
  return actions.testConnection();
}

els.newChatBtn.addEventListener("click", createSession);
els.findBibBtn.addEventListener("click", findBibFile);
els.findFolderBtn.addEventListener("click", findFolder);
els.composerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(els.composerInput.value);
});
els.renameForm.addEventListener("submit", (event) => {
  event.preventDefault();
  renameActiveSession(els.renameInput.value.trim());
});
els.renameCancelBtn.addEventListener("click", closeRenameModal);
els.settingsBtn.addEventListener("click", openSettingsModal);
els.settingsCloseBtn.addEventListener("click", closeSettingsModal);
els.settingsSaveBtn.addEventListener("click", saveSettings);
els.settingsTestBtn.addEventListener("click", testConnection);
els.approvalApproveBtn.addEventListener("click", approveApproval);
els.approvalDenyBtn.addEventListener("click", denyApproval);
for (const button of els.settingsTabButtons) {
  button.addEventListener("click", () => setSettingsTab(button.dataset.settingsTab));
}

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
  if (event.target === els.settingsModal.querySelector(".modal__backdrop")) {
    closeSettingsModal();
  }
});

document.addEventListener("keydown", (event) => {
  if (!els.approvalModal.hidden) {
    return;
  }
  if (event.key === "Escape") {
    closeContextMenu();
    closeRenameModal();
    closeSettingsModal();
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
      const pending = getPendingSessionForSession(state.activeSessionId);
      if (pending && pending.progressId) {
        progressManager.startProgressPolling(state.activeSessionId);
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
