(() => {
  const MAX_CHARS = 1000;
  const state = {
    chats: [],
    activeChatId: null,
    sending: false,
    view: "console",
    lastFocusEl: null,
  };

  const els = {
    consoleView: document.getElementById("console-view"),
    dashboardView: document.getElementById("dashboard-view"),
    mobilePaneTabs: document.getElementById("mobile-pane-tabs"),
    navTabs: document.querySelectorAll(".nav-tab"),
    mobileTabs: document.querySelectorAll(".mobile-tab"),
    themeToggle: document.getElementById("theme-toggle"),
    sunIcon: document.getElementById("theme-icon-sun"),
    moonIcon: document.getElementById("theme-icon-moon"),
    newChatBtn: document.getElementById("new-chat-btn"),
    chatList: document.getElementById("chat-list"),
    activeChatTitle: document.getElementById("active-chat-title"),
    activeChatMeta: document.getElementById("active-chat-meta"),
    messagesContainer: document.getElementById("messages-container"),
    emptyChatState: document.getElementById("empty-chat-state"),
    messagesList: document.getElementById("messages-list"),
    approvalBanner: document.getElementById("approval-banner"),
    approvalBannerDetail: document.getElementById("approval-banner-detail"),
    reopenModalBtn: document.getElementById("reopen-modal-btn"),
    errorBanner: document.getElementById("error-banner"),
    errorBannerText: document.getElementById("error-banner-text"),
    dismissErrorBtn: document.getElementById("dismiss-error-btn"),
    composerForm: document.getElementById("composer-form"),
    messageInput: document.getElementById("message-input"),
    charCounter: document.getElementById("char-counter"),
    sendBtn: document.getElementById("send-btn"),
    sendBtnLabel: document.getElementById("send-btn-label"),
    guardrailBadge: document.getElementById("guardrail-badge"),
    mobileGuardrailPill: document.getElementById("mobile-guardrail-pill"),
    toolStepsList: document.getElementById("tool-steps-list"),
    contextCardBody: document.getElementById("context-card-body"),
    refreshDashboardBtn: document.getElementById("refresh-dashboard-btn"),
    dashboardError: document.getElementById("dashboard-error"),
    summaryCards: document.getElementById("summary-cards"),
    logsTbody: document.getElementById("logs-tbody"),
    modalBackdrop: document.getElementById("approval-modal-backdrop"),
    modal: document.getElementById("approval-modal"),
    modalCloseBtn: document.getElementById("modal-close-btn"),
    modalOrderId: document.getElementById("modal-order-id"),
    modalSku: document.getElementById("modal-sku"),
    modalReason: document.getElementById("modal-reason"),
    modalAmount: document.getElementById("modal-amount"),
    modalEligibilityNote: document.getElementById("modal-eligibility-note"),
    rejectReasonInput: document.getElementById("reject-reason-input"),
    modalValidationError: document.getElementById("modal-validation-error"),
    approveBtn: document.getElementById("approve-btn"),
    rejectBtn: document.getElementById("reject-btn"),
  };

  function formatTime(isoOrDate) {
    const d = isoOrDate ? new Date(isoOrDate) : new Date();
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function activeChat() {
    return state.chats.find((c) => c.id === state.activeChatId) || null;
  }

  // Theme handling (system preference + toggle)
  function applyTheme(theme) {
    if (theme === "dark" || theme === "light") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    const isDark =
      theme === "dark" ||
      (!theme && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    els.sunIcon.classList.toggle("hidden", isDark);
    els.moonIcon.classList.toggle("hidden", !isDark);
  }

  function initTheme() {
    const saved = localStorage.getItem("qb_theme");
    applyTheme(saved);
    els.themeToggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      const systemDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      const next = current ? (current === "dark" ? "light" : "dark") : systemDark ? "light" : "dark";
      localStorage.setItem("qb_theme", next);
      applyTheme(next);
    });
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = data.detail || "Sorry, something went wrong. Try again.";
      throw new Error(msg);
    }
    return data;
  }

  async function createNewChat() {
    try {
      hideError();
      const data = await apiJson("/api/chats", { method: "POST" });
      const chat = {
        id: data.thread_id,
        title: "New chat",
        createdAt: data.created_at,
        messages: [],
        toolSteps: [],
        context: { order: null, ticket: null },
        guardrail: { status: "normal", blocked_count: 0, flagged: false, ticket_id: null },
        pendingApproval: null,
      };
      state.chats.unshift(chat);
      state.activeChatId = chat.id;
      setMobilePane("chat");
      renderAll();
      els.messageInput.focus();
    } catch {
      showError("Sorry, could not start a new chat. Try again.");
    }
  }

  function showError(msg) {
    els.errorBannerText.textContent = msg;
    els.errorBanner.classList.remove("hidden");
  }

  function hideError() {
    els.errorBanner.classList.add("hidden");
  }

  function setView(view) {
    state.view = view;
    const isConsole = view === "console";
    els.consoleView.classList.toggle("hidden", !isConsole);
    els.mobilePaneTabs.classList.toggle("hidden", !isConsole);
    els.dashboardView.classList.toggle("hidden", isConsole);
    els.navTabs.forEach((tab) => {
      const active = tab.dataset.view === view;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-pressed", String(active));
    });
    if (!isConsole) {
      loadDashboard();
    }
  }

  function setMobilePane(pane) {
    els.consoleView.dataset.activePane = pane;
    els.mobileTabs.forEach((tab) => {
      const active = tab.dataset.pane === pane;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
    });
  }

  function renderChatList() {
    els.chatList.textContent = "";
    state.chats.forEach((chat) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chat-item" + (chat.id === state.activeChatId ? " is-active" : "");
      btn.setAttribute("role", "listitem");

      const title = document.createElement("span");
      title.className = "chat-item-title";
      title.textContent = chat.title;

      const time = document.createElement("span");
      time.className = "chat-item-time";
      time.textContent = formatTime(chat.createdAt);

      btn.appendChild(title);
      btn.appendChild(time);
      btn.addEventListener("click", () => {
        state.activeChatId = chat.id;
        setMobilePane("chat");
        renderAll();
      });
      els.chatList.appendChild(btn);
    });
  }

  function renderMessages() {
    const chat = activeChat();
    els.messagesList.textContent = "";
    if (!chat) return;

    els.activeChatTitle.textContent = chat.title;
    els.activeChatMeta.textContent = state.sending
      ? "Copilot is checking..."
      : chat.pendingApproval
      ? "Waiting for staff approval"
      : `Chat ${chat.id.slice(0, 8)}`;

    els.emptyChatState.classList.toggle("hidden", chat.messages.length > 0);
    chat.messages.forEach((msg) => {
      const row = document.createElement("div");
      row.className = `msg-row is-${msg.role}`;

      const bubble = document.createElement("div");
      bubble.className = "msg-bubble";
      bubble.setAttribute("dir", "auto");
      bubble.textContent = msg.text;

      const time = document.createElement("span");
      time.className = "msg-time";
      time.textContent = msg.time;

      row.appendChild(bubble);
      row.appendChild(time);
      els.messagesList.appendChild(row);
    });

    if (chat.pendingApproval) {
      const p = chat.pendingApproval;
      els.approvalBannerDetail.textContent = `Order ${p.order_id}, SKU ${p.sku} (Rs ${p.amount})`;
      els.approvalBanner.classList.remove("hidden");
    } else {
      els.approvalBanner.classList.add("hidden");
    }

    els.messagesContainer.scrollTop = els.messagesContainer.scrollHeight;
  }

  function renderGuardrailBadge(guardrail) {
    const targets = [els.guardrailBadge, els.mobileGuardrailPill];
    let cls = "badge badge-normal";
    let label = "Normal";
    if (guardrail.status === "flagged") {
      cls = "badge badge-flagged";
      label = `Chat flagged, ticket ${guardrail.ticket_id || "created"}`;
    } else if (guardrail.status === "warning") {
      cls = "badge badge-warning";
      label = `Blocked messages: ${guardrail.blocked_count}/3 strikes`;
    }
    targets.forEach((el) => {
      el.className = cls;
      el.textContent = label;
    });
  }

  function renderToolSteps(steps) {
    els.toolStepsList.textContent = "";
    if (!steps.length && !state.sending) {
      const li = document.createElement("li");
      li.className = "muted-empty";
      li.textContent = "No tool calls yet in this chat.";
      els.toolStepsList.appendChild(li);
      return;
    }

    steps.forEach((step) => {
      const li = document.createElement("li");
      li.className = "tool-step";
      const icon = document.createElement("span");
      if (step.status === "running") {
        icon.className = "spinner";
      } else if (step.status === "waiting") {
        icon.className = "step-wait";
        icon.textContent = "⏸";
      } else {
        icon.className = "step-tick";
        icon.textContent = "✓";
      }
      const name = document.createElement("span");
      name.textContent = step.name;
      li.appendChild(icon);
      li.appendChild(name);
      els.toolStepsList.appendChild(li);
    });

    if (state.sending) {
      const li = document.createElement("li");
      li.className = "tool-step";
      const spin = document.createElement("span");
      spin.className = "spinner";
      const label = document.createElement("span");
      label.textContent = "Working...";
      li.appendChild(spin);
      li.appendChild(label);
      els.toolStepsList.appendChild(li);
    }
  }

  function renderContextCard(context) {
    els.contextCardBody.textContent = "";
    const hasOrder = context && context.order;
    const hasTicket = context && context.ticket;
    if (!hasOrder && !hasTicket) {
      const p = document.createElement("p");
      p.className = "muted-empty";
      p.textContent = "Orders or tickets found by the copilot will appear here.";
      els.contextCardBody.appendChild(p);
      return;
    }
    if (hasOrder) {
      const o = context.order;
      const box = document.createElement("div");
      box.className = "context-block";
      const h = document.createElement("h3");
      h.textContent = `Order ${o.order_id}`;
      const p1 = document.createElement("p");
      p1.textContent = `Status: ${o.status} • Area: ${o.area || "-"}`;
      const p2 = document.createElement("p");
      p2.textContent = `Total: Rs ${o.total} • Items: ${(o.items || []).length}`;
      box.appendChild(h);
      box.appendChild(p1);
      box.appendChild(p2);
      els.contextCardBody.appendChild(box);
    }
    if (hasTicket) {
      const t = context.ticket;
      const box = document.createElement("div");
      box.className = "context-block";
      const h = document.createElement("h3");
      h.textContent = `Ticket ${t.ticket_id}`;
      const p1 = document.createElement("p");
      p1.textContent = `${t.category || ""} • Priority: ${t.priority || ""}`;
      const p2 = document.createElement("p");
      p2.textContent = t.summary || "";
      box.appendChild(h);
      box.appendChild(p1);
      box.appendChild(p2);
      els.contextCardBody.appendChild(box);
    }
  }

  function renderAll() {
    const chat = activeChat();
    renderChatList();
    renderMessages();
    if (chat) {
      renderGuardrailBadge(chat.guardrail);
      renderToolSteps(chat.toolSteps);
      renderContextCard(chat.context);
    }
    updateComposerState();
  }

  function updateComposerState() {
    const len = els.messageInput.value.length;
    els.charCounter.textContent = `${len.toLocaleString()} / 1,000`;
    els.charCounter.classList.toggle("is-over", len > MAX_CHARS);
    const chat = activeChat();
    const blockedByApproval = Boolean(chat && chat.pendingApproval);
    els.sendBtn.disabled = state.sending || blockedByApproval || len === 0;
    els.sendBtnLabel.textContent = state.sending ? "Sending..." : "Send";
  }

  async function sendMessage(text) {
    const chat = activeChat();
    if (!chat || state.sending || chat.pendingApproval) return;
    hideError();

    const trimmed = text.trim();
    if (!trimmed) return;

    if (chat.title === "New chat") {
      chat.title = trimmed.slice(0, 32);
    }
    chat.messages.push({ role: "customer", text, time: formatTime() });
    els.messageInput.value = "";
    state.sending = true;
    renderAll();

    try {
      const data = await apiJson(`/api/chats/${chat.id}/messages`, {
        method: "POST",
        body: JSON.stringify({ message: text }),
      });
      chat.toolSteps = chat.toolSteps.concat(data.tool_steps || []);
      chat.guardrail = data.guardrail || chat.guardrail;
      chat.context = data.context || chat.context;

      if (data.status === "approval_required") {
        chat.pendingApproval = data.pending_approval;
        chat.messages.push({
          role: "system",
          text: `Waiting for staff approval for refund on ${data.pending_approval.order_id} (${data.pending_approval.sku}, Rs ${data.pending_approval.amount}).`,
          time: formatTime(),
        });
        openApprovalModal(data.pending_approval);
      } else {
        chat.messages.push({
          role: "copilot",
          text: data.reply || "Sorry, something went wrong. Try again.",
          time: formatTime(),
        });
      }
    } catch (err) {
      showError(err.message || "Sorry, something went wrong. Try again.");
    } finally {
      state.sending = false;
      renderAll();
    }
  }

  // Modal focus trap & Esc
  function getModalFocusable() {
    return Array.from(
      els.modal.querySelectorAll('button:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])')
    );
  }

  function openApprovalModal(pending) {
    state.lastFocusEl = document.activeElement;
    els.modalOrderId.textContent = pending.order_id;
    els.modalSku.textContent = pending.sku;
    els.modalReason.textContent = pending.reason;
    els.modalAmount.textContent = `Rs ${pending.amount}`;
    els.modalEligibilityNote.textContent = pending.message || "";
    els.rejectReasonInput.value = "";
    els.modalValidationError.classList.add("hidden");
    els.modalBackdrop.classList.remove("hidden");
    els.approveBtn.focus();
  }

  function closeApprovalModal() {
    els.modalBackdrop.classList.add("hidden");
    if (state.lastFocusEl && typeof state.lastFocusEl.focus === "function") {
      state.lastFocusEl.focus();
    }
  }

  async function submitApproval(decision) {
    const chat = activeChat();
    if (!chat || !chat.pendingApproval) return;
    const reason = els.rejectReasonInput.value.trim();
    if (decision === "reject" && !reason) {
      els.modalValidationError.textContent = "Please enter a reason before rejecting.";
      els.modalValidationError.classList.remove("hidden");
      els.rejectReasonInput.focus();
      return;
    }

    els.approveBtn.disabled = true;
    els.rejectBtn.disabled = true;
    try {
      const data = await apiJson(`/api/chats/${chat.id}/approval`, {
        method: "POST",
        body: JSON.stringify({ decision, reason }),
      });
      chat.pendingApproval = null;
      chat.toolSteps = data.tool_steps ? chat.toolSteps.concat(data.tool_steps) : chat.toolSteps;
      chat.guardrail = data.guardrail || chat.guardrail;
      chat.context = data.context || chat.context;
      const decisionText =
        decision === "approve"
          ? "Staff approved the refund."
          : `Staff rejected the refund (${reason}).`;
      chat.messages.push({ role: "system", text: decisionText, time: formatTime() });
      chat.messages.push({
        role: "copilot",
        text: data.reply || "Done.",
        time: formatTime(),
      });
      closeApprovalModal();
      renderAll();
    } catch (err) {
      els.modalValidationError.textContent = err.message || "Could not submit decision.";
      els.modalValidationError.classList.remove("hidden");
    } finally {
      els.approveBtn.disabled = false;
      els.rejectBtn.disabled = false;
    }
  }

  // Dashboard
  async function loadDashboard() {
    els.dashboardError.classList.add("hidden");
    try {
      const [summary, logsData] = await Promise.all([
        apiJson("/api/summary"),
        apiJson("/api/logs?last=20"),
      ]);
      renderSummary(summary);
      renderLogs(logsData.lines || []);
    } catch {
      els.dashboardError.classList.remove("hidden");
    }
  }

  function renderSummary(summary) {
    const labels = [
      ["messages_in", "Messages in"],
      ["messages_out", "Messages out"],
      ["tool_calls", "Tool calls"],
      ["tool_errors", "Tool errors"],
      ["blocked", "Blocked"],
      ["refunds_approved", "Refunds approved"],
      ["refunds_rejected", "Refunds rejected"],
      ["errors", "Errors"],
    ];
    els.summaryCards.textContent = "";
    labels.forEach(([key, label]) => {
      const card = document.createElement("div");
      card.className = "metric-card";
      const lbl = document.createElement("div");
      lbl.className = "metric-label";
      lbl.textContent = label;
      const val = document.createElement("div");
      val.className = "metric-value";
      val.textContent = String(summary[key] ?? 0);
      card.appendChild(lbl);
      card.appendChild(val);
      els.summaryCards.appendChild(card);
    });
  }

  function renderLogs(lines) {
    els.logsTbody.textContent = "";
    if (!lines.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "muted-empty";
      td.textContent = "No log events recorded yet.";
      tr.appendChild(td);
      els.logsTbody.appendChild(tr);
      return;
    }
    lines.slice().reverse().forEach((entry) => {
      const tr = document.createElement("tr");
      const level = String(entry.level || "INFO").toUpperCase();
      const levelClass =
        level === "ERROR" ? "badge-error" : level === "WARNING" ? "badge-warning" : "badge-info";

      const tdTime = document.createElement("td");
      tdTime.textContent = entry.time || "-";

      const tdLevel = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = `badge ${levelClass}`;
      badge.textContent = level;
      tdLevel.appendChild(badge);

      const tdEvent = document.createElement("td");
      tdEvent.textContent = entry.event || "-";

      const tdChat = document.createElement("td");
      tdChat.textContent = entry.thread_id ? String(entry.thread_id).slice(0, 8) : "-";

      const details = Object.entries(entry)
        .filter(([k]) => !["time", "level", "event", "thread_id"].includes(k))
        .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`)
        .join(" | ");
      const tdDetails = document.createElement("td");
      tdDetails.textContent = details || "-";

      tr.appendChild(tdTime);
      tr.appendChild(tdLevel);
      tr.appendChild(tdEvent);
      tr.appendChild(tdChat);
      tr.appendChild(tdDetails);
      els.logsTbody.appendChild(tr);
    });
  }

  function bindEvents() {
    els.navTabs.forEach((tab) => {
      tab.addEventListener("click", () => setView(tab.dataset.view));
    });
    els.mobileTabs.forEach((tab) => {
      tab.addEventListener("click", () => setMobilePane(tab.dataset.pane));
    });
    els.newChatBtn.addEventListener("click", createNewChat);
    els.dismissErrorBtn.addEventListener("click", hideError);
    els.reopenModalBtn.addEventListener("click", () => {
      const chat = activeChat();
      if (chat && chat.pendingApproval) openApprovalModal(chat.pendingApproval);
    });
    els.refreshDashboardBtn.addEventListener("click", loadDashboard);

    els.messageInput.addEventListener("input", updateComposerState);
    els.messageInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        els.composerForm.requestSubmit();
      }
    });
    els.composerForm.addEventListener("submit", (e) => {
      e.preventDefault();
      sendMessage(els.messageInput.value);
    });

    document.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        els.messageInput.value = chip.dataset.prompt || "";
        updateComposerState();
        els.composerForm.requestSubmit();
      });
    });

    els.approveBtn.addEventListener("click", () => submitApproval("approve"));
    els.rejectBtn.addEventListener("click", () => submitApproval("reject"));
    els.modalCloseBtn.addEventListener("click", closeApprovalModal);
    els.modalBackdrop.addEventListener("click", (e) => {
      if (e.target === els.modalBackdrop) closeApprovalModal();
    });

    document.addEventListener("keydown", (e) => {
      if (els.modalBackdrop.classList.contains("hidden")) return;
      if (e.key === "Escape") {
        e.preventDefault();
        closeApprovalModal();
        return;
      }
      if (e.key === "Tab") {
        const focusable = getModalFocusable();
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    });
  }

  initTheme();
  bindEvents();
  createNewChat();
})();
