"""Centralized Beginner & Technical Explanation Service and Glossary for PANOPTIS."""

from datetime import datetime, timezone

VALID_MODES = ("beginner", "technical")

# 26+ term reusable glossary (zero Gemini API calls required)
GLOSSARY: list[dict] = [
    {
        "key": "cpu",
        "term": "CPU",
        "beginner": "The brain of your computer that carries out instructions for your apps.",
        "technical": "Central Processing Unit; executes instruction cycles across physical cores and hardware threads.",
        "example": "Opening a browser tab or compiling code uses CPU cycles.",
    },
    {
        "key": "ram",
        "term": "RAM",
        "beginner": "Temporary fast memory your computer uses to hold open apps and active work.",
        "technical": "Random Access Memory; volatile physical memory mapped to active OS and process working sets.",
        "example": "Like a desk: more desk space lets you keep more books open at once.",
    },
    {
        "key": "gpu",
        "term": "GPU",
        "beginner": "The graphics chip that draws everything on your screen and handles 3D or video tasks.",
        "technical": "Graphics Processing Unit; parallel processor handling display rendering and compute shaders.",
        "example": "Used heavily during video playback, gaming, and hardware-accelerated browsers.",
    },
    {
        "key": "process",
        "term": "Process",
        "beginner": "A program or part of a program currently running on your computer.",
        "technical": "An operating system execution instance with an isolated virtual address space, PID, and allocated handles.",
        "example": "Chrome runs multiple processes—one for the browser and others for tabs.",
    },
    {
        "key": "thread",
        "term": "Thread",
        "beginner": "A smaller worker inside a program that lets it do multiple things at once.",
        "technical": "The smallest OS-schedulable execution unit within a process sharing its memory space.",
        "example": "One thread loads a webpage while another responds to your mouse clicks.",
    },
    {
        "key": "pid",
        "term": "PID",
        "beginner": "A unique ID number Windows gives to each running program so it can tell them apart.",
        "technical": "Process Identifier; a unique numeric handle assigned by the OS kernel to an active process.",
        "example": "Two open Notepad windows have different PIDs.",
    },
    {
        "key": "disk",
        "term": "Disk",
        "beginner": "The physical drive (like an SSD or hard drive) where files are saved permanently.",
        "technical": "Non-volatile block storage device (NVMe/SATA SSD or HDD) handling read/write I/O operations.",
        "example": "Your C: drive is a disk partition where Windows and your files live.",
    },
    {
        "key": "storage",
        "term": "Storage",
        "beginner": "Permanent space on your drive for photos, documents, apps, and Windows.",
        "technical": "Persistent filesystem capacity measured in bytes across mounted logical volumes.",
        "example": "Unlike RAM, files in storage stay saved when you turn off your PC.",
    },
    {
        "key": "memory_utilization",
        "term": "Memory utilization",
        "beginner": "How much of your computer's temporary workspace (RAM) is currently in use.",
        "technical": "Percentage of physical RAM currently allocated to active processes and kernel structures.",
        "example": "94% memory utilization means almost all RAM is occupied.",
    },
    {
        "key": "cpu_utilization",
        "term": "CPU utilization",
        "beginner": "How hard your processor is currently working compared to its maximum capacity.",
        "technical": "Percentage of non-idle processor time averaged across logical cores over the sampling interval.",
        "example": "15% means the processor is mostly resting; 95% means it is very busy.",
    },
    {
        "key": "bandwidth",
        "term": "Bandwidth",
        "beginner": "The maximum amount of data your network connection can carry per second.",
        "technical": "Theoretical or negotiated link capacity of a network interface, typically in Mbps or Gbps.",
        "example": "A 100 Mbps Wi-Fi link can carry up to 100 megabits per second.",
    },
    {
        "key": "throughput",
        "term": "Throughput",
        "beginner": "The actual amount of data moving across your disk or network right now.",
        "technical": "Measured rate of successful data transfer over an interval (MB/s for disk I/O, Mbps for network).",
        "example": "Downloading a large file might show 25 Mbps throughput.",
    },
    {
        "key": "latency",
        "term": "Latency",
        "beginner": "The delay before your computer or network responds to an action.",
        "technical": "Elapsed time between a request initiation and the first byte/response receipt (typically ms).",
        "example": "High latency makes clicks or webpages feel sluggish.",
    },
    {
        "key": "bottleneck",
        "term": "Bottleneck",
        "beginner": "One part of your computer that is maxed out and slowing everything else down.",
        "technical": "A constrained subsystem (CPU, RAM, disk I/O, or network) limiting overall system throughput.",
        "example": "Like a narrow bridge causing traffic to back up even on a wide highway.",
    },
    {
        "key": "memory_pressure",
        "term": "Memory pressure",
        "beginner": "When your computer is running low on free RAM and has to work harder to juggle apps.",
        "technical": "Condition where available physical memory drops below comfort thresholds, risking page-file reliance.",
        "example": "Having 30 browser tabs and an IDE open on 8 GB RAM.",
    },
    {
        "key": "paging",
        "term": "Paging",
        "beginner": "When Windows temporarily moves data from RAM onto your slower storage drive.",
        "technical": "OS virtual memory mechanism swapping 4 KB memory pages between physical RAM and pagefile.sys.",
        "example": "Heavy paging can make switching between apps feel noticeably slower.",
    },
    {
        "key": "virtual_memory",
        "term": "Virtual memory",
        "beginner": "A mix of RAM and a reserved part of your drive that lets Windows run larger apps safely.",
        "technical": "OS memory abstraction combining physical RAM and disk-backed page files into a unified address space.",
        "example": "Windows uses virtual memory so apps don't immediately crash if RAM fills up.",
    },
    {
        "key": "cache",
        "term": "Cache",
        "beginner": "Recently used information kept handy so your computer can show it again instantly.",
        "technical": "High-speed intermediate store holding recently collected or computed data with TTL expiration.",
        "example": "PANOPTIS caches live metrics for 1-2 seconds so pages load in milliseconds.",
    },
    {
        "key": "background_application",
        "term": "Background application",
        "beginner": "An app running quietly behind the scenes even when you don't have its window open.",
        "technical": "A non-foreground process or service consuming CPU, RAM, or I/O without active UI focus.",
        "example": "Cloud sync tools, updaters, or minimized chat apps.",
    },
    {
        "key": "startup_application",
        "term": "Startup application",
        "beginner": "A program set to open automatically every time you turn on Windows.",
        "technical": "An executable registered in Windows Run/RunOnce registry hives or Startup folders.",
        "example": "Chat or cloud apps that appear in your taskbar right after login.",
    },
    {
        "key": "resource_contention",
        "term": "Resource contention",
        "beginner": "Multiple apps competing for the same CPU, memory, or disk at the same time.",
        "technical": "Concurrent demand from multiple processes exceeding available hardware capacity.",
        "example": "Running a video call, game update, and code build simultaneously.",
    },
    {
        "key": "root_cause",
        "term": "Root cause",
        "beginner": "The main underlying reason your computer is slowing down, not just a surface symptom.",
        "technical": "The primary causal bottleneck identified by correlating utilization, duration, and process evidence.",
        "example": "Low RAM causing heavy disk activity rather than a broken disk.",
    },
    {
        "key": "anomaly",
        "term": "Anomaly",
        "beginner": "A sudden or unusual jump in resource usage compared to normal behavior.",
        "technical": "A measured deviation exceeding configured thresholds or historical baseline distributions.",
        "example": "CPU jumping from 10% to 95% unexpectedly.",
    },
    {
        "key": "system_uptime",
        "term": "System uptime",
        "beginner": "How long your computer has been turned on since its last full restart.",
        "technical": "Elapsed wall-clock duration since the last OS kernel boot timestamp.",
        "example": "Restarting Windows periodically clears temporary memory clutter.",
    },
    {
        "key": "evidence_score",
        "term": "Evidence score",
        "beginner": "A 0-to-100 score showing how strongly the collected numbers point to a problem.",
        "technical": "Rule-based heuristic score (0-100) weighted by threshold excess, sustained duration, and headroom; not a calibrated probability.",
        "example": "92/100 means multiple strong measurements support that finding.",
    },
    {
        "key": "performance_baseline",
        "term": "Performance baseline",
        "beginner": "Your computer's normal, everyday resource usage used as a comparison point.",
        "technical": "Historical reference measurements collected over time to distinguish chronic load from spikes.",
        "example": "Comparing today's 90% RAM usage against last week's 50% average.",
    },
]

