/**
 * Reusable Chart.js helpers for PANOPTIS dark theme.
 */
window.PanoptisCharts = {
    defaultOptions(unit = "%") {
        return {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 250 },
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
        chart.update();
    }
};
