document.addEventListener("DOMContentLoaded", () => {
    const driveSelect = document.getElementById("drive-select");
    const pathInput = document.getElementById("scan-path-input");
    const scanBtn = document.getElementById("run-scan-btn");
    const cancelBtn = document.getElementById("cancel-scan-btn");
    const dupBtn = document.getElementById("run-dup-btn");
    const statusEl = document.getElementById("scan-status");
    let fileTypesChart = null;
    let activeJobId = null;

    async function loadDrives() {
        const res = await fetch("/api/system/disks");
        const data = await res.json();
        const drives = data.usage.drives || [];

        driveSelect.innerHTML = drives.map(d =>
            `<option value="${d.mountpoint}">${d.mountpoint} (${d.free_formatted} free)</option>`
        ).join("");

        if (drives.length > 0 && !pathInput.value) {
            pathInput.value = drives[0].mountpoint;
        }

        document.getElementById("drives-container").innerHTML = drives.map(d => `
            <div class="col-md-6 col-xl-4">
                <div class="panoptis-card">
                    <div class="d-flex justify-content-between mb-1">
                        <strong>${d.mountpoint} (${d.fstype})</strong>
                        <span>${d.percent}%</span>
                    </div>
                    <div class="progress mb-2" style="height: 8px; background: #0B0F19;">
                        <div class="progress-bar bg-info" style="width: ${d.percent}%"></div>
                    </div>
                    <div class="small text-secondary">${d.used_formatted} used / ${d.total_formatted} total (${d.free_formatted} free)</div>
                </div>
            </div>
        `).join("");
    }

    driveSelect.addEventListener("change", () => {
        pathInput.value = driveSelect.value;
    });

    function renderFileTypesChart(categories) {
        const ctx = document.getElementById("fileTypesChart");
        const labels = categories.map(c => c.category);
        const values = categories.map(c => c.size_bytes);
        if (fileTypesChart) {
            fileTypesChart.data.labels = labels;
            fileTypesChart.data.datasets[0].data = values;
            fileTypesChart.update();
            return;
        }
        fileTypesChart = new Chart(ctx, {
            type: "doughnut",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: ["#6366F1", "#06B6D4", "#10B981", "#F59E0B", "#EC4899", "#64748B"]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { position: "bottom", labels: { color: "#94A3B8" } } }
            }
        });
    }

    function renderScanResult(result, cachedMeta) {
        const meta = result.scan_meta || {};
        const notes = (meta.notes || []).join(" ");
        const cacheLabel = cachedMeta && cachedMeta.cached
            ? `Showing cached results (updated ${Math.round(cachedMeta.age_seconds || 0)}s ago).`
            : "Fresh scan complete.";
        statusEl.textContent = `${cacheLabel} Scanned ${meta.entries_scanned || 0} entries in ${meta.scanned_path || ""}. ${notes}`;

        document.getElementById("largest-folders-body").innerHTML = (result.folders || []).map(f => `
            <tr><td class="text-truncate" style="max-width:240px;" title="${f.path}">${f.name}</td><td>${f.file_count}</td><td class="text-end">${f.size_formatted}</td></tr>
        `).join("") || `<tr><td colspan="3" class="text-secondary">No subfolders found.</td></tr>`;

        document.getElementById("largest-files-body").innerHTML = (result.files || []).map(f => `
            <tr><td class="text-truncate" style="max-width:240px;" title="${f.path}">${f.name}</td><td>${f.extension}</td><td class="text-end">${f.size_formatted}</td></tr>
        `).join("") || `<tr><td colspan="3" class="text-secondary">No files found.</td></tr>`;

        renderFileTypesChart(result.categories || []);
    }

    async function runStorageScan() {
        const targetPath = pathInput.value.trim();
        if (!targetPath) return;

        scanBtn.disabled = true;
        statusEl.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Starting background scan of "${targetPath}"...`;

        try {
            const startRes = await fetch("/api/storage/scan", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ path: targetPath, limit: 10 })
            });
            const startData = await startRes.json();
            if (!startRes.ok) {
                statusEl.innerHTML = `<span class="text-danger">${startData.error || "Scan rejected."}</span>`;
                scanBtn.disabled = false;
                return;
            }

            activeJobId = startData.job_id;
            if (startData.status === "running") {
                cancelBtn.classList.remove("d-none");
            }

            // Poll job status without blocking the UI
            const pollJob = async () => {
                const res = await fetch(`/api/storage/scan/${activeJobId}`);
                const job = await res.json();
                if (job.status === "running") {
                    statusEl.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Scanning folders... ${job.entries_scanned} entries (${job.current_folder || "..."})`;
                    setTimeout(pollJob, 350);
                    return;
                }
                cancelBtn.classList.add("d-none");
                scanBtn.disabled = false;
                if (job.status === "failed") {
                    statusEl.innerHTML = `<span class="text-danger">${job.error || "Scan failed."}</span>`;
                } else if (job.result) {
                    renderScanResult(job.result, { cached: job.cached, age_seconds: job.age_seconds });
                }
            };
            pollJob();
        } catch (err) {
            statusEl.innerHTML = `<span class="text-danger">Scan failed: ${err.message}</span>`;
            scanBtn.disabled = false;
            cancelBtn.classList.add("d-none");
        }
    }

    async function runDuplicatesScan() {
        const targetPath = pathInput.value.trim();
        if (!targetPath) return;
        dupBtn.disabled = true;
        document.getElementById("duplicates-summary").textContent = "Checking duplicate files by size and SHA-256...";
        try {
            const res = await fetch(`/api/storage/duplicates?path=${encodeURIComponent(targetPath)}&limit=10`);
            const dupsData = await res.json();
            if (!res.ok) {
                document.getElementById("duplicates-summary").innerHTML = `<span class="text-danger">${dupsData.error}</span>`;
                return;
            }
            document.getElementById("duplicates-summary").textContent =
                `Found ${dupsData.total_groups || 0} duplicate group(s) wasting ${dupsData.total_wasted_formatted || "0 B"}.`;
            document.getElementById("duplicates-body").innerHTML = (dupsData.duplicate_groups || []).map(g => `
                <tr><td title="${g.files.join('\n')}">${g.count} files (${g.files[0].split('\\').pop()})</td><td>${g.size_formatted}</td><td class="text-end text-warning">${g.wasted_formatted}</td></tr>
            `).join("") || `<tr><td colspan="3" class="text-secondary">No duplicate files detected in this scan.</td></tr>`;
        } finally {
            dupBtn.disabled = false;
        }
    }

    cancelBtn.addEventListener("click", async () => {
        if (activeJobId) {
            await fetch(`/api/storage/scan/${activeJobId}/cancel`, { method: "POST" });
        }
    });

    scanBtn.addEventListener("click", runStorageScan);
    dupBtn.addEventListener("click", runDuplicatesScan);
    loadDrives();
});