# Contextual "What does this mean?" help for every PANOPTIS feature
FEATURE_HELP: dict[str, dict] = {
    "dashboard": {
        "title": "System Overview Dashboard",
        "beginner": {
            "what": "Your computer's live health summary—showing processor (CPU), temporary workspace (RAM), permanent storage, and uptime.",
            "why": "Lets you spot at a glance whether your PC is relaxed or under heavy load.",
            "how": "Green means healthy, yellow means busy, and red means a resource is nearly maxed out.",
            "next": "If any card is orange or red, open Root Cause Analysis or ask the AI Assistant why.",
        },
        "technical": {
            "definition": "Aggregated telemetry snapshot from the shared 1s-2.5s background monitoring cache.",
            "source": "psutil (virtual_memory, cpu_percent, disk_usage, sensors_battery, boot_time).",
            "units": "Percentages (%), formatted bytes (GB/MB), and uptime duration.",
            "calculation": "Rule-based PC Health status evaluates max CPU, RAM, and disk thresholds without AI guesswork.",
        },
    },
    "cpu": {
        "title": "CPU Monitoring",
        "beginner": {
            "what": "Shows how hard your computer's brain (processor) is working right now.",
            "why": "When the CPU stays near 100%, apps can freeze or take longer to open.",
            "how": "Short spikes are normal when opening apps; sustained high usage means something is working heavily.",
            "next": "Check the Top CPU Processes table to see which app is using the processor.",
        },
        "technical": {
            "definition": "Logical core and aggregate CPU utilization sampled non-blockingly every 1 second.",
            "source": "psutil.cpu_percent(interval=None, percpu=True) and psutil.cpu_freq().",
            "units": "Percentage (%) and MHz (where exposed by Windows).",
            "calculation": "Mean across logical processors; process CPU% tracked via persistent Process handles.",
        },
    },
    "memory": {
        "title": "RAM & Memory Monitoring",
        "beginner": {
            "what": "RAM is temporary workspace for open apps—different from permanent storage where files are saved.",
            "why": "If RAM fills up, Windows has to shuffle data around, making switching apps slow.",
            "how": "Available RAM is the space immediately ready for new tasks.",
            "next": "Close unused browser tabs or heavy apps if available RAM drops below 1.5 GB.",
        },
        "technical": {
            "definition": "Physical RAM and swap/page-file utilization. Available RAM reflects memory reclaimable without excessive paging.",
            "source": "psutil.virtual_memory() and psutil.swap_memory().",
            "units": "Bytes (formatted GB/MB) and utilization percentage (%).",
            "calculation": "Process memory_percent is computed as (RSS / total_physical_ram) * 100.",
        },
    },
    "processes": {
        "title": "Running Processes (Read-Only)",
        "beginner": {
            "what": "A live list of every program and background task currently running on your PC.",
            "why": "Helps you see which specific app is using the most memory or processor power.",
            "how": "Each program has a name and a unique ID number (PID). You cannot accidentally kill system tasks here.",
            "next": "Use the search box or sort by Memory/CPU to find heavy apps.",
        },
        "technical": {
            "definition": "Active OS process instances enumerated every 2.5s in a dedicated background thread.",
            "source": "psutil.process_iter(attrs=['pid', 'name', 'memory_info']) + delta cpu_percent.",
            "units": "PID (integer), CPU (%), RSS Memory (MB/GB, %).",
            "calculation": "Bulk enumeration omits slow per-process exe/status calls; full metadata is fetched on demand by PID.",
        },
    },
    "storage": {
        "title": "Storage & Disk Analysis",
        "beginner": {
            "what": "Shows how full your permanent drives are and which folders or large files take up the most room.",
            "why": "Windows needs free drive space for updates and temporary files to run smoothly.",
            "how": "A full drive is different from a busy drive—both can slow things down in different ways.",
            "next": "Click Analyze Storage on a folder (like Downloads) to safely find large or duplicate files.",
        },
        "technical": {
            "definition": "Single-pass os.scandir() directory traversal computing folder sizes, top files, extension categories, and optional SHA-256 duplicates.",
            "source": "psutil.disk_partitions(), psutil.disk_usage(), and bounded ScanService background jobs.",
            "units": "Bytes (MB/GB/TB) and entry counts.",
            "calculation": "Skips symlinks/junctions, enforces depth/entry/timeout limits, and caches results for 5 minutes.",
        },
    },
    "network": {
        "title": "Network Monitoring",
        "beginner": {
            "what": "Shows how much data your computer is sending (upload) and receiving (download) over Wi-Fi or Ethernet.",
            "why": "Large background downloads can make video calls or web browsing feel slower.",
            "how": "Active data transfer does not equal your internet plan's maximum speed.",
            "next": "If throughput is high unexpectedly, check for cloud syncs or Windows/game updates.",
        },
        "technical": {
            "definition": "Cumulative interface byte/packet counters and 1-second delta throughput (Mbps) without packet inspection.",
            "source": "psutil.net_io_counters(), psutil.net_if_addrs(), psutil.net_if_stats().",
            "units": "Bytes, packets, Mbps, and link speed (Mbps).",
            "calculation": "Throughput = (delta_bytes * 8) / (elapsed_seconds * 1,000,000).",
        },
    },
    "startup": {
        "title": "Startup Applications",
        "beginner": {
            "what": "Programs configured to open automatically whenever you turn on Windows.",
            "why": "Too many startup apps can make your PC take longer to boot and use memory in the background.",
            "how": "PANOPTIS only reads this list—it never changes your Windows startup settings.",
            "next": "If you see non-essential apps here, you can disable them safely in Windows Settings.",
        },
        "technical": {
            "definition": "Read-only inspection of HKCU/HKLM Run & RunOnce registry keys and Windows Startup folders.",
            "source": "winreg (KEY_READ) and os.scandir() on Startup directories.",
            "units": "Entry count, executable availability, and duplicate name detection.",
            "calculation": "Refreshed every 60 seconds; does not modify registry hives.",
        },
    },
    "rca": {
        "title": "Root Cause Analysis (RCA)",
        "beginner": {
            "what": "Automatically checks CPU, RAM, disk, and network together to find the main reason your PC feels slow.",
            "why": "Instead of guessing, you get a plain-English answer backed by actual numbers.",
            "how": "The score (0-100) shows how strongly the evidence points to that cause.",
            "next": "Review the Primary Root Cause card and follow the safe manual recommendations.",
        },
        "technical": {
            "definition": "Hybrid rule-scoring correlation engine + Gemini AI reasoning over cached telemetry and 60s rolling history.",
            "source": "MonitoringService cache, rolling 60s deque, SystemSnapshot DB rows, and GeminiClient.",
            "units": "Rule-based Evidence Score (0-100, non-probabilistic) and severity tier.",
            "calculation": "Penalizes temporary spikes via sustained_ratio_min; falls back deterministically if AI is unavailable.",
        },
    },
    "recommendations": {
        "title": "AI Recommendations",
        "beginner": {
            "what": "Personalized, step-by-step suggestions to help your PC run more smoothly.",
            "why": "Turns complex system numbers into safe, practical actions you can choose to do yourself.",
            "how": "Use 'Recheck System' after making a change to verify if the problem improved.",
            "next": "Nothing is ever changed automatically—you stay in full control.",
        },
        "technical": {
            "definition": "Deduplicated, priority-ranked recommendation lifecycle (active, completed, dismissed, resolved).",
            "source": "Rule engine + RCA output + optional Gemini refinement with unsafe-action filtering.",
            "units": "Priority tier, Evidence Score (0-100), Estimated Impact, and Difficulty.",
            "calculation": "Before-and-after validation compares baseline_metrics against live telemetry on recheck.",
        },
    },
    "assistant": {
        "title": "AI Investigation Assistant",
        "beginner": {
            "what": "A chat assistant where you can ask questions about your computer in everyday language.",
            "why": "You don't need to know technical commands—just ask 'Why is my C drive full?' or 'What is using my RAM?'",
            "how": "It uses read-only tools to check your real PC numbers before answering.",
            "next": "Try one of the quick question buttons above the chat.",
        },
        "technical": {
            "definition": "Gemini Function Calling orchestrator restricted to the 17-tool read-only TOOL_REGISTRY allowlist.",
            "source": "PanoptisAgent + MonitoringService + ScanService + NDJSON streaming.",
            "units": "Structured JSON reports with tool evidence and limitations.",
            "calculation": "Enforces max_tool_calls, argument validation, and local fast-path for simple factual queries.",
        },
    },
    "history": {
        "title": "Investigation History",
        "beginner": {
            "what": "A saved log of your past AI questions and Root Cause Analysis checks.",
            "why": "Lets you look back at what was happening on your PC earlier.",
            "how": "Click any saved item to view its full evidence and recommendations.",
            "next": "Deleting history here only clears PANOPTIS's log—never your Windows files.",
        },
        "technical": {
            "definition": "SQLite-persisted Investigation and InvestigationEvidence records.",
            "source": "SQLAlchemy models (investigations, investigation_evidence).",
            "units": "ISO-8601 timestamps, evidence JSON, and duration_ms.",
            "calculation": "Indexed by investigation_type and created_at; supports dual-mode presentation without altering saved facts.",
        },
    },
    "settings": {
        "title": "Settings & Preferences",
        "beginner": {
            "what": "Control how PANOPTIS explains things (Beginner or Technical) and manage your Gemini AI key.",
            "why": "Lets you customize PANOPTIS to match your comfort level.",
            "how": "Your API key is always hidden after saving and never shown in plain text.",
            "next": "Use 'Test AI Connection' to verify your Gemini key works.",
        },
        "technical": {
            "definition": "Runtime configuration, masked API credential status, SQLite record counts, and preference persistence.",
            "source": "ApplicationSetting table and Flask app.config / environment variables.",
            "units": "Model identifier, masked key, and row counts.",
            "calculation": "Sensitive credentials are never stored in SQLite ApplicationSetting rows.",
        },
    },
}


