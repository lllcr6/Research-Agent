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

const PLACEHOLDER_SESSIONS = [
  { id: "chat_1", name: "chat_1", message_count: 0, updated_at: "", placeholder: true },
  { id: "chat_2", name: "chat_2", message_count: 0, updated_at: "", placeholder: true },
];

const state = {
  sessions: [],
  settings: null,
  activeSessionId: loadActiveSessionId(),
  messagesBySession: {},
  menuSessionId: null,
  renameSessionId: null,
  pendingBySession: {},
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
  updateProgressMessage,
  renderMessages,
  updateHeader,
  refreshComposerState,
  toast,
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

function renderSessions() {
  renderSessionsUI(state, els, PLACEHOLDER_SESSIONS, formatTimestamp, selectSession, openContextMenu);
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

function saveSettings() {
  return actions.saveSettings();
}

function testConnection() {
  return actions.testConnection();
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
