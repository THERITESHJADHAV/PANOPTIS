document.addEventListener("DOMContentLoaded", () => {
    const genBtn = document.getElementById("rec-generate-btn");
    const progressBox = document.getElementById("rec-progress-box");
    const stageLabel = document.getElementById("rec-stage-label");
    const stageStep = document.getElementById("rec-stage-step");
    const progressBar = document.getElementById("rec-progress-bar");
    const cardsBox = document.getElementById("rec-cards-container");
    const summaryEl = document.getElementById("rec-system-summary");

    const filterStatus = document.getElementById("filter-status");
    const filterPriority = document.getElementById("filter-priority");
    const filterCategory = document.getElementById("filter-category");

    let procChart = null;
    let isRunning = false;
    let cachedRecs = [];

    function priorityBadge(priority) {
        const map = {
            critical: { cls: "bg-danger", label: "Critical" },
            high: { cls: "text-white", style: "background-color:#F97316;", label: "High" },
            medium: { cls: "bg-warning text-dark", label: "Medium" },
            low: { cls: "bg-primary", label: "Low" },
            informational: { cls: "bg-success", label: "Healthy" }
        };
        const p = map[(priority || "low").toLowerCase()] || map.low;
        return `<span class="badge rounded-pill ${p.cls}" style="${p.style || ""}">${p.label}</span>`;
    }

    function escapeHtml(str) {
        const d = document.createElement("div");
        d.textContent = str ?? "";
        return d.innerHTML;
    }

    async function loadSummary() {
        const res = await fetch("/api/recommendations/summary");
        if (!res.ok) return;
        const s = await res.json();
        document.getElementById("sum-active").textContent = s.active;
        document.getElementById("sum-critical").textContent = s.critical;
        document.getElementById("sum-high").textContent = s.high;
        document.getElementById("sum-medium").textContent = s.medium;
        document.getElementById("sum-done").textContent = s.completed_or_resolved;
    }

    async function loadProcessChart() {
        const res = await fetch("/api/system/memory");
        if (!res.ok) return;
        const data = await res.json();
        const procs = (data.top_processes || []).slice(0, 5);
        const fullNames = procs.map(p => p.name);
        const labels = fullNames.map(n => n.length > 13 ? n.slice(0, 12) + "…" : n);
        const values = procs.map(p => Math.round((p.memory_bytes || 0) / (1024 * 1024)));

        const ctx = document.getElementById("recProcessChart");
        if (procChart) {
            procChart.data.labels = labels;
            procChart.data.datasets[0].data = values;
            procChart.options.plugins.tooltip = {
                callbacks: { title: (items) => fullNames[items[0].dataIndex] || items[0].label }
            };
            procChart.update();
            return;
        }
        procChart = new Chart(ctx, {
            type: "bar",
            data: {
                labels,
                datasets: [{ label: "RAM (MB)", data: values, backgroundColor: "#06B6D4", borderRadius: 6, maxBarThickness: 44 }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { ticks: { color: "#94A3B8", minRotation: 0, maxRotation: 0, autoSkip: false, font: { size: 11 } }, grid: { display: false } },
                    y: { beginAtZero: true, ticks: { color: "#94A3B8" }, grid: { color: "rgba(148,163,184,0.08)" } }
                },
                plugins: {
                    legend: { labels: { color: "#94A3B8" } },
                    tooltip: { callbacks: { title: (items) => fullNames[items[0].dataIndex] || items[0].label } }
                }
            }
        });
    }

    function renderRecCards(recs) {
        const mode = window.PanoptisMode ? window.PanoptisMode.getMode() : "beginner";
        if (!recs.length) {
            cardsBox.innerHTML = `<div class="panoptis-card text-secondary small">No recommendations match the selected filters.</div>`;
            return;
        }

        cardsBox.innerHTML = recs.map(r => {
            const view = (r.views && r.views[mode]) || {};
            const displayTitle = view.title || r.title;
            const displayReason = view.reason || r.reason;
            const displayBenefit = view.expected_benefit || r.expected_benefit;
            const altLabel = mode === "beginner" ? "View technical details" : "Explain simply";
            const altView = (r.views && r.views[mode === "beginner" ? "technical" : "beginner"]) || {};
            const evHtml = (r.supporting_evidence || []).map(e =>
                `<li><strong>${escapeHtml(e.metric)}:</strong> ${escapeHtml(String(e.value))} ${escapeHtml(e.unit || "")}</li>`
            ).join("");
            const actionsHtml = (r.suggested_actions || []).map(a => `<li>${escapeHtml(a)}</li>`).join("");
            const expId = `why-${r.id}`;
            const validationBanner = r.validation_summary
                ? `<div class="alert alert-info py-1 px-2 small mt-2 mb-0">${escapeHtml(r.validation_summary)}</div>`
                : "";

            const actionButtons = r.status === "dismissed"
                ? `<button class="btn btn-sm btn-outline-info rec-act-btn" data-id="${r.id}" data-act="restore">Restore</button>`
                : `
                    <button class="btn btn-sm btn-outline-success rec-act-btn" data-id="${r.id}" data-act="complete">Mark Completed</button>
                    <button class="btn btn-sm btn-outline-info rec-act-btn" data-id="${r.id}" data-act="recheck">Recheck System</button>
                    <button class="btn btn-sm btn-outline-secondary rec-act-btn" data-id="${r.id}" data-act="dismiss">Dismiss</button>
                `;

            return `
                <div class="panoptis-card">
                    <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                        <div>
                            <h3 class="h6 fw-bold mb-1">${escapeHtml(displayTitle)}</h3>
                            <div class="small text-secondary">
                                Category: <span class="text-light">${escapeHtml(r.category)}</span> ·
                                Impact: <span class="text-light">${escapeHtml(r.estimated_impact)}</span> ·
                                Difficulty: <span class="text-light">${escapeHtml(r.difficulty)}</span> ·
                                Score: <span class="text-light">${r.evidence_score}/100</span>
                            </div>
                        </div>
                        <div class="d-flex align-items-center gap-2">
                            ${priorityBadge(r.priority)}
                            <span class="badge bg-secondary bg-opacity-25 text-light">${escapeHtml(r.status)}</span>
                        </div>
                    </div>

                    <p class="small mb-2">${escapeHtml(displayReason)}</p>
                    <div class="small fw-semibold text-success mb-1">Suggested Manual Actions</div>
                    <ul class="small mb-2">${actionsHtml}</ul>
                    <div class="small text-secondary mb-2"><strong>Expected benefit:</strong> ${escapeHtml(displayBenefit)}</div>
                    ${validationBanner}

                    <div class="mt-2">
                        <button class="btn btn-link btn-sm text-decoration-none px-0 text-info" type="button" data-bs-toggle="collapse" data-bs-target="#${expId}">
                            Why am I seeing this recommendation? (${altLabel})
                        </button>
                        <div class="collapse mt-1" id="${expId}">
                            <div class="bg-dark p-2 rounded small">
                                <div class="text-secondary mb-1">Source: <strong>${escapeHtml(r.source)}</strong> · First detected: ${new Date(r.first_detected_at).toLocaleString()}</div>
                                ${altView.reason ? `<div class="text-light mb-1"><em>${altLabel}:</em> ${escapeHtml(altView.reason)}</div>` : ""}
                                <ul class="mb-0">${evHtml}</ul>
                            </div>
                        </div>
                    </div>

                    <div class="d-flex flex-wrap gap-2 mt-3 pt-2 border-top border-secondary border-opacity-25">
                        ${actionButtons}
                    </div>
                </div>
            `;
        }).join("");

        document.querySelectorAll(".rec-act-btn").forEach(btn => {
            btn.addEventListener("click", async () => {
                const id = btn.dataset.id;
                const act = btn.dataset.act;
                btn.disabled = true;
                await fetch(`/api/recommendations/${id}/${act}`, { method: "POST" });
                await refreshAll();
            });
        });
    }

    async function loadRecommendations() {
        const params = new URLSearchParams({
            status: filterStatus.value,
            priority: filterPriority.value,
            category: filterCategory.value
        });
        const res = await fetch(`/api/recommendations?${params.toString()}`);
        const data = await res.json();
        cachedRecs = data.recommendations || [];
        renderRecCards(cachedRecs);
    }

    async function loadHistory() {
        const res = await fetch("/api/recommendations/history?limit=25");
        if (!res.ok) return;
        const data = await res.json();
        document.getElementById("rec-history-body").innerHTML = (data.history || []).map(r => `
            <tr>
                <td class="small text-secondary">${new Date(r.last_observed_at).toLocaleString()}</td>
                <td>${escapeHtml(r.title)}</td>
                <td>${priorityBadge(r.priority)}</td>
                <td><span class="badge bg-secondary bg-opacity-25 text-light">${escapeHtml(r.status)}</span></td>
                <td class="small text-secondary">${escapeHtml(r.validation_summary || (r.status === "active" ? "Condition active" : "—"))}</td>
            </tr>
        `).join("") || `<tr><td colspan="5" class="text-secondary">No recommendation history yet.</td></tr>`;
    }

    async function refreshAll() {
        await Promise.all([loadSummary(), loadRecommendations(), loadHistory(), loadProcessChart()]);
    }

    genBtn.addEventListener("click", async () => {
        if (isRunning) return;
        isRunning = true;
        genBtn.disabled = true;
        progressBox.classList.remove("d-none");

        try {
            const res = await fetch("/api/recommendations/generate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ refresh: true })
            });
            const start = await res.json();
            const jobId = start.job_id;

            const poll = async () => {
                const stRes = await fetch(`/api/recommendations/status/${jobId}`);
                const job = await stRes.json();
                const idx = job.stage_index || 1;
                stageLabel.textContent = job.stage || "Processing...";
                stageStep.textContent = `Step ${idx} / 5`;
                progressBar.style.width = `${Math.min(100, Math.round((idx / 5) * 100))}%`;

                if (job.status === "running") {
                    setTimeout(poll, 300);
                    return;
                }
                isRunning = false;
                genBtn.disabled = false;
                if (job.status === "completed" && job.result) {
                    summaryEl.textContent = job.result.system_summary || "Recommendations updated.";
                    await refreshAll();
                } else {
                    stageLabel.innerHTML = `<span class="text-danger">${escapeHtml(job.error || "Failed.")}</span>`;
                }
            };
            poll();
        } catch (err) {
            isRunning = false;
            genBtn.disabled = false;
            stageLabel.innerHTML = `<span class="text-danger">${escapeHtml(err.message)}</span>`;
        }
    });

    filterStatus.addEventListener("change", loadRecommendations);
    filterPriority.addEventListener("change", loadRecommendations);
    filterCategory.addEventListener("change", loadRecommendations);
    window.addEventListener("panoptis:modechange", () => renderRecCards(cachedRecs));

    refreshAll();
});
