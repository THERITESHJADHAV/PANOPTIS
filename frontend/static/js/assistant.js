document.addEventListener("DOMContentLoaded", () => {
    const chatContainer = document.getElementById("chat-container");
    const chatForm = document.getElementById("chat-form");
    const chatInput = document.getElementById("chat-input");
    const sendBtn = document.getElementById("chat-send-btn");
    const statusBox = document.getElementById("investigation-status");
    const stageText = document.getElementById("investigation-stage-text");

    let conversationId = null;

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str ?? "";
        return div.innerHTML;
    }

    function appendUserBubble(text) {
        const el = document.createElement("div");
        el.className = "chat-bubble-user";
        el.innerHTML = `<div class="small text-secondary mb-1">You</div><div>${escapeHtml(text)}</div>`;
        chatContainer.appendChild(el);
        chatContainer.scrollTop = chatContainer.scrollHeight;
    }

    function appendAiReportBubble(report) {
        const el = document.createElement("div");
        el.className = "chat-bubble-ai";

        const toolsHtml = (report.tools_used || []).map(t => `<span class="tool-chip me-1 mb-1 d-inline-block">${escapeHtml(t)}</span>`).join("");
        const findingsHtml = (report.findings || []).length
            ? `<div class="mt-3"><div class="small fw-semibold text-info mb-1">Measured Findings</div><ul class="small mb-0">${report.findings.map(f => `<li>${escapeHtml(f)}</li>`).join("")}</ul></div>`
            : "";
        const recsHtml = (report.recommendations || []).length
            ? `<div class="mt-3"><div class="small fw-semibold text-success mb-1">Safe Recommendations</div><ul class="small mb-0">${report.recommendations.map(r => `<li>${escapeHtml(r)}</li>`).join("")}</ul></div>`
            : "";
        const limitsHtml = (report.limitations || []).length
            ? `<div class="mt-3"><div class="small fw-semibold text-warning mb-1">Limitations</div><ul class="small text-secondary mb-0">${report.limitations.map(l => `<li>${escapeHtml(l)}</li>`).join("")}</ul></div>`
            : "";

        const evidenceId = `ev-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
        const evidenceHtml = (report.evidence || []).length
            ? `
                <div class="mt-3">
                    <button class="btn btn-sm btn-outline-secondary" type="button" data-bs-toggle="collapse" data-bs-target="#${evidenceId}">
                        <i class="bi bi-database me-1"></i> View Collected Evidence (${report.evidence.length} tool output(s))
                    </button>
                    <div class="collapse mt-2" id="${evidenceId}">
                        <pre class="bg-dark p-2 rounded small text-secondary mb-0" style="max-height: 240px; overflow: auto;">${escapeHtml(JSON.stringify(report.evidence, null, 2))}</pre>
                    </div>
                </div>
            `
            : "";

        el.innerHTML = `
            <div class="d-flex justify-content-between align-items-center mb-2">
                <div class="fw-semibold"><i class="bi bi-stars text-primary me-1"></i> ${escapeHtml(report.title || "Investigation Report")}</div>
                <span class="badge bg-secondary bg-opacity-25 text-light">${escapeHtml(report.investigation_type || "general")}</span>
            </div>
            <p class="mb-2">${escapeHtml(report.summary)}</p>
            ${toolsHtml ? `<div class="mb-2"><span class="small text-secondary me-1">Tools used:</span>${toolsHtml}</div>` : ""}
            ${findingsHtml}
            ${recsHtml}
            ${limitsHtml}
            ${evidenceHtml}
        `;
        chatContainer.appendChild(el);
        chatContainer.scrollTop = chatContainer.scrollHeight;
    }

    function appendErrorBubble(msg) {
        const el = document.createElement("div");
        el.className = "chat-bubble-ai border-danger";
        el.innerHTML = `<div class="text-danger fw-semibold mb-1">Investigation Error</div><div class="small">${escapeHtml(msg)}</div>`;
        chatContainer.appendChild(el);
        chatContainer.scrollTop = chatContainer.scrollHeight;
    }

    async function submitQuestion(question) {
        const trimmed = question.trim();
        if (!trimmed) return;

        appendUserBubble(trimmed);
        chatInput.value = "";
        sendBtn.disabled = true;
        statusBox.classList.remove("d-none");
        stageText.textContent = "Sending question to PANOPTIS AI orchestrator & running read-only diagnostics...";

        try {
            const res = await fetch("/api/assistant/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: trimmed, conversation_id: conversationId })
            });
            const data = await res.json();
            if (!res.ok) {
                appendErrorBubble(data.error || "Request failed.");
            } else {
                conversationId = data.conversation_id || conversationId;
                appendAiReportBubble(data);
            }
        } catch (err) {
            appendErrorBubble(err.message);
        } finally {
            sendBtn.disabled = false;
            statusBox.classList.add("d-none");
        }
    }

    chatForm.addEventListener("submit", (e) => {
        e.preventDefault();
        submitQuestion(chatInput.value);
    });

    document.querySelectorAll(".quick-prompt-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            submitQuestion(btn.dataset.prompt || btn.textContent);
        });
    });

    // Auto-run if ?q=... was passed from the Overview page
    const params = new URLSearchParams(window.location.search);
    const initialQ = params.get("q");
    if (initialQ) {
        submitQuestion(initialQ);
    }
});
