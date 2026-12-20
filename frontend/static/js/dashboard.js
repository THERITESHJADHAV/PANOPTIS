document.addEventListener("DOMContentLoaded", () => {
    const cpuChart = PanoptisCharts.createLineChart("overviewCpuChart", "CPU %", "#06B6D4", "%");
    const ramChart = PanoptisCharts.createLineChart("overviewRamChart", "RAM %", "#6366F1", "%");

    async function refreshOverview() {
        try {
            const res = await fetch("/api/dashboard/snapshot");
            if (!res.ok) return;
            const data = await res.json();

            const sys = data.system;
            const cpu = data.cpu;
            const mem = data.memory;
            const disks = data.disks.summary;
            const health = data.health;

            document.getElementById("cpu-percent").textContent = `${cpu.overall_percent}%`;
            document.getElementById("cpu-cores").textContent = `${sys.physical_cores ?? "?"} physical / ${sys.logical_cores ?? "?"} logical cores`;

            document.getElementById("ram-percent").textContent = `${mem.percent}%`;
            document.getElementById("ram-detail").textContent = `${mem.used_formatted} of ${mem.total_formatted} used`;

            document.getElementById("disk-percent").textContent = `${disks.percent}%`;
            document.getElementById("disk-detail").textContent = `${disks.free_formatted} free of ${disks.total_formatted}`;

            document.getElementById("uptime-value").textContent = sys.uptime_formatted;
            if (sys.battery) {
                const plug = sys.battery.power_plugged ? "Plugged in" : "On battery";
                document.getElementById("battery-detail").textContent = `Battery: ${sys.battery.percent}% (${plug})`;
            } else {
                document.getElementById("battery-detail").textContent = "AC Power / Desktop";
            }

            document.getElementById("sys-name").textContent = sys.computer_name;
            document.getElementById("sys-os").textContent = `${sys.os_name} ${sys.os_release}`;
            const cpuEl = document.getElementById("sys-cpu");
            cpuEl.textContent = sys.processor;
            cpuEl.title = sys.processor;
            document.getElementById("sys-ram").textContent = sys.total_ram_formatted;
            document.getElementById("sys-arch").textContent = sys.architecture;

            const pill = document.getElementById("health-pill");
            const freshness = PanoptisUI.formatFreshness(data.cache_meta);
            pill.textContent = `PC Health: ${health.overall_status} · ${freshness}`;
            pill.className = `badge rounded-pill px-3 py-2 health-badge-${health.overall_level}`;
            document.getElementById("health-disclaimer").textContent = health.disclaimer;

            const nowLabel = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
            PanoptisCharts.pushPoint(cpuChart, nowLabel, cpu.overall_percent);
            PanoptisCharts.pushPoint(ramChart, nowLabel, mem.percent);
        } catch (err) {
            console.error("Failed to refresh overview:", err);
        }
    }

    async function loadRecentHistory() {
        const container = document.getElementById("recent-investigations");
        try {
            const res = await fetch("/api/history?limit=4");
            if (!res.ok) {
                container.textContent = "No investigations recorded yet.";
                return;
            }
            const data = await res.json();
            if (!data.investigations || data.investigations.length === 0) {
                container.textContent = "No investigations recorded yet. Ask the AI Assistant a question to start!";
                return;
            }
            container.innerHTML = data.investigations.map(inv => `
                <div class="d-flex justify-content-between align-items-center py-2 border-bottom border-secondary border-opacity-25">
                    <div class="text-truncate me-2">
                        <a href="/history?id=${inv.id}" class="text-light text-decoration-none fw-medium">${inv.title}</a>
                        <div class="text-secondary small text-truncate">${inv.user_query}</div>
                    </div>
                    <span class="badge bg-secondary bg-opacity-25 text-light">${inv.investigation_type}</span>
                </div>
            `).join("");
        } catch {
            container.textContent = "No investigations recorded yet.";
        }
    }

    loadRecentHistory();
    PanoptisUI.createPoller(refreshOverview, 2000);
});
