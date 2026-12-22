document.addEventListener("DOMContentLoaded", () => {
    const analyzeBtn = document.getElementById("rca-analyze-btn");
    const refreshBtn = document.getElementById("rca-refresh-btn");
    const progressBox = document.getElementById("rca-progress-box");
    const stageLabel = document.getElementById("rca-stage-label");
    const stageStep = document.getElementById("rca-stage-step");
    const progressBar = document.getElementById("rca-progress-bar");
    const resultsBox = document.getElementById("rca-results-container");

    let rankingChart = null;
    let processChart = null;
    let isRunning = false;
    let lastReport = null;

    function severityStyle(sev) {
        const map = {
            normal: { cls: "bg-success", label: "Normal" },
            moderate: { cls: "bg-warning text-dark", label: "Moderate" },
            high: { cls: "text-white", style: "background-color:#F97316;", label: "High" },
            critical: { cls: "bg-danger", label: "Critical" }
        };
        return map[(sev || "normal").toLowerCase()] || map.normal;
    }

    function truncateName(name, maxLen = 13) {
        const s = String(name || "");
        return s.length > maxLen ? s.slice(0, maxLen - 1) + "…" : s;
    }

    function scoreBarColor(sev) {
        const colors = { critical: "#EF4444", high: "#F97316", moderate: "#F59E0B", normal: "#10B981" };
        return colors[(sev || "normal").toLowerCase()] || "#6366F1";
    }

    function renderCharts(report) {
        let scoreItems = (report.category_scores && report.category_scores.length)
            ? report.category_scores
            : (report.candidates || []).map(c => ({ label: c.category || c.title, score: c.evidence_score, severity: c.severity }));

        if (!scoreItems.length) {
            const p = report.primary_root_cause || {};
            scoreItems = [{
                label: p.category === "insufficient_evidence" ? "No Bottleneck" : (p.category || "Overall"),
                score: p.evidence_score ?? 0,
                severity: p.severity || "normal"
            }];
        }

        const rankCtx = document.getElementById("rcaRankingChart");
        const rankLabels = scoreItems.map(item => item.label);
        const rankScores = scoreItems.map(item => item.score);
        const rankColors = scoreItems.map(item => scoreBarColor(item.severity));

        if (rankingChart) {
            rankingChart.data.labels = rankLabels;
            rankingChart.data.datasets[0].data = rankScores;
            rankingChart.data.datasets[0].backgroundColor = rankColors;
            rankingChart.update();
        } else {
            rankingChart = new Chart(rankCtx, {
                type: "bar",
                data: {
                    labels: rankLabels,
                    datasets: [{
                        label: "Evidence Score",
                        data: rankScores,
                        backgroundColor: rankColors,
                        borderRadius: 6,
                        maxBarThickness: 52
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            ticks: {
                                color: "#F8FAFC",
                                minRotation: 0,
                                maxRotation: 0,
                                autoSkip: false,
                                font: { size: 12 }
                            },
                            grid: { display: false }
                        },
                        y: { min: 0, max: 100, ticks: { color: "#94A3B8" }, grid: { color: "rgba(148,163,184,0.08)" } }
                    },
                    plugins: { legend: { display: false } }
                }
            });
        }

        const topProcesses = report.top_processes || [];
        const procCtx = document.getElementById("rcaProcessChart");
        const fullNames = topProcesses.map(p => p.name);
        const procLabels = fullNames.map(n => truncateName(n, 13));
        const procVals = topProcesses.map(p => p.memory_mb ?? p.cpu_percent ?? 0);
        const procUnitLabel = topProcesses.some(p => p.memory_mb !== undefined) ? "Memory (MB)" : "CPU (%)";

        if (processChart) {
            processChart.data.labels = procLabels;
            processChart.data.datasets[0].label = procUnitLabel;
            processChart.data.datasets[0].data = procVals;
            processChart.options.plugins.tooltip = {
                callbacks: { title: (items) => fullNames[items[0].dataIndex] || items[0].label }
            };
            processChart.update();
        } else {
            processChart = new Chart(procCtx, {
                type: "bar",
                data: {
                    labels: procLabels,
                    datasets: [{
                        label: procUnitLabel,
                        data: procVals,
                        backgroundColor: "#06B6D4",
                        borderRadius: 6,
                        maxBarThickness: 48
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            ticks: {
                                color: "#94A3B8",
                                minRotation: 0,
                                maxRotation: 0,
                                autoSkip: false,
                                font: { size: 11 }
                            },
                            grid: { display: false }
                        },
                        y: { beginAtZero: true, ticks: { color: "#94A3B8" }, grid: { color: "rgba(148,163,184,0.08)" } }
                    },
                    plugins: {
                        legend: { labels: { color: "#94A3B8" } },
                        tooltip: {
                            callbacks: { title: (items) => fullNames[items[0].dataIndex] || items[0].label }
                        }
                    }
                }
            });
        }
    }

    function renderReport(report) {
        lastReport = report;
        resultsBox.classList.remove("d-none");
        refreshBtn.classList.remove("d-none");

        const mode = window.PanoptisMode ? window.PanoptisMode.getMode() : "beginner";
        const views = report.views || {};
        const activeView = views[mode] || {};

        const p = report.primary_root_cause || {};
        document.getElementById("rca-primary-title").textContent = activeView.title || p.title || "Root Cause Analysis";
        document.getElementById("rca-primary-explanation").textContent = activeView.summary || p.explanation || report.summary || "";
        document.getElementById("rca-score-badge").textContent = activeView.score_label || `Evidence Score: ${p.evidence_score ?? 0}/100`;

        const sevBadge = document.getElementById("rca-severity-badge");
        const st = severityStyle(p.severity);
        sevBadge.className = `badge rounded-pill px-3 py-2 ${st.cls}`;
        sevBadge.style.cssText = st.style || "";
        sevBadge.textContent = `Severity: ${st.label}`;

        document.getElementById("rca-timestamp").textContent = `Analyzed: ${new Date(report.investigation_timestamp).toLocaleString()}`;
        document.getElementById("rca-source-badge").textContent = report.ai_used
            ? "Explanation: Gemini AI + Rule Engine"
            : "Explanation: Rule-Based Fallback (AI Unavailable)";
        document.getElementById("rca-duration").textContent = `Duration: ${report.duration_ms ?? 0} ms`;

        const histLink = document.getElementById("rca-history-link");
        if (report.investigation_id) {
            histLink.href = `/history?id=${report.investigation_id}`;
            histLink.classList.remove("d-none");
        }

        document.getElementById("rca-evidence-list").innerHTML = (report.evidence || []).map(e =>
            `<li class="mb-1"><strong>${e.metric}:</strong> ${e.value} ${e.unit || ""} — <span class="text-secondary">${e.observation}</span></li>`
        ).join("") || `<li class="text-secondary">No abnormal metrics recorded.</li>`;

        document.getElementById("rca-factors-list").innerHTML = (report.contributing_factors || []).map(f =>
            `<li class="mb-1">${f}</li>`
        ).join("") || `<li class="text-secondary">No secondary contributing factors detected.</li>`;

        document.getElementById("rca-recs-list").innerHTML = (report.recommendations || []).map(r =>
            `<li class="mb-1">${r}</li>`
        ).join("") || `<li class="text-secondary">No actions needed.</li>`;

        document.getElementById("rca-limits-list").innerHTML = (report.limitations || []).map(l =>
            `<li class="mb-1">${l}</li>`
        ).join("") || `<li>None reported.</li>`;

        renderCharts(report);
    }

    async function startAnalysis(forceRefresh = false) {
        if (isRunning) return;
        isRunning = true;
        analyzeBtn.disabled = true;
        refreshBtn.disabled = true;
        progressBox.classList.remove("d-none");
        stageLabel.textContent = "Collecting system metrics...";
        stageStep.textContent = "Step 1 / 6";
        progressBar.style.width = "16%";

        try {
            const res = await fetch("/api/rca/analyze", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ refresh: forceRefresh })
            });
            const data = await res.json();
            const jobId = data.job_id;

            const poll = async () => {
                const stRes = await fetch(`/api/rca/status/${jobId}`);
                const job = await stRes.json();
                const idx = job.stage_index || 1;
                stageLabel.textContent = job.stage || "Analyzing...";
                stageStep.textContent = `Step ${idx} / 6`;
                progressBar.style.width = `${Math.min(100, Math.round((idx / 6) * 100))}%`;

                if (job.status === "running") {
                    setTimeout(poll, 300);
                    return;
                }
                isRunning = false;
                analyzeBtn.disabled = false;
                refreshBtn.disabled = false;
                if (job.status === "completed" && job.result) {
                    renderReport(job.result);
                } else {
                    stageLabel.innerHTML = `<span class="text-danger">${job.error || "Analysis failed."}</span>`;
                }
            };
            poll();
        } catch (err) {
            isRunning = false;
            analyzeBtn.disabled = false;
            refreshBtn.disabled = false;
            stageLabel.innerHTML = `<span class="text-danger">Request failed: ${err.message}</span>`;
        }
    }

    analyzeBtn.addEventListener("click", () => startAnalysis(false));
    refreshBtn.addEventListener("click", () => startAnalysis(true));
    window.addEventListener("panoptis:modechange", () => {
        if (lastReport) renderReport(lastReport);
    });

    // Load latest cached RCA result on page open if available
    fetch("/api/rca/latest")
        .then(r => r.json())
        .then(d => {
            if (d.cached && d.result) {
                renderReport(d.result);
            }
        })
        .catch(() => {});
});
