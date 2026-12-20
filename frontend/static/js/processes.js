document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("proc-search");
    const sortSelect = document.getElementById("proc-sort");
    const tbody = document.getElementById("processes-body");
    const countEl = document.getElementById("proc-count");

    async function loadProcesses() {
        const q = encodeURIComponent(searchInput.value.trim());
        const sort = sortSelect.value;
        const res = await fetch(`/api/system/processes?limit=150&sort_by=${sort}&search=${q}`);
        if (!res.ok) return;
        const data = await res.json();

        const freshness = PanoptisUI.formatFreshness(data.cache_meta);
        countEl.textContent = `Showing ${data.returned_count} of ${data.total_count} processes · ${freshness} (Read-Only)`;
        tbody.innerHTML = (data.processes || []).map(p => `
            <tr>
                <td><code>${p.pid}</code></td>
                <td>${p.name}</td>
                <td>${p.cpu_percent}%</td>
                <td>${p.memory_formatted} (${p.memory_percent}%)</td>
                <td><span class="badge bg-secondary bg-opacity-25 text-light">${p.status}</span></td>
            </tr>
        `).join("") || `<tr><td colspan="5" class="text-secondary">No matching processes found.</td></tr>`;
    }

    const poller = PanoptisUI.createPoller(loadProcesses, 3000);
    searchInput.addEventListener("input", () => poller.trigger());
    sortSelect.addEventListener("change", () => poller.trigger());
});
