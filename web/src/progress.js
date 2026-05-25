export function createProgressManager({
  api,
  state,
  getPendingSession,
  setPendingSession,
  setProgressIsOpen,
  updateProgressMessage,
  renderMessages,
  updateHeader,
  refreshComposerState,
  toast,
  onApprovalRequired,
}) {
  const progressTimers = {};

  function refreshVisibleSession(sessionId) {
    if (sessionId !== state.activeSessionId) {
      return;
    }
    renderMessages();
    updateHeader();
    refreshComposerState();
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
      const pending = getPendingSession(sessionId);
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

      if (serverProgress.approval_required) {
        onApprovalRequired?.(sessionId, serverProgress);
      }
      if (serverProgress.active) {
        updateProgressMessage(sessionId, pending.progressId, {
          ...serverProgress,
          active: true,
        });
        refreshVisibleSession(sessionId);
        setPendingSession(sessionId, {
          ...pending,
          status: serverProgress.status || "Working",
        });
        refreshVisibleSession(sessionId);
        return serverProgress;
      }

      setProgressIsOpen(pending.progressId, false);
      updateProgressMessage(sessionId, pending.progressId, {
        ...serverProgress,
        active: false,
      });
      setPendingSession(sessionId, null);
      refreshVisibleSession(sessionId);
      stopProgressPolling(sessionId);
      return serverProgress;
    } catch (error) {
      if (getPendingSession(sessionId)) {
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
      if (!getPendingSession(sessionId) && (!progress || (!progress.active && !progress.approval_required))) {
        stopProgressPolling(sessionId);
      }
    };
    progressTimers[sessionId] = window.setInterval(poll, 900);
    void poll();
  }

  return {
    refreshProgress,
    startProgressPolling,
    stopProgressPolling,
  };
}
