/**
 * Reusable Chart.js and polling/freshness helpers for PANOPTIS.
 */
window.PanoptisCharts = {
    defaultOptions(unit = "%") {
        return {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 200 },
            plugins: {
                legend: {
                    labels: { color: "#94A3B8", boxWidth: 12 }
                }
            },
            scales: {
                x: {
                    ticks: { color: "#94A3B8", maxTicksLimit: 8 },
                    grid: { color: "rgba(148, 163, 184, 0.08)" }
                },
                y: {
                    min: 0,
                    max: unit === "%" ? 100 : undefined,
                    ticks: {
                        color: "#94A3B8",
                        callback: (val) => `${val}${unit}`
                    },
                    grid: { color: "rgba(148, 163, 184, 0.08)" }
                }
            }
        };
    },

    createLineChart(canvasId, label, color = "#6366F1", unit = "%") {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return null;
        return new Chart(ctx, {
            type: "line",
            data: {
                labels: [],
                datasets: [{
                    label,
                    data: [],
                    borderColor: color,
                    backgroundColor: color + "26",
                    fill: true,
                    tension: 0.35,
                    pointRadius: 2
                }]
            },
            options: this.defaultOptions(unit)
        });
    },

    pushPoint(chart, label, value, maxPoints = 20) {
        if (!chart) return;
        chart.data.labels.push(label);
        chart.data.datasets[0].data.push(value);
        if (chart.data.labels.length > maxPoints) {
            chart.data.labels.shift();
            chart.data.datasets[0].data.shift();
        }
        chart.update("none");
    }
};

window.PanoptisUI = {
    formatFreshness(cacheMeta) {
        if (!cacheMeta || cacheMeta.age_seconds === null || cacheMeta.age_seconds === undefined) {
            return "Data unavailable";
        }
        const age = Math.round(cacheMeta.age_seconds);
        if (cacheMeta.refreshing) {
            return `Refreshing... (last updated ${age}s ago)`;
        }
        if (cacheMeta.is_stale) {
            return `Showing cached results (${age}s ago)`;
        }
        return age <= 2 ? "Live" : `Live · updated ${age}s ago`;
    },

    /**
     * Visibility-aware, non-overlapping poller.
     * Pauses when browser tab is hidden and resumes immediately when visible.
     */
    createPoller(asyncFn, intervalMs) {
        let inFlight = false;
        let timerId = null;

        async function tick() {
            if (document.hidden || inFlight) return;
            inFlight = true;
            try {
                await asyncFn();
            } finally {
                inFlight = false;
            }
        }

        function start() {
            tick();
            if (timerId) clearInterval(timerId);
            timerId = setInterval(tick, intervalMs);
        }

        document.addEventListener("visibilitychange", () => {
            if (!document.hidden) {
                tick();
            }
        });

        start();
        return { trigger: tick };
    }
};
