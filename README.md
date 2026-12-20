# PANOPTIS

**AI-Powered PC Investigation and System Monitoring System**  
*Understand Your PC. Investigate Everything.*

PANOPTIS is a **strictly read-only** Windows PC investigation and monitoring web application. Instead of manually digging through Task Manager, File Explorer, Storage Settings, and Registry Editor, users can inspect live system metrics and ask natural-language questions (e.g., *"Why is my C drive full?"* or *"What is consuming my RAM?"*).

---

## Key Features

- **System Overview Dashboard:** Live CPU, RAM, disk capacity, system uptime, battery status, Chart.js trends, and an explainable rule-based PC Health indicator.
- **AI Investigation Assistant:** Powered by Google Gemini Function Calling (`google-genai` SDK). Selects approved diagnostic tools, collects real system measurements, and generates structured, evidence-based explanations.
- **Storage Investigation:** Inspects mounted drives, largest folders, largest files, file-type distribution, and SHA-256 verified duplicate files with safe depth/entry/timeout limits.
- **Performance & Processes:** Live CPU/RAM charts, top resource-consuming processes, searchable & sortable process table (read-only, no kill actions).
- **Startup Apps & Network:** Read-only Windows Registry (`HKCU`/`HKLM` Run/RunOnce) and Startup Folder inspection, plus network interface and I/O statistics.
- **Investigation History:** Persists investigations, collected tool evidence, chat messages, and system snapshots in SQLite.

---

## Architecture

1. **Frontend (`frontend/`):** HTML5, CSS3, Bootstrap 5 dark theme, Chart.js, and vanilla JavaScript communicating with Flask JSON endpoints.
2. **Backend (`app.py`, `backend/routes/`):** Modular Flask application with blueprints for dashboard pages, system diagnostics, AI assistant, investigation history, and settings.
3. **System Diagnostic Layer (`backend/diagnostics/`):** Read-only Python modules using `psutil`, `platform`, `os`, `pathlib`, `hashlib`, and `winreg` (`KEY_READ` only).
4. **AI Agent Orchestrator (`backend/ai/`):** Single Python orchestrator (`PanoptisAgent`) with a central `TOOL_REGISTRY` allowlist, strict argument validation, tool-call limits, and evidence-based report formatting.
5. **Database (`backend/database/`):** SQLite + SQLAlchemy models (`Investigation`, `InvestigationEvidence`, `ChatMessage`, `SystemSnapshot`, `ApplicationSetting`).

---

## Read-Only Security Model

PANOPTIS enforces read-only behavior independently of the AI model:

- **No arbitrary command execution:** `subprocess` and `os.system` are never used or exposed.
- **Central Tool Allowlist:** Gemini can only invoke the 17 predefined diagnostic functions in `backend/ai/tool_definitions.py`.
- **No destructive operations:** No file deletion/modification, no process termination, and no registry/startup modification.
- **Safe filesystem scanning:** Validates paths (`backend/utils/security.py`), skips symbolic links (`follow_symlinks=False`), handles `PermissionError` gracefully, and enforces depth/entry/time limits.

---

## Setup & Installation (Windows)

### 1. Create and Activate Virtual Environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and add your Google Gemini API key:

```powershell
copy .env.example .env
```

Edit `.env`:

```ini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
FLASK_SECRET_KEY=replace-with-a-random-secret
```

*(Note: All dashboard, storage, process, startup, and network diagnostics work even without a Gemini API key.)*

### 4. Run the Application

```powershell
python app.py
```

Open your browser to `http://127.0.0.1:5000`.

### 5. Run Automated Tests

```powershell
.\venv\Scripts\pytest.exe -v
```
