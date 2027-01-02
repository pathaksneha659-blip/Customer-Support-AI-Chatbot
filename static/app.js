(() => {
  "use strict";

  const API_BASE = window.location.origin.startsWith("http")
    ? window.location.origin
    : "http://127.0.0.1:8000";

  const STORAGE_CHAT = "resolveai_widget_chat_v2";
  const STORAGE_ADMIN_KEY = "resolveai_admin_key_v1";

  const SUGGESTIONS = [
    { label: "Track my order", prompt: "Where is my order?" },
    { label: "Return or refund", prompt: "How do I request a refund or return?" },
    { label: "Payment issue", prompt: "I am having a payment issue. How do I update my card or resolve a failed payment?" },
    { label: "Product information", prompt: "What plans, security features, and integrations does this platform support?" },
    { label: "Talk to support", prompt: "I need to talk to a human support agent." },
  ];

  // ---------- DOM Refs ----------
  const siteHeader = document.getElementById("site-header");
  const navChatBtn = document.getElementById("nav-chat-btn");
  const heroStartBtn = document.getElementById("hero-start-btn");
  const whyChatBtn = document.getElementById("why-chat-btn");
  const ctaChatBtn = document.getElementById("cta-chat-btn");

  const kbStatusLine = document.getElementById("kb-status-line");
  const kbDropzone = document.getElementById("kb-dropzone");
  const kbUploadBtn = document.getElementById("kb-upload-btn");
  const kbReindexBtn = document.getElementById("kb-reindex-btn");
  const kbAdminKeyInput = document.getElementById("kb-admin-key");
  const kbFileInput = document.getElementById("kb-file-input");
  const kbUploadFeedback = document.getElementById("kb-upload-feedback");
  const kbDocsList = document.getElementById("kb-docs-list");

  const footerHealthDot = document.getElementById("footer-health-dot");
  const footerHealthText = document.getElementById("footer-health-text");

  const widget = document.getElementById("chat-widget");
  const launcher = document.getElementById("chat-launcher");
  const widgetCloseBtn = document.getElementById("widget-close-btn");
  const widgetResetBtn = document.getElementById("widget-reset-btn");
  const widgetStatusDot = document.getElementById("widget-status-dot");
  const widgetStatusText = document.getElementById("widget-status-text");
  const widgetMessages = document.getElementById("widget-messages");
  const widgetForm = document.getElementById("widget-form");
  const widgetInput = document.getElementById("widget-input");
  const widgetSendBtn = document.getElementById("widget-send-btn");
  const widgetUploadBtn = document.getElementById("widget-upload-btn");
  const widgetFileInput = document.getElementById("widget-file-input");

  let chatState = loadChatState();
  let isOpen = false;
  let isSending = false;
  let initializedUI = false;

  // Restore optional admin key from sessionStorage (never localStorage)
  if (kbAdminKeyInput) {
    try {
      kbAdminKeyInput.value = sessionStorage.getItem(STORAGE_ADMIN_KEY) || "";
      kbAdminKeyInput.addEventListener("input", () => {
        try {
          sessionStorage.setItem(STORAGE_ADMIN_KEY, kbAdminKeyInput.value);
        } catch (_) {}
      });
    } catch (_) {}
  }

  function adminHeaders() {
    const key = (kbAdminKeyInput?.value || "").trim();
    return key ? { "X-Admin-Key": key } : {};
  }

  // ---------- Helpers ----------
  function newSessionId() {
    return `resolveai-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
  }

  function loadChatState() {
    try {
      const raw = localStorage.getItem(STORAGE_CHAT);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.sessionId === "string" && Array.isArray(parsed.messages)) {
          return parsed;
        }
      }
    } catch (_) {}
    return { sessionId: newSessionId(), messages: [] };
  }

  function saveChatState() {
    try {
      localStorage.setItem(STORAGE_CHAT, JSON.stringify(chatState));
    } catch (_) {}
  }

  function formatTime() {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    try {
      const parsed = new URL(String(url), API_BASE);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch (_) {}
    return "#";
  }

  function scrollWidgetToBottom() {
    widgetMessages.scrollTop = widgetMessages.scrollHeight;
  }

  // ---------- Header Scroll Effect ----------
  window.addEventListener("scroll", () => {
    siteHeader.classList.toggle("scrolled", window.scrollY > 36);
  });

  // ---------- Widget Open / Close ----------
  function openWidget(prefillPrompt = null) {
    isOpen = true;
    widget.classList.add("open");
    widget.setAttribute("aria-hidden", "false");
    launcher.classList.add("open");
    launcher.setAttribute("aria-expanded", "true");

    if (!initializedUI) {
      renderAllMessages();
      initializedUI = true;
    }

    setTimeout(() => widgetInput.focus(), 200);
    if (prefillPrompt) {
      sendMessage(prefillPrompt);
    }
  }

  function closeWidget() {
    isOpen = false;
    widget.classList.remove("open");
    widget.setAttribute("aria-hidden", "true");
    launcher.classList.remove("open");
    launcher.setAttribute("aria-expanded", "false");
  }

  launcher.addEventListener("click", () => (isOpen ? closeWidget() : openWidget()));
  widgetCloseBtn.addEventListener("click", closeWidget);
  [navChatBtn, heroStartBtn, whyChatBtn, ctaChatBtn].forEach((btn) => {
    btn?.addEventListener("click", () => openWidget());
  });

  widgetResetBtn.addEventListener("click", () => {
    chatState = { sessionId: newSessionId(), messages: [] };
    saveChatState();
    renderAllMessages();
  });

  // ---------- Greeting & Bubbles ----------
  function renderGreeting() {
    const row = document.createElement("div");
    row.className = "w-msg-row bot";
    const chipsHtml = SUGGESTIONS.map(
      (s) => `<button class="w-chip" type="button" data-prompt="${escapeHtml(s.prompt)}">${escapeHtml(s.label)}</button>`
    ).join("");

    row.innerHTML = `
      <div class="w-bubble">
        <strong>Hey there! 👋 Welcome to ResolveAI.</strong><br />
        How can I help you today?
        <div class="w-chips">${chipsHtml}</div>
      </div>
      <div class="w-meta"><span>ResolveAI</span></div>
    `;

    row.querySelectorAll("[data-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => sendMessage(btn.getAttribute("data-prompt")));
    });

    widgetMessages.appendChild(row);
  }

  function renderAllMessages() {
    widgetMessages.innerHTML = "";
    renderGreeting();
    chatState.messages.forEach((m) => {
      if (m.role === "user") appendUserBubble(m.text, m.time);
      else appendBotBubble(m);
    });
    scrollWidgetToBottom();
  }

  function appendUserBubble(text, time = formatTime()) {
    const row = document.createElement("div");
    row.className = "w-msg-row user";
    row.innerHTML = `
      <div class="w-bubble">${escapeHtml(text).replace(/\n/g, "<br>")}</div>
      <div class="w-meta"><span>${escapeHtml(time)}</span></div>
    `;
    widgetMessages.appendChild(row);
    scrollWidgetToBottom();
  }

  function appendBotBubble(data) {
    const row = document.createElement("div");
    row.className = "w-msg-row bot";

    let badgeHtml = "";
    if (data.handoff) {
      badgeHtml = `<div class="w-badge handoff">Human Handoff</div>`;
    } else if (data.blocked_reason) {
      badgeHtml = `<div class="w-badge blocked">Policy Notice</div>`;
    }

    const handoffHtml =
      data.handoff && data.handoff_summary
        ? `<div class="w-handoff-note"><strong>Summary:</strong> ${escapeHtml(data.handoff_summary)}</div>`
        : "";

    let citationsHtml = "";
    if (Array.isArray(data.citations) && data.citations.length > 0) {
      const links = data.citations
        .map((c, idx) => {
          const href = escapeHtml(safeUrl(c.url));
          const title = escapeHtml(c.title || c.url);
          return `<a class="w-citation-link" href="${href}" target="_blank" rel="noopener noreferrer">[${idx + 1}] ${title}</a>`;
        })
        .join("");
      citationsHtml = `<div class="w-citations">${links}</div>`;
    }

    const replyText = data.reply || "No response received.";
    const time = data.time || formatTime();
    row.innerHTML = `
      <div class="w-bubble">
        ${badgeHtml}
        <div>${escapeHtml(replyText).replace(/\n/g, "<br>")}</div>
        ${handoffHtml}
        ${citationsHtml}
      </div>
      <div class="w-meta">
        <span>ResolveAI • ${escapeHtml(time)}</span>
        <button class="w-copy-btn" type="button" data-copy="${escapeHtml(replyText)}">Copy</button>
      </div>
    `;

    row.querySelector("[data-copy]")?.addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      try {
        await navigator.clipboard.writeText(btn.getAttribute("data-copy"));
        btn.textContent = "Copied";
        setTimeout(() => { btn.textContent = "Copy"; }, 1800);
      } catch (_) {}
    });

    widgetMessages.appendChild(row);
    scrollWidgetToBottom();
  }

  function showTyping() {
    const row = document.createElement("div");
    row.id = "w-typing";
    row.className = "w-msg-row bot";
    row.innerHTML = `
      <div class="w-bubble">
        <div class="typing-dots" aria-label="ResolveAI is typing">
          <span></span><span></span><span></span>
        </div>
      </div>
    `;
    widgetMessages.appendChild(row);
    scrollWidgetToBottom();
  }

  function hideTyping() {
    document.getElementById("w-typing")?.remove();
  }

  // ---------- Send Message ----------
  async function sendMessage(rawText) {
    const message = (rawText || "").trim();
    if (!message || isSending) return;

    isSending = true;
    widgetSendBtn.disabled = true;

    const time = formatTime();
    chatState.messages.push({ role: "user", text: message, time });
    saveChatState();
    appendUserBubble(message, time);

    widgetInput.value = "";
    widgetInput.style.height = "auto";
    showTyping();

    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: chatState.sessionId,
          message,
        }),
      });
      const data = await res.json();
      hideTyping();

      let botEntry;
      if (!res.ok) {
        botEntry = {
          role: "bot",
          reply: data.detail || `Sorry, something went wrong (HTTP ${res.status}).`,
          blocked_reason: `HTTP ${res.status}`,
          citations: [],
          handoff: false,
          time: formatTime(),
        };
      } else {
        botEntry = {
          role: "bot",
          reply: data.reply || "No response received.",
          citations: Array.isArray(data.citations) ? data.citations : [],
          handoff: Boolean(data.handoff),
          handoff_summary: data.handoff_summary || null,
          blocked_reason: data.blocked_reason || null,
          time: formatTime(),
        };
      }
      chatState.messages.push(botEntry);
      saveChatState();
      appendBotBubble(botEntry);
    } catch (_) {
      hideTyping();
      const errEntry = {
        role: "bot",
        reply: "I couldn't connect to the ResolveAI server. Please make sure the backend is running and try again.",
        blocked_reason: "network_error",
        citations: [],
        handoff: false,
        time: formatTime(),
      };
      chatState.messages.push(errEntry);
      saveChatState();
      appendBotBubble(errEntry);
    } finally {
      isSending = false;
      widgetSendBtn.disabled = false;
      widgetInput.focus();
    }
  }

  widgetInput.addEventListener("input", () => {
    widgetInput.style.height = "auto";
    widgetInput.style.height = `${Math.min(widgetInput.scrollHeight, 96)}px`;
  });

  widgetInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(widgetInput.value);
    }
  });

  widgetForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(widgetInput.value);
  });

  // ---------- Knowledge Base Upload, Re-index, List, Delete ----------
  const ALLOWED_EXTENSIONS = new Set([".pdf", ".txt", ".md"]);

  function setKbFeedback(message, state = "") {
    if (!kbUploadFeedback) return;
    kbUploadFeedback.textContent = message;
    kbUploadFeedback.className = state ? `kb-feedback ${state}` : "kb-feedback";
  }

  function hasAllowedExtension(filename) {
    const idx = filename.lastIndexOf(".");
    if (idx < 0) return false;
    return ALLOWED_EXTENSIONS.has(filename.slice(idx).toLowerCase());
  }

  async function uploadDocument(file, useKbFeedback = true) {
    if (!file) return;
    if (!hasAllowedExtension(file.name)) {
      const msg = `Unsupported file type for "${file.name}". Please choose a .pdf, .txt, or .md file.`;
      if (useKbFeedback) setKbFeedback(msg, "error");
      else appendBotBubble({ reply: msg, blocked_reason: "upload_error", citations: [], handoff: false });
      return;
    }

    const sizeKb = (file.size / 1024).toFixed(1);
    if (kbUploadBtn) kbUploadBtn.disabled = true;
    if (widgetUploadBtn) widgetUploadBtn.disabled = true;

    if (useKbFeedback) setKbFeedback(`Uploading & indexing "${file.name}" (${sizeKb} KB)...`, "loading");

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch(`${API_BASE}/documents`, {
        method: "POST",
        headers: adminHeaders(),
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = data.detail || `Upload failed (HTTP ${res.status}).`;
        if (useKbFeedback) setKbFeedback(msg, "error");
        else appendBotBubble({ reply: msg, blocked_reason: "upload_error", citations: [], handoff: false });
        return;
      }
      const msg = `Indexed "${file.name}" — ${data.articles_processed} documents (${data.chunks_indexed} chunks) ready.`;
      if (useKbFeedback) setKbFeedback(msg, "success");
      else appendBotBubble({ reply: msg, citations: [], handoff: false });
      await refreshHealthAndDocs();
    } catch (_) {
      const msg = "Network error while uploading document.";
      if (useKbFeedback) setKbFeedback(msg, "error");
      else appendBotBubble({ reply: msg, blocked_reason: "network_error", citations: [], handoff: false });
    } finally {
      if (kbUploadBtn) kbUploadBtn.disabled = false;
      if (widgetUploadBtn) widgetUploadBtn.disabled = false;
    }
  }

  async function reindexKnowledgeBase() {
    kbReindexBtn.disabled = true;
    kbUploadFeedback.textContent = "Re-indexing knowledge base...";
    try {
      const res = await fetch(`${API_BASE}/ingest`, {
        method: "POST",
        headers: adminHeaders(),
      });
      const data = await res.json();
      if (!res.ok) {
        kbUploadFeedback.textContent = data.detail || `Re-index failed (HTTP ${res.status}).`;
        return;
      }
      kbUploadFeedback.textContent = `Re-indexed ${data.articles_processed} documents (${data.chunks_indexed} chunks).`;
      refreshHealthAndDocs();
    } catch (_) {
      kbUploadFeedback.textContent = "Network error while re-indexing.";
    } finally {
      kbReindexBtn.disabled = false;
    }
  }

  async function deleteDocument(filename) {
    if (!window.confirm(`Delete "${filename}" and remove it from ChromaDB?`)) return;
    try {
      const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(filename)}`, {
        method: "DELETE",
        headers: adminHeaders(),
      });
      const data = await res.json();
      if (!res.ok) {
        kbUploadFeedback.textContent = data.detail || `Delete failed (HTTP ${res.status}).`;
        return;
      }
      kbUploadFeedback.textContent = `Deleted "${data.deleted}". ${data.remaining_chunks} chunks remaining.`;
      refreshHealthAndDocs();
    } catch (_) {
      kbUploadFeedback.textContent = "Network error while deleting document.";
    }
  }

  kbUploadBtn?.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (kbFileInput) {
      kbFileInput.value = "";
      kbFileInput.click();
    }
  });
  kbReindexBtn?.addEventListener("click", reindexKnowledgeBase);
  kbFileInput?.addEventListener("change", () => {
    const file = kbFileInput.files?.[0];
    if (file) {
      uploadDocument(file, true);
      kbFileInput.value = "";
    }
  });

  if (kbDropzone) {
    ["dragenter", "dragover"].forEach((evtName) => {
      kbDropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        kbDropzone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((evtName) => {
      kbDropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        kbDropzone.classList.remove("dragover");
      });
    });
    kbDropzone.addEventListener("drop", (e) => {
      const file = e.dataTransfer?.files?.[0];
      if (file) uploadDocument(file, true);
    });
  }

  widgetUploadBtn?.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (widgetFileInput) {
      widgetFileInput.value = "";
      widgetFileInput.click();
    }
  });
  widgetFileInput?.addEventListener("change", () => {
    const file = widgetFileInput.files?.[0];
    if (file) {
      uploadDocument(file, false);
      widgetFileInput.value = "";
    }
  });

  // ---------- Health & Document List ----------
  async function refreshHealthAndDocs() {
    let chunkCount = 0;
    try {
      const res = await fetch(`${API_BASE}/health`);
      const data = await res.json();
      const ok = res.ok && data.status === "ok";
      chunkCount = data.indexed_chunks ?? 0;
      const cls = ok ? "ok" : "degraded";
      footerHealthDot.className = `status-dot ${cls}`;
      widgetStatusDot.className = `status-dot ${cls}`;
      footerHealthText.textContent = ok
        ? `System ready • ${chunkCount} indexed chunks`
        : `Status: ${data.status}`;
      widgetStatusText.textContent = ok ? "Online • Powered by Gemini" : "Limited availability";
    } catch (_) {
      footerHealthDot.className = "status-dot error";
      widgetStatusDot.className = "status-dot error";
      footerHealthText.textContent = "Backend unreachable";
      widgetStatusText.textContent = "Offline";
    }

    try {
      const res = await fetch(`${API_BASE}/documents`);
      if (!res.ok) return;
      const docs = await res.json();
      kbStatusLine.textContent = `${docs.length} documents • ${chunkCount} chunks indexed in ChromaDB.`;
      if (kbDocsList) {
        if (docs.length === 0) {
          kbDocsList.innerHTML = `<div style="font-size:0.84rem; color:var(--text-muted);">No documents indexed yet.</div>`;
        } else {
          kbDocsList.innerHTML = docs
            .map(
              (d) => `<div class="kb-doc-item">
                <a class="kb-doc-name" href="${escapeHtml(safeUrl(d.url))}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(d.filename)}">${escapeHtml(d.filename)}</a>
                <button class="kb-doc-del" type="button" data-del="${escapeHtml(d.filename)}">Delete</button>
              </div>`
            )
            .join("");
          kbDocsList.querySelectorAll("[data-del]").forEach((btn) => {
            btn.addEventListener("click", () => deleteDocument(btn.getAttribute("data-del")));
          });
        }
      }
    } catch (_) {
      kbStatusLine.textContent = "Unable to load document count.";
    }
  }

  refreshHealthAndDocs();
})();
