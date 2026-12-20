document.addEventListener("DOMContentLoaded", () => {
    const cpuChart = PanoptisCharts.createLineChart("perfCpuChart", "CPU %", "#06B6D4", "%");
    const ramChart = PanoptisCharts.createLineChart("perfRamChart", "RAM %", "#6366F1", "%");

    async function refreshPerf() {
        try {
            const [cpuRes, memRes] = await Promise.all([
                fetch("/api/system/cpu"),
                fetch("/api/system/memory")
            ]);
            const cpuData = await cpuRes.json();
            const memData = await memRes.json();

            const cpuPct = cpuData.usage.overall_percent;
            const memPct = memData.memory.percent;

            document.getElementById("perf-cpu-val").textContent = `${cpuPct}%`;
            document.getElementById("perf-ram-val").textContent = `${memPct}% (${memData.memory.used_formatted})`;

            const label = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
            PanoptisCharts.pushPoint(cpuChart, label, cpuPct);
            PanoptisCharts.pushPoint(ramChart, label, memPct);

            document.getElementById("top-cpu-body").innerHTML = (cpuData.top_processes || []).map(p => `
                <tr><td>${p.pid}</td><td>${p.name}</td><td class="text-end">${p.cpu_percent}%</td></tr>
            `).join("");

            document.getElementById("top-ram-body").innerHTML = (memData.top_processes || []).map(p => `
                <tr><td>${p.pid}</td><td>${p.name}</td><td class="text-end">${p.memory_formatted}</td></tr>
            `).join("");
        } catch (err) {
            console.error("Performance refresh failed:", err);
        }
    }

    const poller = PanoptisUI.createPoller(refreshPerf, 2000);
    document.getElementById("refresh-perf-btn").addEventListener("click", () => poller.trigger());
});
