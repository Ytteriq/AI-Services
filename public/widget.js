/**
 * NexusRAG Embeddable AI Chat Widget SDK
 * (c) 2026 NexusRAG - Multi-Tenant Enterprise AI Platform
 * 
 * Embeddable on any website (HTML, React, Next.js, WordPress, Shopify, etc.)
 * Encapsulated via Shadow DOM to guarantee zero CSS conflicts.
 */
(function () {
  "use strict";

  // Prevent multiple initializations
  if (window.__NexusRAGLoaded) return;
  window.__NexusRAGLoaded = true;

  // Resolve config and script attributes
  const globalConfig = window.NexusRAGConfig || {};
  let currentScript = document.currentScript;
  if (!currentScript) {
    const scripts = document.getElementsByTagName("script");
    for (let i = scripts.length - 1; i >= 0; i--) {
      if (scripts[i].src && scripts[i].src.indexOf("widget.js") !== -1) {
        currentScript = scripts[i];
        break;
      }
    }
  }

  const scriptWidgetKey = currentScript ? currentScript.getAttribute("data-widget-key") : null;
  const scriptApiUrl = currentScript ? currentScript.getAttribute("data-api-url") : null;

  const widgetKey = globalConfig.widgetKey || scriptWidgetKey || "";
  let apiUrl = globalConfig.apiUrl || scriptApiUrl || "";

  if (!apiUrl && currentScript && currentScript.src) {
    try {
      const parsed = new URL(currentScript.src);
      apiUrl = parsed.origin;
    } catch (e) {
      apiUrl = "http://localhost:8000";
    }
  }
  if (!apiUrl) apiUrl = "http://localhost:8000";
  apiUrl = apiUrl.replace(/\/+$/, "");

  if (!widgetKey) {
    console.error("[NexusRAG] Missing required widgetKey. Configure window.NexusRAGConfig = { widgetKey: '...' }");
    return;
  }

  // Session storage key
  const storageKey = "nexusrag_session_" + widgetKey;
  let sessionId = localStorage.getItem(storageKey) || null;

  // State
  let config = {
    widget_key: widgetKey,
    chatbot_name: "Nexus AI Assistant",
    business_name: "NexusRAG",
    welcome_message: "Welcome! How can I help you today?",
    primary_color: "#4f46e5",
    chat_button_color: "#4f46e5",
    position: "bottom-right",
    window_width: 380,
    window_height: 600,
    show_sources: true,
  };

  let isOpen = false;
  let isSending = false;
  let isQuotaExceeded = false;
  let messages = [];

  function generateRequestId() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return "msg_" + crypto.randomUUID();
    }
    return "msg_" + Date.now().toString(36) + "_" + Math.random().toString(36).slice(2, 10);
  }

  // Create Shadow DOM host container
  const host = document.createElement("div");
  host.id = "nexusrag-widget-container";
  document.body.appendChild(host);
  const shadow = host.attachShadow({ mode: "open" });

  // Stylesheet
  const styleEl = document.createElement("style");
  styleEl.textContent = `
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }

    .nexus-launcher {
      position: fixed;
      bottom: 24px;
      z-index: 2147483640;
      width: 60px;
      height: 60px;
      border-radius: 50%;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.18), 0 2px 6px rgba(0, 0, 0, 0.08);
      transition: transform 0.25s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.2s ease;
      color: #ffffff;
      border: none;
      outline: none;
    }

    .nexus-launcher:hover {
      transform: scale(1.08);
      box-shadow: 0 8px 28px rgba(0, 0, 0, 0.25);
    }

    .nexus-launcher:active {
      transform: scale(0.96);
    }

    .nexus-pos-bottom-right {
      right: 24px;
    }

    .nexus-pos-bottom-left {
      left: 24px;
    }

    .nexus-launcher svg {
      width: 28px;
      height: 28px;
      transition: transform 0.2s ease;
    }

    .nexus-window {
      position: fixed;
      bottom: 96px;
      z-index: 2147483645;
      display: flex;
      flex-direction: column;
      background: #ffffff;
      border-radius: 16px;
      box-shadow: 0 12px 48px rgba(0, 0, 0, 0.15), 0 4px 12px rgba(0, 0, 0, 0.06);
      border: 1px solid rgba(0, 0, 0, 0.08);
      overflow: hidden;
      transition: opacity 0.25s cubic-bezier(0.16, 1, 0.3, 1), transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), visibility 0.25s;
      transform-origin: bottom right;
    }

    .nexus-pos-bottom-left + .nexus-window {
      transform-origin: bottom left;
    }

    .nexus-window.nexus-hidden {
      opacity: 0;
      transform: translateY(16px) scale(0.96);
      visibility: hidden;
      pointer-events: none;
    }

    .nexus-window.nexus-visible {
      opacity: 1;
      transform: translateY(0) scale(1);
      visibility: visible;
      pointer-events: auto;
    }

    /* Header */
    .nexus-header {
      padding: 16px 20px;
      color: #ffffff;
      display: flex;
      align-items: center;
      justify-content: space-between;
      user-select: none;
    }

    .nexus-header-info {
      display: flex;
      align-items: center;
      gap: 12px;
    }

    .nexus-avatar {
      width: 38px;
      height: 38px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.2);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
      flex-shrink: 0;
    }

    .nexus-header-title {
      font-weight: 700;
      font-size: 15px;
      line-height: 1.2;
    }

    .nexus-header-status {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 11px;
      opacity: 0.9;
      margin-top: 2px;
    }

    .nexus-status-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #10b981;
      display: inline-block;
      box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.3);
    }

    .nexus-header-actions {
      display: flex;
      align-items: center;
      gap: 6px;
    }

    .nexus-btn-icon {
      background: transparent;
      border: none;
      color: rgba(255, 255, 255, 0.85);
      cursor: pointer;
      width: 28px;
      height: 28px;
      border-radius: 6px;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: background 0.15s ease, color 0.15s ease;
    }

    .nexus-btn-icon:hover {
      background: rgba(255, 255, 255, 0.2);
      color: #ffffff;
    }

    /* Message stream */
    .nexus-messages {
      flex: 1;
      padding: 16px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
      background: #f8fafc;
    }

    .nexus-msg-row {
      display: flex;
      flex-direction: column;
      max-width: 82%;
    }

    .nexus-msg-user {
      align-self: flex-end;
      align-items: flex-end;
    }

    .nexus-msg-assistant {
      align-self: flex-start;
      align-items: flex-start;
    }

    .nexus-bubble {
      padding: 10px 14px;
      border-radius: 14px;
      font-size: 13.5px;
      line-height: 1.45;
      word-break: break-word;
      white-space: pre-wrap;
    }

    .nexus-msg-user .nexus-bubble {
      color: #ffffff;
      border-bottom-right-radius: 3px;
    }

    .nexus-msg-assistant .nexus-bubble {
      background: #ffffff;
      color: #1e293b;
      border: 1px solid #e2e8f0;
      border-bottom-left-radius: 3px;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
    }

    .nexus-msg-time {
      font-size: 10px;
      color: #94a3b8;
      margin-top: 4px;
      padding: 0 4px;
    }

    /* Sources citation chip */
    .nexus-sources {
      margin-top: 6px;
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
    }

    .nexus-source-pill {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 8px;
      border-radius: 12px;
      background: #eef2ff;
      border: 1px solid #c7d2fe;
      color: #4338ca;
      font-size: 10.5px;
      font-weight: 500;
      text-decoration: none;
      cursor: default;
    }

    /* Typing indicator */
    .nexus-typing {
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 10px 14px;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 14px;
      border-bottom-left-radius: 3px;
      width: fit-content;
    }

    .nexus-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: #94a3b8;
      animation: nexusPulse 1.4s infinite ease-in-out both;
    }

    .nexus-dot:nth-child(1) { animation-delay: -0.32s; }
    .nexus-dot:nth-child(2) { animation-delay: -0.16s; }

    @keyframes nexusPulse {
      0%, 80%, 100% { transform: scale(0); opacity: 0.4; }
      40% { transform: scale(1); opacity: 1; }
    }

    /* Input Footer */
    .nexus-footer {
      padding: 12px 14px;
      background: #ffffff;
      border-top: 1px solid #f1f5f9;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .nexus-input-form {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .nexus-input {
      flex: 1;
      border: 1px solid #cbd5e1;
      border-radius: 20px;
      padding: 8px 14px;
      font-size: 13.5px;
      outline: none;
      background: #f8fafc;
      transition: border 0.15s, background 0.15s;
    }

    .nexus-input:focus {
      border-color: #6366f1;
      background: #ffffff;
    }

    .nexus-send-btn {
      width: 36px;
      height: 36px;
      border-radius: 50%;
      border: none;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      color: #ffffff;
      transition: opacity 0.15s, transform 0.15s;
      flex-shrink: 0;
    }

    .nexus-send-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }

    .nexus-send-btn:not(:disabled):hover {
      transform: scale(1.05);
    }

    .nexus-branding {
      text-align: center;
      font-size: 10px;
      color: #94a3b8;
      user-select: none;
    }

    .nexus-branding a {
      color: #6366f1;
      text-decoration: none;
      font-weight: 500;
    }

    /* Mobile sheet adjustments */
    @media (max-width: 480px) {
      .nexus-window {
        bottom: 0 !important;
        right: 0 !important;
        left: 0 !important;
        width: 100vw !important;
        height: 100vh !important;
        border-radius: 0 !important;
      }
      .nexus-launcher {
        bottom: 16px;
      }
      .nexus-pos-bottom-right { right: 16px; }
      .nexus-pos-bottom-left { left: 16px; }
    }
  `;
  shadow.appendChild(styleEl);

  // Build DOM Structure
  const launcher = document.createElement("button");
  launcher.className = "nexus-launcher " + (config.position === "bottom-left" ? "nexus-pos-bottom-left" : "nexus-pos-bottom-right");
  launcher.setAttribute("aria-label", "Open Chatbot");
  launcher.innerHTML = `
    <svg id="nexus-icon-chat" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
    </svg>
    <svg id="nexus-icon-close" style="display:none;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <line x1="18" y1="6" x2="6" y2="18"></line>
      <line x1="6" y1="6" x2="18" y2="18"></line>
    </svg>
  `;

  const chatWindow = document.createElement("div");
  chatWindow.className = "nexus-window nexus-hidden " + (config.position === "bottom-left" ? "nexus-pos-bottom-left" : "nexus-pos-bottom-right");
  chatWindow.style.width = config.window_width + "px";
  chatWindow.style.height = config.window_height + "px";

  chatWindow.innerHTML = `
    <div class="nexus-header" id="nexus-header">
      <div class="nexus-header-info">
        <div class="nexus-avatar">🤖</div>
        <div>
          <div class="nexus-header-title" id="nexus-title">${escapeHtml(config.chatbot_name)}</div>
          <div class="nexus-header-status">
            <span class="nexus-status-dot"></span>
            <span id="nexus-subtitle">${escapeHtml(config.business_name)} • Online</span>
          </div>
        </div>
      </div>
      <div class="nexus-header-actions">
        <button class="nexus-btn-icon" id="nexus-btn-minimize" title="Minimize">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="5" y1="12" x2="19" y2="12"></line></svg>
        </button>
      </div>
    </div>
    <div class="nexus-messages" id="nexus-messages-container"></div>
    <div class="nexus-footer">
      <form class="nexus-input-form" id="nexus-form">
        <input class="nexus-input" id="nexus-input" type="text" placeholder="Ask a question..." autocomplete="off" />
        <button class="nexus-send-btn" id="nexus-send-btn" type="submit" disabled>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
        </button>
      </form>
      <div class="nexus-branding">Powered by <strong>NexusRAG</strong></div>
    </div>
  `;

  shadow.appendChild(launcher);
  shadow.appendChild(chatWindow);

  // References
  const msgContainer = shadow.getElementById("nexus-messages-container");
  const form = shadow.getElementById("nexus-form");
  const input = shadow.getElementById("nexus-input");
  const sendBtn = shadow.getElementById("nexus-send-btn");
  const minimizeBtn = shadow.getElementById("nexus-btn-minimize");
  const chatIcon = shadow.getElementById("nexus-icon-chat");
  const closeIcon = shadow.getElementById("nexus-icon-close");
  const header = shadow.getElementById("nexus-header");
  const titleEl = shadow.getElementById("nexus-title");
  const subtitleEl = shadow.getElementById("nexus-subtitle");

  function applyColors() {
    launcher.style.backgroundColor = config.chat_button_color || config.primary_color;
    header.style.backgroundColor = config.primary_color;
    sendBtn.style.backgroundColor = config.primary_color;

    // Position updates
    if (config.position === "bottom-left") {
      launcher.classList.remove("nexus-pos-bottom-right");
      launcher.classList.add("nexus-pos-bottom-left");
      chatWindow.classList.remove("nexus-pos-bottom-right");
      chatWindow.classList.add("nexus-pos-bottom-left");
    } else {
      launcher.classList.remove("nexus-pos-bottom-left");
      launcher.classList.add("nexus-pos-bottom-right");
      chatWindow.classList.remove("nexus-pos-bottom-left");
      chatWindow.classList.add("nexus-pos-bottom-right");
    }

    if (config.window_width) chatWindow.style.width = config.window_width + "px";
    if (config.window_height) chatWindow.style.height = config.window_height + "px";

    titleEl.textContent = config.chatbot_name || "Nexus AI Assistant";
    subtitleEl.textContent = (config.business_name || "NexusRAG") + " • Online";
  }

  function toggleChat(open) {
    isOpen = typeof open === "boolean" ? open : !isOpen;
    if (isOpen) {
      chatWindow.classList.remove("nexus-hidden");
      chatWindow.classList.add("nexus-visible");
      chatIcon.style.display = "none";
      closeIcon.style.display = "block";
      setTimeout(() => input.focus(), 150);
      scrollToBottom();
    } else {
      chatWindow.classList.remove("nexus-visible");
      chatWindow.classList.add("nexus-hidden");
      chatIcon.style.display = "block";
      closeIcon.style.display = "none";
    }
  }

  launcher.addEventListener("click", () => toggleChat());
  minimizeBtn.addEventListener("click", () => toggleChat(false));

  input.addEventListener("input", () => {
    sendBtn.disabled = isQuotaExceeded || !input.value.trim() || isSending;
  });

  function applyQuotaExceededState(limitMsg) {
    isQuotaExceeded = true;
    input.disabled = true;
    input.value = "";
    input.placeholder = "Monthly message limit reached";
    sendBtn.disabled = true;
    if (subtitleEl) {
      subtitleEl.textContent = (config.business_name || "NexusRAG") + " • Limit Reached";
    }
    const statusDot = shadow.querySelector(".nexus-status-dot");
    if (statusDot) {
      statusDot.style.background = "#ef4444";
      statusDot.style.boxShadow = "0 0 0 2px rgba(239, 68, 68, 0.3)";
    }
    if (limitMsg && !shadow.getElementById("nexus-quota-notice")) {
      const notice = document.createElement("div");
      notice.id = "nexus-quota-notice";
      notice.style.cssText =
        "margin:8px 16px 0;padding:10px 12px;border-radius:10px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:12px;line-height:1.4;";
      notice.textContent = limitMsg;
      msgContainer.parentNode.insertBefore(notice, msgContainer);
    }
  }

  function renderMessage(role, text, sources, timestamp) {
    const row = document.createElement("div");
    row.className = "nexus-msg-row nexus-msg-" + role;

    const bubble = document.createElement("div");
    bubble.className = "nexus-bubble";
    if (role === "user") {
      bubble.style.backgroundColor = config.primary_color;
    }
    bubble.textContent = text;
    row.appendChild(bubble);

    const timeEl = document.createElement("div");
    timeEl.className = "nexus-msg-time";
    const dateObj = timestamp ? new Date(timestamp) : new Date();
    timeEl.textContent = dateObj.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    row.appendChild(timeEl);

    msgContainer.appendChild(row);
    scrollToBottom();
  }

  function renderTypingIndicator() {
    const indicator = document.createElement("div");
    indicator.className = "nexus-msg-row nexus-msg-assistant";
    indicator.id = "nexus-typing-indicator";
    indicator.innerHTML = `
      <div class="nexus-typing">
        <span class="nexus-dot"></span>
        <span class="nexus-dot"></span>
        <span class="nexus-dot"></span>
      </div>
    `;
    msgContainer.appendChild(indicator);
    scrollToBottom();
  }

  function removeTypingIndicator() {
    const ind = shadow.getElementById("nexus-typing-indicator");
    if (ind) ind.remove();
  }

  function scrollToBottom() {
    msgContainer.scrollTop = msgContainer.scrollHeight;
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // Handle Form Submission
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const query = input.value.trim();
    if (!query || isSending || isQuotaExceeded) return;

    input.value = "";
    sendBtn.disabled = true;
    isSending = true;
    const requestId = generateRequestId();

    // Render User message
    renderMessage("user", query);
    renderTypingIndicator();

    try {
      const res = await fetch(apiUrl + "/api/v1/widget/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          widget_key: config.widget_key,
          session_id: sessionId,
          message: query,
          request_id: requestId,
        }),
      });

      removeTypingIndicator();

      if (!res.ok) {
        if (res.status === 403) {
          renderMessage("assistant", "This website origin is not authorized for this chatbot.");
        } else if (res.status === 429) {
          const errCode = res.headers.get("X-Error-Code");
          let errBody = null;
          try {
            errBody = await res.json();
          } catch (e) {}
          const detailMsg = errBody && typeof errBody.detail === "string" ? errBody.detail : "";
          if (
            errCode === "MONTHLY_QUOTA_EXCEEDED" ||
            detailMsg.toLowerCase().indexOf("monthly message limit") !== -1
          ) {
            const limitText =
              detailMsg ||
              "This chatbot has reached its monthly message limit. It will resume when the monthly allowance resets.";
            applyQuotaExceededState(limitText);
            renderMessage("assistant", limitText);
          } else {
            renderMessage("assistant", "Rate limit exceeded. Please wait a minute before asking another question.");
          }
        } else {
          renderMessage("assistant", "I am having trouble answering right now. Please try again.");
        }
        return;
      }

      const data = await res.json();
      if (data.session_id) {
        sessionId = data.session_id;
        try {
          localStorage.setItem(storageKey, sessionId);
        } catch (e) {}
      }

      renderMessage("assistant", data.answer || "No response received.", data.sources);
    } catch (err) {
      removeTypingIndicator();
      renderMessage("assistant", "Network connection error. Please check your internet connection.");
    } finally {
      isSending = false;
      sendBtn.disabled = isQuotaExceeded || !input.value.trim();
    }
  });

  // Fetch Public Config & Initialize
  async function init() {
    try {
      const res = await fetch(apiUrl + "/api/v1/widget/config/" + encodeURIComponent(widgetKey));
      if (res.ok) {
        const fetched = await res.json();
        Object.assign(config, fetched);
        applyColors();
      }
    } catch (e) {
      console.warn("[NexusRAG] Could not load widget config, using default branding", e);
    }

    applyColors();

    if (config.quota_exceeded) {
      applyQuotaExceededState(
        config.limit_message ||
          "This chatbot has reached its monthly message limit. It will resume when the monthly allowance resets."
      );
    }

    // Check for existing session conversation history
    if (sessionId) {
      try {
        const hRes = await fetch(
          apiUrl + "/api/v1/widget/conversations/" + encodeURIComponent(sessionId) + "?widget_key=" + encodeURIComponent(widgetKey)
        );
        if (hRes.ok) {
          const hData = await hRes.json();
          if (hData.messages && hData.messages.length > 0) {
            hData.messages.forEach((m) => {
              renderMessage(m.role, m.content, m.sources, m.created_at);
            });
            return;
          }
        }
      } catch (e) {
        console.warn("[NexusRAG] Could not retrieve session history", e);
      }
    }

    // Default welcome message if no history
    if (config.welcome_message) {
      renderMessage("assistant", config.welcome_message);
    }
  }

  init();
})();

