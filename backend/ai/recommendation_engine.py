"""Rule-based AI Recommendation Engine for PANOPTIS (read-only manual guidance)."""

from collections import Counter
from config import Config
from backend.ai.rca_engine import analyze_root_causes

PRIORITY_ORDER = {
    "critical": 5,
    "high": 4,
    "medium": 3,
    "low": 2,
    "informational": 1,
}

# Never recommend closing/disabling core Windows or security processes
ESSENTIAL_PROCESS_NAMES = {
    "system",
    "system idle process",
    "registry",
    "memcompression",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "dwm.exe",
    "explorer.exe",
    "winlogon.exe",
    "fontdrvhost.exe",
    "sihost.exe",
    "taskhostw.exe",
    "msmpeng.exe",
    "nissrv.exe",
    "securityhealthservice.exe",
}

ESSENTIAL_STARTUP_KEYWORDS = (
    "windows",
    "defender",
    "security",
    "antivirus",
    "realtek",
    "intel",
    "amd",
    "nvidia",
)


def _is_essential_process(name: str) -> bool:
    return (name or "").strip().lower() in ESSENTIAL_PROCESS_NAMES


def _score_to_priority(score: int, sustained: bool = True) -> str:
    if score >= 88 and sustained:
        return "critical"
    if score >= 70:
        return "high"
    if score >= 48:
        return "medium"
    if score >= 30:
        return "low"
    return "informational"


