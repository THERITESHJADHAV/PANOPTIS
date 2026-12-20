document.addEventListener("DOMContentLoaded", () => {
    const driveSelect = document.getElementById("drive-select");
    const pathInput = document.getElementById("scan-path-input");
    const scanBtn = document.getElementById("run-scan-btn");
    const statusEl = document.getElementById("scan-status");
    let fileTypesChart = null;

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
        if (fileTypesChart) fileTypesChart.destroy();
        fileTypesChart = new Chart(ctx, {
            type: "doughnut",
            data: {
                labels: categories.map(c => c.category),
                datasets: [{
                    data: categories.map(c => c.size_bytes),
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

    async function runStorageScan() {
        const targetPath = pathInput.value.trim();
        if (!targetPath) return;

        scanBtn.disabled = true;
        statusEl.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Scanning "${targetPath}" safely (read-only)...`;

        try {
            const q = encodeURIComponent(targetPath);
            const [foldersRes, filesRes, typesRes, dupsRes] = await Promise.all([
                fetch(`/api/storage/largest-folders?path=${q}&limit=10`),
                fetch(`/api/storage/largest-files?path=${q}&limit=10`),
                fetch(`/api/storage/file-types?path=${q}`),
                fetch(`/api/storage/duplicates?path=${q}&limit=10`)
            ]);

            const [foldersData, filesData, typesData, dupsData] = await Promise.all([
                foldersRes.json(), filesRes.json(), typesRes.json(), dupsRes.json()
            ]);

            if (foldersData.error) {
                statusEl.innerHTML = `<span class="text-danger">${foldersData.error}</span>`;
                return;
            }

            const meta = foldersData.scan_meta || {};
            const notes = (meta.notes || []).join(" ");
            statusEl.textContent = `Scanned ${meta.entries_scanned || 0} entries in ${meta.scanned_path || targetPath}. ${notes}`;

            document.getElementById("largest-folders-body").innerHTML = (foldersData.folders || []).map(f => `
                <tr><td class="text-truncate" style="max-width:240px;" title="${f.path}">${f.name}</td><td>${f.file_count}</td><td class="text-end">${f.size_formatted}</td></tr>
            `).join("") || `<tr><td colspan="3" class="text-secondary">No subfolders found.</td></tr>`;

            document.getElementById("largest-files-body").innerHTML = (filesData.files || []).map(f => `
                <tr><td class="text-truncate" style="max-width:240px;" title="${f.path}">${f.name}</td><td>${f.extension}</td><td class="text-end">${f.size_formatted}</td></tr>
            `).join("") || `<tr><td colspan="3" class="text-secondary">No files found.</td></tr>`;

            renderFileTypesChart(typesData.categories || []);

            document.getElementById("duplicates-summary").textContent =
                `Found ${dupsData.total_groups || 0} duplicate group(s) wasting ${dupsData.total_wasted_formatted || "0 B"}.`;
            document.getElementById("duplicates-body").innerHTML = (dupsData.duplicate_groups || []).map(g => `
                <tr><td title="${g.files.join('\n')}">${g.count} files (${g.files[0].split('\\').pop()})</td><td>${g.size_formatted}</td><td class="text-end text-warning">${g.wasted_formatted}</td></tr>
            `).join("") || `<tr><td colspan="3" class="text-secondary">No duplicate files detected in this scan.</td></tr>`;
        } catch (err) {
            statusEl.innerHTML = `<span class="text-danger">Scan failed: ${err.message}</span>`;
        } finally {
            scanBtn.disabled = false;
        }
    }

    scanBtn.addEventListener("click", runStorageScan);
    loadDrives();
});