def normalize_mode(mode: str | None) -> str:
    if isinstance(mode, str) and mode.strip().lower() in VALID_MODES:
        return mode.strip().lower()
    return "beginner"


def build_feature_explanation(feature: str, metrics: dict | None = None) -> dict:
    """Return a unified dual-mode (beginner + technical) explanation payload for a feature."""
    feat = (feature or "dashboard").strip().lower()
    metrics = metrics or {}
    now_iso = datetime.now(timezone.utc).isoformat()

    if feat in ("memory", "ram"):
        mem = metrics.get("memory") or {}
        pct = mem.get("percent", 0)
        avail = mem.get("available_formatted", "Unavailable")
        total = mem.get("total_formatted", "Unavailable")
        used = mem.get("used_formatted", "Unavailable")
        sev = "critical" if pct >= 90 else ("high" if pct >= 80 else "normal")
        return {
            "feature": "memory_monitoring",
            "metric": "memory_utilization",
            "value": pct,
            "unit": "%",
            "severity": sev,
            "beginner": {
                "title": "Memory is almost full" if pct >= 85 else "Memory (RAM) usage",
                "explanation": (
                    f"Your computer is using {pct}% of its temporary workspace ({used} of {total}), leaving {avail} free. "
                    + ("This is very full and may make apps feel slow." if pct >= 85 else "There is comfortable room for your open apps.")
                ),
                "why_it_matters": "RAM holds open apps and browser tabs—unlike permanent storage where files stay saved.",
                "suggested_action": "Close unused browser tabs or apps if free memory gets low." if pct >= 80 else "No action needed right now.",
            },
            "technical": {
                "title": "Physical Memory Utilization",
                "explanation": f"Physical RAM utilization is {pct}% ({used} allocated / {total} total), with {avail} available.",
                "why_it_matters": "Sustained low available physical memory increases memory pressure and may lead to paging.",
                "suggested_action": "Inspect top working-set processes on /processes or /performance.",
                "limitations": "Direct Windows page-fault rate is not separately sampled; do not assume paging without I/O correlation.",
            },
            "timestamp": now_iso,
        }

    if feat == "cpu":
        cpu = metrics.get("cpu") or {}
        info = metrics.get("cpu_info") or {}
        pct = cpu.get("overall_percent", 0)
        cores = info.get("logical_cores", cpu.get("core_count_logical", "?"))
        sev = "critical" if pct >= 90 else ("high" if pct >= 75 else "normal")
        return {
            "feature": "cpu_monitoring",
            "metric": "cpu_utilization",
            "value": pct,
            "unit": "%",
            "severity": sev,
            "beginner": {
                "title": "Processor is working very hard" if pct >= 75 else "Processor (CPU) usage",
                "explanation": (
                    f"Your computer's brain (processor) is at {pct}% capacity. "
                    + ("Several tasks are competing for attention right now." if pct >= 75 else "It has plenty of breathing room.")
                ),
                "why_it_matters": "When the processor stays near 100%, clicks and programs can feel sluggish.",
                "suggested_action": "Check which app is at the top of the CPU list and wait for background tasks to finish." if pct >= 75 else "No action needed.",
            },
            "technical": {
                "title": "Aggregate Logical Processor Utilization",
                "explanation": f"CPU utilization is {pct}% averaged across {cores} logical processors (1s sampling interval).",
                "why_it_matters": "Sustained utilization above 75-90% indicates compute contention across runnable threads.",
                "suggested_action": "Review per-process CPU% delta and sustained history window.",
                "limitations": "Single-second spikes do not confirm sustained bottlenecks.",
            },
            "timestamp": now_iso,
        }

    if feat == "storage":
        disks = metrics.get("disks") or {}
        summary = disks.get("summary") or {}
        pct = summary.get("percent", 0)
        free = summary.get("free_formatted", "Unavailable")
        total = summary.get("total_formatted", "Unavailable")
        sev = "critical" if pct >= 93 else ("high" if pct >= 85 else "normal")
        return {
            "feature": "storage_analysis",
            "metric": "disk_space_used",
            "value": pct,
            "unit": "%",
            "severity": sev,
            "beginner": {
                "title": "Storage is getting full" if pct >= 85 else "Storage space",
                "explanation": f"Your drives are {pct}% full with {free} of free space left out of {total}.",
                "why_it_matters": "Windows needs free permanent space for updates and temporary work files.",
                "suggested_action": "Scan a folder like Downloads to find large or duplicate files you no longer need." if pct >= 85 else "Plenty of storage space is available.",
            },
            "technical": {
                "title": "Logical Volume Capacity",
                "explanation": f"Aggregate mounted drive utilization is {pct}% ({free} free / {total} total).",
                "why_it_matters": "Capacity >= 85-93% can degrade NTFS/SSD write performance and block OS updates.",
                "suggested_action": "Run single-pass os.scandir() analysis on target directories.",
                "limitations": "Capacity exhaustion is distinct from real-time disk I/O contention.",
            },
            "timestamp": now_iso,
        }

    # Generic fallback using FEATURE_HELP
    help_entry = FEATURE_HELP.get(feat, FEATURE_HELP["dashboard"])
    return {
        "feature": feat,
        "metric": feat,
        "value": None,
        "unit": "",
        "severity": "normal",
        "beginner": {
            "title": help_entry["title"],
            "explanation": help_entry["beginner"]["what"],
            "why_it_matters": help_entry["beginner"]["why"],
            "suggested_action": help_entry["beginner"]["next"],
        },
        "technical": {
            "title": help_entry["title"],
            "explanation": help_entry["technical"]["definition"],
            "why_it_matters": f"Source: {help_entry['technical']['source']}",
            "suggested_action": help_entry["technical"]["calculation"],
            "limitations": f"Units: {help_entry['technical']['units']}",
        },
        "timestamp": now_iso,
    }