def generate_rule_recommendations(
    metrics: dict,
    rca_result: dict | None = None,
    thresholds: dict | None = None,
) -> dict:
    """Generate personalized, evidence-based manual recommendations from system metrics & RCA."""
    cfg = dict(Config.RECOMMENDATION_THRESHOLDS)
    if thresholds:
        cfg.update(thresholds)

    if rca_result is None:
        rca_result = analyze_root_causes(metrics)

    system_info = metrics.get("system_info") or {}
    cpu = metrics.get("cpu") or {}
    memory = metrics.get("memory") or {}
    disks = metrics.get("disks") or {}
    disk_io = metrics.get("disk_io")
    net_stats = metrics.get("network_stats") or {}
    net_ifaces = metrics.get("network_interfaces") or []
    processes = metrics.get("processes") or []
    startup_apps = metrics.get("startup_apps") or {}
    cached_scan = metrics.get("cached_storage_scan")
    history = metrics.get("history") or []
    db_snapshots = metrics.get("db_snapshots") or []

    total_ram_bytes = float(memory.get("total_bytes") or system_info.get("total_ram_bytes") or 0)
    total_ram_gb = round(total_ram_bytes / (1024 ** 3), 1) if total_ram_bytes > 0 else None
    ram_pct = float(memory.get("percent") or 0.0)
    avail_mb = round(float(memory.get("available_bytes") or 0) / (1024 * 1024), 1)
    cpu_pct = float(cpu.get("overall_percent") or 0.0)
    disk_io_mb = float((disk_io or {}).get("total_mb_s") or 0.0)
    net_mbps = float(net_stats.get("throughput_mbps") or 0.0)

    drives = disks.get("drives") or []
    fullest_drive = max(drives, key=lambda d: d.get("percent", 0.0), default=None)
    max_disk_pct = float(fullest_drive.get("percent", 0.0)) if fullest_drive else 0.0

    candidates_by_cat = {c["category"]: c for c in (rca_result.get("candidates") or [])}
    recs: list[dict] = []
    limitations = list(rca_result.get("limitations") or [])

    # Filter user-facing processes (never suggest closing core OS/security processes)
    user_procs_mem = [
        p for p in sorted(processes, key=lambda x: x.get("memory_bytes", 0), reverse=True)
        if not _is_essential_process(p.get("name", ""))
    ]
    user_procs_cpu = [
        p for p in sorted(processes, key=lambda x: x.get("cpu_percent", 0.0), reverse=True)
        if not _is_essential_process(p.get("name", ""))
    ]

    # --- A. RAM Optimization ---
    mem_cand = candidates_by_cat.get("memory")
    if mem_cand or ram_pct >= cfg["ram_high"] or avail_mb <= cfg["ram_low_available_mb"]:
        score = mem_cand["evidence_score"] if mem_cand else (78 if ram_pct >= cfg["ram_critical"] else 62)
        sustained = bool((mem_cand or {}).get("supporting_metrics", {}).get("sustained", len(history) < 5))
        priority = _score_to_priority(score, sustained=sustained)

        top_apps = [
            f"{p['name']} ({round(p.get('memory_bytes', 0) / (1024 * 1024), 0):.0f} MB)"
            for p in user_procs_mem[:3]
            if p.get("memory_bytes", 0) >= 150 * 1024 * 1024
        ]
        actions = []
        for p in user_procs_mem[:2]:
            pname = p["name"]
            if "chrome" in pname.lower() or "edge" in pname.lower() or "firefox" in pname.lower():
                actions.append(f"Close unused tabs or windows in {pname} if not currently needed.")
            else:
                actions.append(f"If {pname} is not currently required, closing it may reduce memory pressure.")
        if not actions:
            actions.append("Close unused browser tabs or memory-intensive applications.")
        actions.append("Keep only the applications needed for your current task open and recheck RAM.")

        ram_context = f" (out of {total_ram_gb} GB installed)" if total_ram_gb else ""
        reason = (
            f"RAM utilization is {ram_pct}%{ram_context} with {avail_mb} MB available."
            + (f" Top memory consumers include {', '.join(top_apps)}." if top_apps else "")
        )
        recs.append(
            {
                "recommendation_key": "memory_pressure",
                "title": "Reduce memory pressure by closing unused applications",
                "category": "memory",
                "priority": priority,
                "evidence_score": score,
                "estimated_impact": "high" if priority in ("critical", "high") else "medium",
                "difficulty": "easy",
                "reason": reason,
                "suggested_actions": actions,
                "supporting_evidence": [
                    {"metric": "RAM usage", "value": ram_pct, "unit": "%"},
                    {"metric": "Available RAM", "value": avail_mb, "unit": "MB"},
                ] + ([{"metric": "Total RAM", "value": total_ram_gb, "unit": "GB"}] if total_ram_gb else []),
                "expected_benefit": "Reduced memory pressure and potentially improved system responsiveness.",
                "baseline_metrics": {"ram_percent": ram_pct, "available_mb": avail_mb},
            }
        )

    # --- B. CPU Optimization ---
    cpu_cand = candidates_by_cat.get("cpu")
    if cpu_cand or cpu_pct >= cfg["cpu_high"]:
        score = cpu_cand["evidence_score"] if cpu_cand else 60
        sustained = bool((cpu_cand or {}).get("supporting_metrics", {}).get("sustained", False))
        priority = _score_to_priority(score, sustained=sustained)
        top_cpu = [
            f"{p['name']} ({p.get('cpu_percent', 0)}%)"
            for p in user_procs_cpu[:3]
            if p.get("cpu_percent", 0.0) >= 8.0
        ]
        actions = [
            f"Review whether {p['name']} ({p.get('cpu_percent', 0)}% CPU) is currently required."
            for p in user_procs_cpu[:2]
            if p.get("cpu_percent", 0.0) >= 8.0
        ] or ["Wait for any active background builds, updates, or scans to finish."]
        actions.append("Avoid launching additional heavy workloads while CPU usage remains elevated.")

        recs.append(
            {
                "recommendation_key": "cpu_contention",
                "title": "Reduce sustained CPU workload" if sustained else "Monitor temporary CPU usage spike",
                "category": "cpu",
                "priority": priority,
                "evidence_score": score,
                "estimated_impact": "high" if sustained else "low",
                "difficulty": "easy",
                "reason": (
                    f"CPU utilization is {cpu_pct}% ({'sustained' if sustained else 'temporary spike'})."
                    + (f" Top CPU processes: {', '.join(top_cpu)}." if top_cpu else "")
                ),
                "suggested_actions": actions,
                "supporting_evidence": [{"metric": "CPU usage", "value": cpu_pct, "unit": "%"}],
                "expected_benefit": "Lower processor contention and smoother application responsiveness.",
                "baseline_metrics": {"cpu_percent": cpu_pct},
            }
        )

    # --- C. Storage Optimization ---
    if fullest_drive and max_disk_pct >= cfg["disk_space_high"]:
        score = 82 if max_disk_pct >= cfg["disk_space_critical"] else 62
        priority = _score_to_priority(score, sustained=True)
        drive_name = fullest_drive.get("mountpoint", "C:\\")
        free_str = fullest_drive.get("free_formatted", "low")
        actions = [
            f"Open the PANOPTIS Storage tab to inspect the largest folders and files on {drive_name}.",
            "Manually review and move large personal files, installers, or archives you no longer need on this drive.",
        ]
        evidence = [
            {"metric": f"Drive {drive_name} used", "value": max_disk_pct, "unit": "%"},
            {"metric": f"Drive {drive_name} free", "value": free_str, "unit": ""},
        ]
        if cached_scan and isinstance(cached_scan, dict):
            top_files = cached_scan.get("files") or []
            if top_files:
                evidence.append(
                    {
                        "metric": "Largest scanned file",
                        "value": f"{top_files[0].get('name')} ({top_files[0].get('size_formatted')})",
                        "unit": "",
                    }
                )

        recs.append(
            {
                "recommendation_key": "low_storage",
                "title": f"Free up storage space on {drive_name}",
                "category": "storage",
                "priority": priority,
                "evidence_score": score,
                "estimated_impact": "medium",
                "difficulty": "easy",
                "reason": f"Drive {drive_name} is {max_disk_pct}% full with only {free_str} free space remaining.",
                "suggested_actions": actions,
                "supporting_evidence": evidence,
                "expected_benefit": "More free disk headroom for Windows updates, caches, and normal file operations.",
                "baseline_metrics": {"max_disk_percent": max_disk_pct},
            }
        )

    # --- D. Disk Performance Optimization ---
    if disk_io_mb >= cfg["disk_io_high_mb_s"]:
        score = 72 if disk_io_mb >= 120.0 else 54
        priority = _score_to_priority(score, sustained=len(history) >= 5)
        recs.append(
            {
                "recommendation_key": "disk_io_contention",
                "title": "Allow heavy disk operations to complete",
                "category": "disk",
                "priority": priority,
                "evidence_score": score,
                "estimated_impact": "medium",
                "difficulty": "easy",
                "reason": f"Disk throughput is elevated at {disk_io_mb} MB/s. High throughput alone does not prove a bottleneck, but concurrent disk-heavy tasks may slow file access.",
                "suggested_actions": [
                    "Wait for active downloads, backups, or file transfers to finish before starting another disk-intensive task."
                ],
                "supporting_evidence": [{"metric": "Disk I/O throughput", "value": disk_io_mb, "unit": "MB/s"}],
                "expected_benefit": "Reduced disk queue contention and faster file responsiveness.",
                "baseline_metrics": {"disk_io_mb_s": disk_io_mb},
            }
        )

    # --- E. Startup Application Optimization ---
    startup_entries = startup_apps.get("entries") or []
    non_essential_startup = [
        e for e in startup_entries
        if e.get("status") == "Available"
        and not any(k in (e.get("name") or "").lower() for k in ESSENTIAL_STARTUP_KEYWORDS)
    ]
    if len(non_essential_startup) >= 6:
        sample_names = ", ".join(e["name"] for e in non_essential_startup[:4])
        recs.append(
            {
                "recommendation_key": "startup_optimization",
                "title": "Review non-essential Windows startup applications",
                "category": "startup",
                "priority": "low",
                "evidence_score": 42,
                "estimated_impact": "medium",
                "difficulty": "easy",
                "reason": f"{len(startup_entries)} startup entries were detected ({len(non_essential_startup)} non-core entries including {sample_names}).",
                "suggested_actions": [
                    "Open Windows Task Manager -> Startup apps and review whether non-essential apps need to launch at boot.",
                    "Do not disable Windows security or hardware driver entries.",
                ],
                "supporting_evidence": [
                    {"metric": "Total startup entries", "value": len(startup_entries), "unit": "apps"}
                ],
                "expected_benefit": "Faster Windows boot times and lower idle background memory usage.",
                "baseline_metrics": {"startup_count": len(startup_entries)},
            }
        )

    # --- F. Network Optimization ---
    up_speeds = [i["speed_mbps"] for i in net_ifaces if i.get("is_up") and i.get("speed_mbps")]
    link_speed = max(up_speeds) if up_speeds else None
    if net_mbps >= cfg["net_high_mbps"] or (link_speed and (net_mbps / link_speed) * 100.0 >= 70.0):
        recs.append(
            {
                "recommendation_key": "network_usage",
                "title": "Review heavy background network activity",
                "category": "network",
                "priority": "medium",
                "evidence_score": 52,
                "estimated_impact": "medium",
                "difficulty": "easy",
                "reason": f"Measured network throughput is {net_mbps} Mbps, which may affect responsiveness if large downloads are running.",
                "suggested_actions": [
                    "Check if large cloud syncs, game updates, or browser downloads are active and pause them if not needed right now."
                ],
                "supporting_evidence": [{"metric": "Network throughput", "value": net_mbps, "unit": "Mbps"}],
                "expected_benefit": "Improved internet responsiveness for active video calls or browsing.",
                "baseline_metrics": {"net_mbps": net_mbps},
            }
        )

    # --- G. Background Application Optimization (Multi-instance / Extended load) ---
    proc_counts = Counter(p.get("name", "") for p in user_procs_mem if p.get("memory_bytes", 0) >= 80 * 1024 * 1024)
    multi_instance = [name for name, cnt in proc_counts.items() if cnt >= 4]
    if len(user_procs_mem) >= 12 and (multi_instance or len(candidates_by_cat.get("background_interference", {}).get("contributing_processes", [])) >= 2):
        if "memory_pressure" not in {r["recommendation_key"] for r in recs}:
            detail = f"Multiple instances detected for {', '.join(multi_instance[:2])}." if multi_instance else "Several background apps are active."
            recs.append(
                {
                    "recommendation_key": "background_apps",
                    "title": "Review background and multi-instance applications",
                    "category": "background",
                    "priority": "medium",
                    "evidence_score": 48,
                    "estimated_impact": "medium",
                    "difficulty": "easy",
                    "reason": f"Multiple background applications are consuming system memory. {detail}",
                    "suggested_actions": [
                        "Review open background apps in the system tray and close any that are not currently needed."
                    ],
                    "supporting_evidence": [
                        {"metric": "Active user processes", "value": len(user_procs_mem), "unit": "processes"}
                    ],
                    "expected_benefit": "More available RAM and lower background CPU wakeups.",
                    "baseline_metrics": {"ram_percent": ram_pct},
                }
            )

    # --- H. Combined Performance Optimization ---
    if "combined" in candidates_by_cat:
        comb = candidates_by_cat["combined"]
        recs.append(
            {
                "recommendation_key": "combined_pressure",
                "title": "Reduce combined multi-resource workload",
                "category": "combined",
                "priority": _score_to_priority(comb["evidence_score"], sustained=True),
                "evidence_score": comb["evidence_score"],
                "estimated_impact": "high",
                "difficulty": "easy",
                "reason": comb["explanation"],
                "suggested_actions": [
                    "Close non-essential memory- or CPU-heavy applications first, then allow background disk activity to settle before reopening tools."
                ],
                "supporting_evidence": [
                    {"metric": "RAM usage", "value": ram_pct, "unit": "%"},
                    {"metric": "CPU usage", "value": cpu_pct, "unit": "%"},
                ],
                "expected_benefit": "Relieves simultaneous resource bottlenecks across memory, CPU, and disk.",
                "baseline_metrics": {"ram_percent": ram_pct, "cpu_percent": cpu_pct, "disk_io_mb_s": disk_io_mb},
            }
        )

    # --- I. Hardware Upgrade Recommendation (ONLY with sufficient historical evidence) ---
    high_ram_snaps = [s for s in db_snapshots if (s.get("memory_usage") or 0.0) >= 85.0]
    if (
        len(db_snapshots) >= cfg["hardware_upgrade_min_snapshots"]
        and len(high_ram_snaps) >= cfg["hardware_upgrade_min_snapshots"]
        and (total_ram_gb is None or total_ram_gb <= cfg["hardware_upgrade_ram_ceiling_gb"])
    ):
        recs.append(
            {
                "recommendation_key": "hardware_ram_upgrade",
                "title": "Consider a RAM upgrade for recurring heavy workloads",
                "category": "hardware",
                "priority": "low",
                "evidence_score": 65,
                "estimated_impact": "high",
                "difficulty": "advanced",
                "reason": (
                    f"Historical records show recurring high memory pressure (>= 85% in {len(high_ram_snaps)}/{len(db_snapshots)} saved snapshots)"
                    + (f" on a {total_ram_gb} GB RAM system." if total_ram_gb else ".")
                ),
                "suggested_actions": [
                    "If your regular workflow requires running multiple heavy applications simultaneously, check whether your PC supports additional RAM."
                ],
                "supporting_evidence": [
                    {"metric": "High-RAM snapshots", "value": f"{len(high_ram_snaps)}/{len(db_snapshots)}", "unit": "snapshots"}
                ],
                "expected_benefit": "Greater headroom for multitasking without frequent memory pressure.",
                "baseline_metrics": {"ram_percent": ram_pct},
            }
        )

    # --- J. Healthy System Recommendation ---
    if not recs:
        recs.append(
            {
                "recommendation_key": "system_healthy",
                "title": "System operating within normal limits",
                "category": "healthy",
                "priority": "informational",
                "evidence_score": 0,
                "estimated_impact": "low",
                "difficulty": "easy",
                "reason": "Your system is operating within normal resource limits. No immediate optimization is required.",
                "suggested_actions": ["No action needed. Continue normal use."],
                "supporting_evidence": [
                    {"metric": "CPU usage", "value": cpu_pct, "unit": "%"},
                    {"metric": "RAM usage", "value": ram_pct, "unit": "%"},
                    {"metric": "Available RAM", "value": avail_mb, "unit": "MB"},
                ],
                "expected_benefit": "System is already responsive and healthy.",
                "baseline_metrics": {"cpu_percent": cpu_pct, "ram_percent": ram_pct},
            }
        )

    # Sort by priority descending, then evidence_score descending
    recs.sort(
        key=lambda r: (PRIORITY_ORDER.get(r["priority"], 0), r["evidence_score"]),
        reverse=True,
    )

    return {
        "system_summary": rca_result.get("summary") or recs[0]["reason"],
        "recommendations": recs,
        "limitations": list(dict.fromkeys(limitations)),
        "top_processes": rca_result.get("top_processes") or [],
    }


