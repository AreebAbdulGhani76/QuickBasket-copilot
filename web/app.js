(function () {
  "use strict";

  const STORAGE_KEY = "quickbasket_customer_session";

  const loginView = document.getElementById("login-view");
  const appView = document.getElementById("app-view");
  const loginForm = document.getElementById("login-form");
  const customerIdInput = document.getElementById("customer-id");
  const last4Input = document.getElementById("last4");
  const loginError = document.getElementById("login-error");
  const loginBtn = document.getElementById("login-btn");

  const customerBadge = document.getElementById("customer-badge");
  const myTicketsBtn = document.getElementById("my-tickets-btn");
  const newChatBtn = document.getElementById("new-chat-btn");
  const logoutBtn = document.getElementById("logout-btn");

  const chatView = document.getElementById("chat-view");
  const chatMessages = document.getElementById("chat-messages");
  const typingIndicator = document.getElementById("typing-indicator");
  const talkHumanBtn = document.getElementById("talk-human-btn");
  const chatForm = document.getElementById("chat-form");
  const messageInput = document.getElementById("message-input");
  const sendBtn = document.getElementById("send-btn");

  const ticketsView = document.getElementById("tickets-view");
  const ticketsList = document.getElementById("tickets-list");
  const ticketsError = document.getElementById("tickets-error");
  const refreshTicketsBtn = document.getElementById("refresh-tickets-btn");
  const backChatBtn = document.getElementById("back-chat-btn");

  const state = {
    token: "",
    customerId: "",
    customerName: "",
    chatId: createChatId(),
    view: "chat",
    isSending: false,
    messages: [],
  };

  function createChatId() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return "chat-" + window.crypto.randomUUID().slice(0, 8);
    }
    return "chat-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 6);
  }

  function saveSession() {
    try {
      sessionStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          token: state.token,
          customerId: state.customerId,
          customerName: state.customerName,
          chatId: state.chatId,
        })
      );
    } catch (_err) {
      // Ignore storage errors in restricted browsing modes.
    }
  }

  function clearSession() {
    state.token = "";
    state.customerId = "";
    state.customerName = "";
    state.chatId = createChatId();
    state.messages = [];
    state.isSending = false;
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch (_err) {
      // Ignore storage errors.
    }
  }

  function loadSession() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.token === "string" && parsed.token) {
        state.token = parsed.token;
        state.customerId = parsed.customerId || "";
        state.customerName = parsed.customerName || "";
        state.chatId = parsed.chatId || createChatId();
      }
    } catch (_err) {
      clearSession();
    }
  }

  function showLoginError(message) {
    if (!message) {
      loginError.textContent = "";
      loginError.hidden = true;
      return;
    }
    loginError.textContent = message;
    loginError.hidden = false;
  }

  function setTyping(active) {
    state.isSending = Boolean(active);
    typingIndicator.hidden = !state.isSending;
    sendBtn.disabled = state.isSending;
    talkHumanBtn.disabled = state.isSending;
    messageInput.disabled = state.isSending;
    if (state.isSending) {
      chatMessages.scrollTop = chatMessages.scrollHeight;
    }
  }

  function showView(viewName) {
    state.view = viewName;
    if (!state.token) {
      loginView.hidden = false;
      appView.hidden = true;
      return;
    }
    loginView.hidden = true;
    appView.hidden = false;
    customerBadge.textContent = state.customerName
      ? state.customerName + " (" + state.customerId + ")"
      : state.customerId;

    const showingTickets = viewName === "tickets";
    chatView.hidden = showingTickets;
    ticketsView.hidden = !showingTickets;
  }

  function renderWelcomeMessage() {
    chatMessages.replaceChildren();
    appendMessage({
      role: "assistant",
      text:
        "Assalam-o-Alaikum" +
        (state.customerName ? ", " + state.customerName : "") +
        "! How can I help with your QuickBasket order or delivery today?",
      sources: [],
      ticket: null,
    });
  }

  function appendMessage(msg) {
    state.messages.push(msg);

    const wrapper = document.createElement("article");
    wrapper.className = "message message-" + (msg.role === "user" ? "user" : "assistant");
    if (msg.isError) {
      wrapper.classList.add("message-error");
    }

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.textContent = msg.text;
    wrapper.appendChild(bubble);

    if (Array.isArray(msg.sources) && msg.sources.length > 0) {
      const sourcesBox = document.createElement("div");
      sourcesBox.className = "message-sources";

      const label = document.createElement("span");
      label.textContent = "Sources:";
      sourcesBox.appendChild(label);

      msg.sources.forEach(function (src) {
        const chip = document.createElement("span");
        chip.className = "source-chip";
        chip.textContent = String(src);
        sourcesBox.appendChild(chip);
      });
      wrapper.appendChild(sourcesBox);
    }

    if (msg.ticket && msg.ticket.ticket_id) {
      const badge = document.createElement("div");
      badge.className = "ticket-badge";
      badge.textContent =
        "Ticket " + msg.ticket.ticket_id + " · " + (msg.ticket.status || "open");
      wrapper.appendChild(badge);
    }

    chatMessages.appendChild(wrapper);
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  async function apiFetch(path, options) {
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      (options && options.headers) || {}
    );
    if (state.token && !headers.Authorization) {
      headers.Authorization = "Bearer " + state.token;
    }

    const response = await fetch(path, Object.assign({}, options, { headers: headers }));
    let data = {};
    try {
      data = await response.json();
    } catch (_err) {
      data = {};
    }

    if (response.status === 401 && path !== "/api/login") {
      clearSession();
      chatMessages.replaceChildren();
      ticketsList.replaceChildren();
      showView("chat");
      showLoginError("Your session expired. Please sign in again.");
      throw new Error("Session expired.");
    }

    if (!response.ok) {
      const detail =
        typeof data.detail === "string" && data.detail
          ? data.detail
          : "Request failed (" + response.status + ").";
      const err = new Error(detail);
      err.status = response.status;
      throw err;
    }

    return data;
  }

  async function handleLogin(event) {
    event.preventDefault();
    showLoginError("");
    const customerId = customerIdInput.value.trim();
    const last4 = last4Input.value.trim();
    if (!customerId || !last4) {
      showLoginError("Please enter your customer ID and last 4 phone digits.");
      return;
    }

    loginBtn.disabled = true;
    try {
      const data = await apiFetch("/api/login", {
        method: "POST",
        body: JSON.stringify({ customer_id: customerId, last4: last4 }),
      });
      state.token = data.token;
      state.customerId = data.customer_id;
      state.customerName = data.name;
      state.chatId = createChatId();
      state.messages = [];
      saveSession();

      last4Input.value = "";
      renderWelcomeMessage();
      showView("chat");
      messageInput.focus();
    } catch (err) {
      showLoginError(err.message || "Unable to sign in right now.");
    } finally {
      loginBtn.disabled = false;
    }
  }

  async function sendChatMessage(rawText) {
    const text = String(rawText || "").trim();
    if (!text || state.isSending || !state.token) {
      return;
    }

    if (state.view !== "chat") {
      showView("chat");
    }

    appendMessage({ role: "user", text: text });
    messageInput.value = "";
    setTyping(true);

    try {
      const data = await apiFetch("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          chat_id: state.chatId,
          message: text,
        }),
      });
      appendMessage({
        role: "assistant",
        text: data.reply || "",
        sources: Array.isArray(data.sources) ? data.sources : [],
        ticket: data.ticket || null,
      });
    } catch (err) {
      if (state.token) {
        appendMessage({
          role: "assistant",
          text: err.message || "Could not reach QuickBasket support. Please try again.",
          sources: [],
          ticket: null,
          isError: true,
        });
      }
    } finally {
      setTyping(false);
      if (state.token && state.view === "chat") {
        messageInput.focus();
      }
    }
  }

  function handleTalkToPerson() {
    sendChatMessage("Talk to a person");
  }

  function renderTickets(tickets) {
    ticketsList.replaceChildren();
    if (!Array.isArray(tickets) || tickets.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "You have no support tickets yet.";
      ticketsList.appendChild(empty);
      return;
    }

    tickets.forEach(function (ticket) {
      const card = document.createElement("article");
      card.className = "ticket-card";

      const top = document.createElement("div");
      top.className = "ticket-card-top";

      const idEl = document.createElement("span");
      idEl.className = "ticket-id";
      idEl.textContent = ticket.ticket_id;

      const statusEl = document.createElement("span");
      statusEl.className = "ticket-status";
      statusEl.textContent = ticket.status;

      top.appendChild(idEl);
      top.appendChild(statusEl);
      card.appendChild(top);

      const summaryEl = document.createElement("p");
      summaryEl.className = "ticket-summary";
      summaryEl.textContent = ticket.summary || "";
      card.appendChild(summaryEl);

      if (ticket.order_id) {
        const metaEl = document.createElement("div");
        metaEl.className = "ticket-meta";
        metaEl.textContent = "Order: " + ticket.order_id;
        card.appendChild(metaEl);
      }

      const replyEl = document.createElement("div");
      replyEl.className = "ticket-reply";
      replyEl.textContent = ticket.staff_reply
        ? "Staff reply: " + ticket.staff_reply
        : "Staff reply: Waiting for our team (within 24 hours).";
      card.appendChild(replyEl);

      ticketsList.appendChild(card);
    });
  }

  async function openMyTickets() {
    if (!state.token) return;
    showView("tickets");
    ticketsError.hidden = true;
    ticketsError.textContent = "";

    const loading = document.createElement("div");
    loading.className = "empty-state";
    loading.textContent = "Loading your tickets…";
    ticketsList.replaceChildren(loading);

    try {
      const data = await apiFetch("/api/tickets", { method: "GET" });
      renderTickets(data.tickets || []);
    } catch (err) {
      ticketsList.replaceChildren();
      if (state.token) {
        ticketsError.textContent = err.message || "Unable to load tickets right now.";
        ticketsError.hidden = false;
      }
    }
  }

  function startNewChat() {
    if (state.isSending || !state.token) return;
    state.chatId = createChatId();
    state.messages = [];
    saveSession();
    renderWelcomeMessage();
    showView("chat");
    messageInput.focus();
  }

  async function handleLogout() {
    if (state.token) {
      try {
        await apiFetch("/api/logout", { method: "POST" });
      } catch (_err) {
        // Always finish local sign-out even if server already restarted.
      }
    }
    clearSession();
    chatMessages.replaceChildren();
    ticketsList.replaceChildren();
    showLoginError("");
    showView("chat");
    customerIdInput.focus();
  }

  loginForm.addEventListener("submit", handleLogin);
  chatForm.addEventListener("submit", function (event) {
    event.preventDefault();
    sendChatMessage(messageInput.value);
  });
  talkHumanBtn.addEventListener("click", handleTalkToPerson);
  myTicketsBtn.addEventListener("click", openMyTickets);
  refreshTicketsBtn.addEventListener("click", openMyTickets);
  backChatBtn.addEventListener("click", function () {
    showView("chat");
    messageInput.focus();
  });
  newChatBtn.addEventListener("click", startNewChat);
  logoutBtn.addEventListener("click", handleLogout);

  loadSession();
  if (state.token) {
    renderWelcomeMessage();
  }
  showView("chat");
})();