def derive_dual_rca_views(report: dict) -> dict:
    """Derive consistent Beginner and Technical presentation views from one RCA report."""
    primary = report.get("primary_root_cause") or {}
    cat = primary.get("category", "insufficient_evidence")
    score = primary.get("evidence_score", 0)
    sev = primary.get("severity", "normal")
    title = primary.get("title", "System Analysis")
    tech_expl = primary.get("explanation") or report.get("summary") or ""

    if cat == "insufficient_evidence":
        beg_title = "Your computer looks healthy"
        beg_expl = "No major slowdown cause was found in the current measurements. Your CPU, memory, and storage are within normal limits."
        beg_why = "Everything is running smoothly without obvious resource pressure."
    elif cat == "memory":
        beg_title = "Your computer's temporary memory (RAM) is getting full"
        beg_expl = f"Too many apps or browser tabs are using your available memory at once. ({tech_expl})"
        beg_why = "When RAM fills up, Windows has to juggle data, which can make switching apps feel slow."
    elif cat == "cpu":
        beg_title = "Your processor (CPU) is working very hard"
        beg_expl = f"One or more programs are asking your processor to do heavy work right now. ({tech_expl})"
        beg_why = "A busy processor can cause apps to hesitate or lag."
    elif cat == "disk":
        beg_title = "Your storage drive is busy or nearly full"
        beg_expl = f"Your drive is either running low on free space or handling heavy file activity. ({tech_expl})"
        beg_why = "Heavy file activity or a nearly full drive can slow down opening apps and saving files."
    elif cat == "combined":
        beg_title = "Multiple parts of your PC are busy at the same time"
        beg_expl = f"Your memory and processor or disk are under pressure together. ({tech_expl})"
        beg_why = "Combined pressure makes your whole computer feel sluggish until some workload is reduced."
    else:
        beg_title = title
        beg_expl = tech_expl
        beg_why = "This condition was flagged from your live system measurements."

    return {
        "beginner": {
            "title": beg_title,
            "summary": beg_expl,
            "why_it_matters": beg_why,
            "score_label": f"Confidence indicator: {score} out of 100",
        },
        "technical": {
            "title": title,
            "summary": tech_expl,
            "why_it_matters": f"Rule-based Evidence Score: {score}/100 (Severity: {sev}, Category: {cat}). Non-probabilistic heuristic.",
            "score_label": f"Evidence Score: {score}/100",
        },
    }


def format_error_for_mode(technical_msg: str, mode: str = "beginner") -> str:
    """Return an understandable error message without exposing secrets or sensitive paths."""
    if normalize_mode(mode) == "technical":
        return f"Diagnostic error: {technical_msg}"
    return "PANOPTIS could not complete that check right now. Please try again in a moment."
