document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("history-search");
    const listEl = document.getElementById("history-list");
    const countEl = document.getElementById("history-count");
    const detailPanel = document.getElementById("history-detail-panel");
    let currentDetailInv = null;
    let currentDetailViews = null;

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str ?? "";
        return div.innerHTML;
    }

    function renderDetail(inv, views) {
        currentDetailInv = inv;
        currentDetailViews = views;
        const mode = window.PanoptisMode ? window.PanoptisMode.getMode() : "beginner";
        const activeView = (views && views[mode]) || {};
        const report = inv.report || {};

        const displayTitle = activeView.title || inv.title;
        const displaySummary = activeView.summary || inv.summary;
        const whyNote = activeView.why_it_matters
            ? `<div class="small text-info mb-3">${escapeHtml(activeView.why_it_matters)}</div>`
            : "";

        const tools = (report.tools_used || []).map(t => `<span class="tool-chip me-1">${escapeHtml(t)}</span>`).join("");
        const findings = (report.findings || []).map(f => `<li>${escapeHtml(f)}</li>`).join("");
        const recs = (report.recommendations || []).map(r => `<li>${escapeHtml(r)}</li>`).join("");

        detailPanel.innerHTML = `
            <div class="d-flex justify-content-between align-items-start mb-3">
                <div>
                    <h3 class="h5 fw-bold mb-1">${escapeHtml(displayTitle)}</h3>
                    <div class="small text-secondary">Query: "${escapeHtml(inv.user_query)}"</div>
                    <div class="small text-secondary">${new Date(inv.created_at).toLocaleString()}</div>
                </div>
                <button class="btn btn-sm btn-outline-danger" id="delete-inv-btn" data-id="${inv.id}">
                    <i class="bi bi-trash"></i> Delete
                </button>
            </div>
            <p class="mb-2">${escapeHtml(displaySummary)}</p>
            ${whyNote}
            ${tools ? `<div class="mb-3"><div class="small text-secondary mb-1">Diagnostic Tools Used:</div>${tools}</div>` : ""}
            ${findings ? `<div class="mb-3"><div class="small fw-semibold text-info mb-1">Measured Findings</div><ul class="small">${findings}</ul></div>` : ""}
            ${recs ? `<div class="mb-3"><div class="small fw-semibold text-success mb-1">Recommendations</div><ul class="small">${recs}</ul></div>` : ""}
            <div>
                <div class="small fw-semibold text-secondary mb-1">Collected Evidence (${(inv.evidence || []).length} record(s))</div>
                <pre class="bg-dark p-2 rounded small text-secondary mb-0" style="max-height: 280px; overflow: auto;">${escapeHtml(JSON.stringify(inv.evidence || [], null, 2))}</pre>
            </div>
        `;

        document.getElementById("delete-inv-btn").addEventListener("click", async () => {
            if (!confirm("Delete this investigation record from local history?")) return;
            const delRes = await fetch(`/api/history/${inv.id}`, { method: "DELETE" });
            if (delRes.ok) {
                currentDetailInv = null;
                detailPanel.innerHTML = `<div class="text-secondary small">Investigation deleted. Select another record.</div>`;
                loadList();
            }
        });
    }

    async function loadList() {
        const q = encodeURIComponent(searchInput.value.trim());
        const res = await fetch(`/api/history?q=${q}`);
        const data = await res.json();
        countEl.textContent = `${data.count} saved investigation(s)`;

        if (!data.investigations || data.investigations.length === 0) {
            listEl.innerHTML = `<div class="text-secondary small">No saved investigations found.</div>`;
            return;
        }

        listEl.innerHTML = data.investigations.map(inv => `
            <div class="p-3 rounded border border-secondary border-opacity-25 bg-dark bg-opacity-50 history-item" data-id="${inv.id}" style="cursor: pointer;">
                <div class="d-flex justify-content-between align-items-start gap-2">
                    <div class="fw-semibold text-light">${escapeHtml(inv.title)}</div>
                    <span class="badge bg-secondary bg-opacity-25 text-light">${escapeHtml(inv.investigation_type)}</span>
                </div>
                <div class="small text-secondary text-truncate mt-1">${escapeHtml(inv.user_query)}</div>
                <div class="small text-secondary mt-1">${new Date(inv.created_at).toLocaleString()}</div>
            </div>
        `).join("");

        document.querySelectorAll(".history-item").forEach(item => {
            item.addEventListener("click", () => loadDetail(item.dataset.id));
        });
    }

    async function loadDetail(id) {
        const [res, expRes] = await Promise.all([
            fetch(`/api/history/${id}`),
            fetch(`/api/investigations/${id}/explanation`)
        ]);
        if (!res.ok) return;
        const inv = await res.json();
        const expData = expRes.ok ? await expRes.json() : {};
        renderDetail(inv, expData.views || (inv.report && inv.report.views) || null);
    }

    window.addEventListener("panoptis:modechange", () => {
        if (currentDetailInv) {
            renderDetail(currentDetailInv, currentDetailViews);
        }
    });

    searchInput.addEventListener("input", loadList);
    loadList();

    const params = new URLSearchParams(window.location.search);
    const selectedId = params.get("id");
    if (selectedId) {
        loadDetail(selectedId);
    }
});
