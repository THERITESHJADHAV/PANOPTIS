/**
 * Global Beginner Mode & Technical Mode manager, Glossary, and Contextual Help.
 */
(function () {
    const STORAGE_KEY = "panoptis_explanation_mode";
    const VALID_MODES = ["beginner", "technical"];
    let currentMode = localStorage.getItem(STORAGE_KEY);
    if (!VALID_MODES.includes(currentMode)) {
        currentMode = "beginner";
        localStorage.setItem(STORAGE_KEY, currentMode);
    }

    let glossaryCache = null;

    function updateToggleUI(mode) {
        const begBtn = document.getElementById("mode-btn-beginner");
        const techBtn = document.getElementById("mode-btn-technical");
        const label = document.getElementById("mode-active-label");
        if (begBtn && techBtn) {
            begBtn.classList.toggle("active", mode === "beginner");
            begBtn.classList.toggle("btn-accent", mode === "beginner");
            begBtn.classList.toggle("btn-outline-secondary", mode !== "beginner");
            begBtn.setAttribute("aria-pressed", mode === "beginner" ? "true" : "false");

            techBtn.classList.toggle("active", mode === "technical");
            techBtn.classList.toggle("btn-accent", mode === "technical");
            techBtn.classList.toggle("btn-outline-secondary", mode !== "technical");
            techBtn.setAttribute("aria-pressed", mode === "technical" ? "true" : "false");
        }
        if (label) {
            label.textContent = mode === "beginner" ? "Beginner" : "Technical";
        }
    }

    function applyModeToDom(mode) {
        document.querySelectorAll("[data-beginner][data-technical]").forEach((el) => {
            el.textContent = mode === "beginner" ? el.dataset.beginner : el.dataset.technical;
        });
        document.querySelectorAll("[data-mode-only]").forEach((el) => {
            el.classList.toggle("d-none", el.dataset.modeOnly !== mode);
        });
    }

    function setMode(mode, persistRemote = true) {
        if (!VALID_MODES.includes(mode)) return;
        currentMode = mode;
        localStorage.setItem(STORAGE_KEY, mode);
        updateToggleUI(mode);
        applyModeToDom(mode);
        window.dispatchEvent(new CustomEvent("panoptis:modechange", { detail: { mode } }));

        if (persistRemote) {
            fetch("/api/preferences/explanation-mode", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mode })
            }).catch(() => {});
        }
    }

    async function ensureGlossary() {
        if (glossaryCache) return glossaryCache;
        const res = await fetch("/api/glossary");
        if (res.ok) {
            glossaryCache = await res.json();
        } else {
            glossaryCache = { terms: [], feature_help: {} };
        }
        return glossaryCache;
    }

    function renderGlossaryTerms(terms, filterText = "") {
        const container = document.getElementById("glossary-terms-list");
        if (!container) return;
        const q = filterText.trim().toLowerCase();
        const filtered = q
            ? terms.filter((t) => t.term.toLowerCase().includes(q) || t.beginner.toLowerCase().includes(q) || t.technical.toLowerCase().includes(q))
            : terms;

        if (!filtered.length) {
            container.innerHTML = `<div class="text-secondary small">No matching glossary terms found.</div>`;
            return;
        }

        container.innerHTML = filtered.map((t) => {
            const primary = currentMode === "beginner" ? t.beginner : t.technical;
            const altLabel = currentMode === "beginner" ? "Technical definition" : "Explain simply";
            const altText = currentMode === "beginner" ? t.technical : t.beginner;
            return `
                <div class="p-2 rounded border border-secondary border-opacity-25 bg-dark bg-opacity-50 mb-2">
                    <div class="fw-semibold text-light">${t.term}</div>
                    <div class="small mt-1">${primary}</div>
                    ${t.example ? `<div class="small text-secondary mt-1"><em>Example:</em> ${t.example}</div>` : ""}
                    <details class="mt-1">
                        <summary class="small text-info" style="cursor:pointer;">${altLabel}</summary>
                        <div class="small text-secondary mt-1">${altText}</div>
                    </details>
                </div>
            `;
        }).join("");
    }

    async function openHelpModal(featureKey = null) {
        const data = await ensureGlossary();
        const featureBox = document.getElementById("help-feature-section");
        const modalTitle = document.getElementById("panoptisHelpModalLabel");

        if (featureKey && data.feature_help && data.feature_help[featureKey]) {
            const fh = data.feature_help[featureKey];
            modalTitle.textContent = fh.title;
            const b = fh.beginner;
            const t = fh.technical;
            if (currentMode === "beginner") {
                featureBox.innerHTML = `
                    <div class="mb-2"><strong>What is this?</strong> ${b.what}</div>
                    <div class="mb-2"><strong>Why it matters:</strong> ${b.why}</div>
                    <div class="mb-2"><strong>How to read it:</strong> ${b.how}</div>
                    <div class="mb-2"><strong>What to do next:</strong> ${b.next}</div>
                    <details class="mt-2 pt-2 border-top border-secondary border-opacity-25">
                        <summary class="small text-info" style="cursor:pointer;">View technical details</summary>
                        <div class="small text-secondary mt-2">
                            <div><strong>Definition:</strong> ${t.definition}</div>
                            <div><strong>Source:</strong> ${t.source}</div>
                            <div><strong>Units:</strong> ${t.units}</div>
                            <div><strong>Calculation:</strong> ${t.calculation}</div>
                        </div>
                    </details>
                `;
            } else {
                featureBox.innerHTML = `
                    <div class="mb-2"><strong>Technical definition:</strong> ${t.definition}</div>
                    <div class="mb-2"><strong>Data source:</strong> ${t.source}</div>
                    <div class="mb-2"><strong>Units:</strong> ${t.units}</div>
                    <div class="mb-2"><strong>Calculation / Interval:</strong> ${t.calculation}</div>
                    <details class="mt-2 pt-2 border-top border-secondary border-opacity-25">
                        <summary class="small text-info" style="cursor:pointer;">Explain simply</summary>
                        <div class="small text-secondary mt-2">
                            <div><strong>What it is:</strong> ${b.what}</div>
                            <div><strong>Why it matters:</strong> ${b.why}</div>
                        </div>
                    </details>
                `;
            }
            featureBox.classList.remove("d-none");
        } else {
            modalTitle.textContent = "PANOPTIS Terminology Glossary";
            featureBox.classList.add("d-none");
        }

        renderGlossaryTerms(data.terms || [], "");
        const searchEl = document.getElementById("glossary-search-input");
        if (searchEl) {
            searchEl.value = "";
            searchEl.oninput = () => renderGlossaryTerms(data.terms || [], searchEl.value);
        }

        const modalEl = document.getElementById("panoptisHelpModal");
        if (modalEl && window.bootstrap) {
            bootstrap.Modal.getOrCreateInstance(modalEl).show();
        }
    }

    window.PanoptisMode = {
        getMode: () => currentMode,
        setMode,
        applyModeToDom,
        openHelpModal
    };

    document.addEventListener("DOMContentLoaded", () => {
        updateToggleUI(currentMode);
        applyModeToDom(currentMode);

        const begBtn = document.getElementById("mode-btn-beginner");
        const techBtn = document.getElementById("mode-btn-technical");
        if (begBtn) begBtn.addEventListener("click", () => setMode("beginner"));
        if (techBtn) techBtn.addEventListener("click", () => setMode("technical"));

        const glossaryBtn = document.getElementById("open-glossary-btn");
        if (glossaryBtn) glossaryBtn.addEventListener("click", () => openHelpModal(null));

        document.addEventListener("click", (e) => {
            const helpBtn = e.target.closest("[data-help-feature]");
            if (helpBtn) {
                openHelpModal(helpBtn.dataset.helpFeature);
            }
        });

        // Sync initial preference from SQLite backend without blocking UI
        fetch("/api/preferences/explanation-mode")
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => {
                if (d && VALID_MODES.includes(d.mode) && d.mode !== currentMode) {
                    setMode(d.mode, false);
                }
            })
            .catch(() => {});
    });

    // Multi-tab synchronization via localStorage storage event
    window.addEventListener("storage", (e) => {
        if (e.key === STORAGE_KEY && VALID_MODES.includes(e.newValue) && e.newValue !== currentMode) {
            setMode(e.newValue, false);
        }
    });
})();