def evaluate_recommendation_resolution(
    rec_key: str,
    baseline_metrics: dict,
    current_metrics: dict,
    thresholds: dict | None = None,
) -> dict:
    """Compare baseline vs current metrics to verify if a condition has resolved."""
    cfg = dict(Config.RECOMMENDATION_THRESHOLDS)
    if thresholds:
        cfg.update(thresholds)

    mem = current_metrics.get("memory") or {}
    cpu = current_metrics.get("cpu") or {}
    disks = current_metrics.get("disks") or {}
    disk_io = current_metrics.get("disk_io") or {}

    cur_ram = float(mem.get("percent") or 0.0)
    cur_avail_mb = round(float(mem.get("available_bytes") or 0) / (1024 * 1024), 1)
    cur_cpu = float(cpu.get("overall_percent") or 0.0)
    cur_dio = float(disk_io.get("total_mb_s") or 0.0)
    drives = disks.get("drives") or []
    cur_disk = max((float(d.get("percent") or 0.0) for d in drives), default=0.0)

    resolved = False
    summary = "Condition is still present."

    if rec_key in ("memory_pressure", "background_apps", "hardware_ram_upgrade"):
        base_ram = baseline_metrics.get("ram_percent")
        if cur_ram < cfg["ram_high"] and cur_avail_mb > cfg["ram_low_available_mb"]:
            resolved = True
            summary = f"Memory pressure has decreased following the recommendation (RAM: {base_ram}% -> {cur_ram}%, Available: {cur_avail_mb} MB)."
        else:
            summary = f"Memory pressure remains elevated (RAM: {cur_ram}%, Available: {cur_avail_mb} MB)."

    elif rec_key == "cpu_contention":
        base_cpu = baseline_metrics.get("cpu_percent")
        if cur_cpu < cfg["cpu_high"]:
            resolved = True
            summary = f"CPU usage has returned to normal range ({base_cpu}% -> {cur_cpu}%)."
        else:
            summary = f"CPU usage remains elevated at {cur_cpu}%."

    elif rec_key == "low_storage":
        base_disk = baseline_metrics.get("max_disk_percent")
        if cur_disk < cfg["disk_space_high"]:
            resolved = True
            summary = f"Disk space pressure has decreased ({base_disk}% -> {cur_disk}%)."
        else:
            summary = f"Disk usage remains at {cur_disk}%."

    elif rec_key == "disk_io_contention":
        if cur_dio < cfg["disk_io_high_mb_s"]:
            resolved = True
            summary = f"Disk I/O throughput has subsided to {cur_dio} MB/s."
        else:
            summary = f"Disk I/O remains elevated at {cur_dio} MB/s."

    elif rec_key == "combined_pressure":
        if cur_ram < cfg["ram_high"] and cur_cpu < cfg["cpu_high"]:
            resolved = True
            summary = f"Combined resource pressure has subsided (RAM: {cur_ram}%, CPU: {cur_cpu}%)."
        else:
            summary = f"Resource pressure is still active (RAM: {cur_ram}%, CPU: {cur_cpu}%)."

    return {
        "resolved": resolved,
        "validation_summary": summary,
        "latest_metrics": {
            "ram_percent": cur_ram,
            "available_mb": cur_avail_mb,
            "cpu_percent": cur_cpu,
            "max_disk_percent": cur_disk,
            "disk_io_mb_s": cur_dio,
        },
    }
