"""Rule-based Root Cause Analysis (RCA) and evidence-based scoring engine."""

from datetime import datetime, timezone
from config import Config


def _score_to_severity(score: int) -> str:
    if score >= 85:
        return "critical"
    if score >= 65:
        return "high"
    if score >= 40:
        return "moderate"
    return "normal"


def _compute_sustained_stats(history: list[dict], key: str, threshold: float) -> tuple[int, int, float]:
    """Return (total_samples, above_threshold_samples, ratio) for a history metric."""
    vals = [s.get(key) for s in history if isinstance(s.get(key), (int, float))]
    if not vals:
        return 0, 0, 0.0
    above = sum(1 for v in vals if v >= threshold)
    return len(vals), above, round(above / len(vals), 2)


def analyze_root_causes(metrics: dict, thresholds: dict | None = None) -> dict:
    """Analyze collected system metrics and rank root cause candidates by evidence score.

    Note: Evidence scores (0-100) are transparent rule-based indicators derived from
    measured thresholds, duration, headroom, and process contributions—not calibrated
    statistical probabilities.
    """
    cfg = dict(Config.RCA_THRESHOLDS)
    if thresholds:
        cfg.update(thresholds)

    cpu = metrics.get("cpu") or {}
    memory = metrics.get("memory") or {}
    disks = metrics.get("disks") or {}
    disk_io = metrics.get("disk_io")
    net_stats = metrics.get("network_stats") or {}
    net_ifaces = metrics.get("network_interfaces") or []
    processes = metrics.get("processes") or []
    startup_apps = metrics.get("startup_apps") or {}
    history = metrics.get("history") or []
    db_snapshots = metrics.get("db_snapshots") or []

    limitations: list[str] = []
    evidence_items: list[dict] = []
    candidates: list[dict] = []

    if len(history) < cfg["min_history_samples"]:
        limitations.append(
            f"Limited short-term history ({len(history)} sample(s)); sustained duration cannot be fully confirmed."
        )
    if disk_io is None:
        limitations.append("Real-time disk I/O throughput counters were unavailable.")
    if not processes:
        limitations.append("Running process breakdown was unavailable during this cycle.")

    # Helper to format top processes
    procs_by_mem = sorted(processes, key=lambda p: p.get("memory_bytes", 0), reverse=True)
    procs_by_cpu = sorted(processes, key=lambda p: p.get("cpu_percent", 0.0), reverse=True)

    # --- A. Memory Bottleneck ---
    ram_pct = float(memory.get("percent") or 0.0)
    avail_mb = round(float(memory.get("available_bytes") or 0) / (1024 * 1024), 1)
    swap_pct = float((memory.get("swap") or {}).get("percent") or 0.0)
    mem_samples, mem_above, mem_ratio = _compute_sustained_stats(
        history, "memory_percent", cfg["ram_high"]
    )
    mem_sustained = mem_samples >= cfg["min_history_samples"] and mem_ratio >= cfg["sustained_ratio_min"]

    if ram_pct >= cfg["ram_high"] or avail_mb <= cfg["ram_low_available_mb"]:
        score = 35
        if ram_pct >= cfg["ram_critical"]:
            score += 30
        elif ram_pct >= cfg["ram_high"]:
            score += 20
        if avail_mb <= cfg["ram_low_available_mb"]:
            score += 15
        if mem_sustained:
            score += 15
        elif mem_samples >= cfg["min_history_samples"] and mem_ratio < 0.4:
            # Temporary spike penalty
            score -= 15

        top_mem_procs = [
            {
                "name": p["name"],
                "pid": p["pid"],
                "memory_mb": round(p.get("memory_bytes", 0) / (1024 * 1024), 1),
                "memory_percent": p.get("memory_percent", 0.0),
            }
            for p in procs_by_mem[:5]
            if p.get("memory_bytes", 0) > 0
        ]
        if top_mem_procs and sum(p["memory_percent"] for p in top_mem_procs[:3]) >= 25.0:
            score += 5

        score = max(0, min(100, score))
        sev = _score_to_severity(score)
        if sev == "critical" and not mem_sustained and mem_samples >= cfg["min_history_samples"]:
            sev = "high"

        duration_note = (
            f"Sustained above {cfg['ram_high']}% in {mem_above}/{mem_samples} recent samples"
            if mem_samples >= cfg["min_history_samples"]
            else "Based on current snapshot (short history window)"
        )
        candidates.append(
            {
                "category": "memory",
                "title": "Memory Pressure / RAM Contention",
                "severity": sev,
                "evidence_score": score,
                "supporting_metrics": {
                    "ram_percent": ram_pct,
                    "available_mb": avail_mb,
                    "swap_percent": swap_pct,
                    "sustained": mem_sustained,
                },
                "contributing_processes": top_mem_procs,
                "time_window": f"Last {len(history)}s ({mem_samples} samples)",
                "missing_information": [] if mem_samples >= cfg["min_history_samples"] else ["Longer memory history window"],
                "explanation": (
                    f"RAM utilization is {ram_pct}% with {avail_mb} MB available. {duration_note}."
                ),
            }
        )
        evidence_items.append(
            {
                "metric": "RAM usage",
                "value": ram_pct,
                "unit": "%",
                "observation": f"RAM usage is {ram_pct}% with {avail_mb} MB free.",
            }
        )

    # --- B. CPU Bottleneck ---
    cpu_pct = float(cpu.get("overall_percent") or 0.0)
    cpu_samples, cpu_above, cpu_ratio = _compute_sustained_stats(
        history, "cpu_percent", cfg["cpu_high"]
    )
    cpu_sustained = cpu_samples >= cfg["min_history_samples"] and cpu_ratio >= cfg["sustained_ratio_min"]
    competing_cpu = [p for p in procs_by_cpu[:5] if p.get("cpu_percent", 0.0) >= 10.0]

    if cpu_pct >= cfg["cpu_high"] or cpu_sustained:
        score = 30
        if cpu_pct >= cfg["cpu_critical"]:
            score += 30
        elif cpu_pct >= cfg["cpu_high"]:
            score += 20
        if cpu_sustained:
            score += 25
        elif cpu_samples >= cfg["min_history_samples"] and cpu_ratio < 0.4:
            # Temporary spike only
            score -= 15
        if len(competing_cpu) >= 2:
            score += 10
        elif len(competing_cpu) == 1:
            score += 5

        score = max(0, min(100, score))
        sev = _score_to_severity(score)
        if sev == "critical" and not cpu_sustained:
            sev = "high"

        top_cpu_procs = [
            {"name": p["name"], "pid": p["pid"], "cpu_percent": p.get("cpu_percent", 0.0)}
            for p in procs_by_cpu[:5]
            if p.get("cpu_percent", 0.0) > 0
        ]
        candidates.append(
            {
                "category": "cpu",
                "title": "CPU Bottleneck / Compute Contention" if cpu_sustained else "Temporary CPU Usage Spike",
                "severity": sev,
                "evidence_score": score,
                "supporting_metrics": {
                    "cpu_percent": cpu_pct,
                    "sustained": cpu_sustained,
                    "competing_processes_count": len(competing_cpu),
                },
                "contributing_processes": top_cpu_procs,
                "time_window": f"Last {len(history)}s ({cpu_samples} samples)",
                "missing_information": [],
                "explanation": (
                    f"CPU utilization is {cpu_pct}% ({'sustained' if cpu_sustained else 'temporary spike'} across {cpu_samples} samples)."
                ),
            }
        )
        evidence_items.append(
            {
                "metric": "CPU usage",
                "value": cpu_pct,
                "unit": "%",
                "observation": f"CPU utilization measured at {cpu_pct}%.",
            }
        )

    # --- C. Disk Bottleneck (I/O Activity and/or Low Space) ---
    drives = disks.get("drives") or []
    fullest_drive = max(drives, key=lambda d: d.get("percent", 0.0), default=None)
    max_disk_pct = float(fullest_drive.get("percent", 0.0)) if fullest_drive else 0.0
    disk_io_mb = float((disk_io or {}).get("total_mb_s") or 0.0)
    dio_samples, dio_above, dio_ratio = _compute_sustained_stats(
        history, "disk_io_mb_s", cfg["disk_io_high_mb_s"]
    )
    dio_sustained = dio_samples >= cfg["min_history_samples"] and dio_ratio >= cfg["sustained_ratio_min"]

    if max_disk_pct >= cfg["disk_space_high"] or disk_io_mb >= cfg["disk_io_high_mb_s"] or dio_sustained:
        score = 30
        if max_disk_pct >= cfg["disk_space_critical"]:
            score += 40
        elif max_disk_pct >= cfg["disk_space_high"]:
            score += 25

        if disk_io_mb >= cfg["disk_io_critical_mb_s"]:
            score += 25
        elif disk_io_mb >= cfg["disk_io_high_mb_s"]:
            score += 15
        if dio_sustained:
            score += 15

        # Note: high throughput alone without sustained pressure or low space shouldn't be critical
        score = max(0, min(100, score))
        sev = _score_to_severity(score)
        if sev == "critical" and max_disk_pct < cfg["disk_space_critical"] and not dio_sustained:
            sev = "high"

        missing_disk = ["Per-process disk I/O attribution is not collected in bulk Windows snapshots."]
        limitations.extend(missing_disk)

        candidates.append(
            {
                "category": "disk",
                "title": "Disk Space / I/O Contention",
                "severity": sev,
                "evidence_score": score,
                "supporting_metrics": {
                    "max_disk_percent": max_disk_pct,
                    "fullest_drive": fullest_drive.get("mountpoint") if fullest_drive else None,
                    "free_formatted": fullest_drive.get("free_formatted") if fullest_drive else None,
                    "disk_io_mb_s": disk_io_mb,
                    "sustained_io": dio_sustained,
                },
                "contributing_processes": [],
                "time_window": f"Last {len(history)}s ({dio_samples} samples)",
                "missing_information": missing_disk,
                "explanation": (
                    f"Disk {fullest_drive.get('mountpoint') if fullest_drive else ''} is at {max_disk_pct}% capacity; "
                    f"current disk throughput is {disk_io_mb} MB/s."
                ),
            }
        )
        if fullest_drive:
            evidence_items.append(
                {
                    "metric": f"Disk {fullest_drive.get('mountpoint')} used",
                    "value": max_disk_pct,
                    "unit": "%",
                    "observation": f"{fullest_drive.get('free_formatted')} free remaining.",
                }
            )
        if disk_io is not None:
            evidence_items.append(
                {
                    "metric": "Disk I/O throughput",
                    "value": disk_io_mb,
                    "unit": "MB/s",
                    "observation": f"Read {disk_io.get('read_mb_s', 0)} MB/s, Write {disk_io.get('write_mb_s', 0)} MB/s.",
                }
            )

    # --- D. Network-related Performance Issues ---
    net_mbps = float(net_stats.get("throughput_mbps") or 0.0)
    up_speeds = [i["speed_mbps"] for i in net_ifaces if i.get("is_up") and i.get("speed_mbps")]
    link_speed_mbps = max(up_speeds) if up_speeds else None
    net_errors = int(net_stats.get("errin") or 0) + int(net_stats.get("errout") or 0) + int(net_stats.get("dropin") or 0)

    saturation_pct = round((net_mbps / link_speed_mbps) * 100.0, 1) if link_speed_mbps else None
    if (saturation_pct is not None and saturation_pct >= cfg["net_saturation_pct"]) or net_mbps >= cfg["net_high_mbps"]:
        score = 35
        if saturation_pct is not None and saturation_pct >= 85.0:
            score += 35
        elif saturation_pct is not None and saturation_pct >= cfg["net_saturation_pct"]:
            score += 20
        elif net_mbps >= cfg["net_high_mbps"]:
            score += 20
        if net_errors > 0:
            score += 10

        score = max(0, min(100, score))
        missing_net = ["Per-process network traffic attribution is unavailable without packet/driver hooks."]
        limitations.extend(missing_net)
        candidates.append(
            {
                "category": "network",
                "title": "High Network Bandwidth Utilization",
                "severity": _score_to_severity(score),
                "evidence_score": score,
                "supporting_metrics": {
                    "throughput_mbps": net_mbps,
                    "link_speed_mbps": link_speed_mbps,
                    "saturation_percent": saturation_pct,
                    "packet_errors_or_drops": net_errors,
                },
                "contributing_processes": [],
                "time_window": "Current 1s interval",
                "missing_information": missing_net,
                "explanation": (
                    f"Measured network throughput is {net_mbps} Mbps"
                    + (f" ({saturation_pct}% of {link_speed_mbps} Mbps link)." if link_speed_mbps else ".")
                ),
            }
        )
        evidence_items.append(
            {
                "metric": "Network throughput",
                "value": net_mbps,
                "unit": "Mbps",
                "observation": f"Throughput measured at {net_mbps} Mbps.",
            }
        )

    # --- E. Background / Startup Application Interference ---
    startup_entries = startup_apps.get("entries") or []
    startup_names = {
        (e.get("name") or "").strip().lower()
        for e in startup_entries
        if e.get("name")
    }
    heavy_bg = []
    for p in processes:
        pname_stem = p.get("name", "").lower().replace(".exe", "")
        is_startup = any(s in pname_stem or pname_stem in s for s in startup_names if len(s) >= 3)
        if (is_startup and (p.get("memory_percent", 0.0) >= 3.0 or p.get("cpu_percent", 0.0) >= 5.0)):
            heavy_bg.append(
                {
                    "name": p["name"],
                    "pid": p["pid"],
                    "cpu_percent": p.get("cpu_percent", 0.0),
                    "memory_mb": round(p.get("memory_bytes", 0) / (1024 * 1024), 1),
                }
            )

    if len(heavy_bg) >= 2:
        score = min(80, 40 + len(heavy_bg) * 8)
        candidates.append(
            {
                "category": "background_interference",
                "title": "Background & Startup Application Interference",
                "severity": _score_to_severity(score),
                "evidence_score": score,
                "supporting_metrics": {"heavy_startup_processes_running": len(heavy_bg)},
                "contributing_processes": heavy_bg[:5],
                "time_window": "Current snapshot",
                "missing_information": [],
                "explanation": f"{len(heavy_bg)} startup-configured applications are actively consuming noticeable CPU/RAM.",
            }
        )

    # --- F. Combined Resource Bottlenecks ---
    cat_map = {c["category"]: c for c in candidates}
    if "memory" in cat_map and "disk" in cat_map:
        combined_score = min(
            100,
            max(
                cat_map["memory"]["evidence_score"],
                cat_map["disk"]["evidence_score"],
            ) + 2,
        )
        candidates.append(
            {
                "category": "combined",
                "title": "Combined Memory Pressure & Disk Activity",
                "severity": _score_to_severity(combined_score),
                "evidence_score": combined_score,
                "supporting_metrics": {
                    "ram_percent": ram_pct,
                    "available_mb": avail_mb,
                    "disk_io_mb_s": disk_io_mb,
                    "max_disk_percent": max_disk_pct,
                },
                "contributing_processes": cat_map["memory"]["contributing_processes"],
                "time_window": f"Last {len(history)}s",
                "missing_information": ["Direct Windows page-fault rate is not separately measured."],
                "explanation": (
                    f"High RAM usage ({ram_pct}%, {avail_mb} MB free) is occurring alongside elevated disk activity "
                    f"({disk_io_mb} MB/s) or storage pressure ({max_disk_pct}%). Low available memory may be contributing to disk activity."
                ),
            }
        )
    elif "cpu" in cat_map and "memory" in cat_map:
        combined_score = min(96, round((cat_map["cpu"]["evidence_score"] + cat_map["memory"]["evidence_score"]) / 2) + 8)
        candidates.append(
            {
                "category": "combined",
                "title": "Combined CPU & Memory Resource Contention",
                "severity": _score_to_severity(combined_score),
                "evidence_score": combined_score,
                "supporting_metrics": {"cpu_percent": cpu_pct, "ram_percent": ram_pct, "available_mb": avail_mb},
                "contributing_processes": cat_map["memory"]["contributing_processes"][:3],
                "time_window": f"Last {len(history)}s",
                "missing_information": [],
                "explanation": f"Both CPU ({cpu_pct}%) and RAM ({ram_pct}%) are elevated simultaneously.",
            }
        )

    # Sort candidates by evidence_score descending (prefer combined on exact tie)
    candidates.sort(
        key=lambda c: (c["evidence_score"], 1 if c["category"] == "combined" else 0),
        reverse=True,
    )

    # Build a 4-category baseline + detected summary for the ranking chart
    cat_score_map = {c["category"]: c["evidence_score"] for c in candidates}
    category_scores = [
        {"label": "Memory", "score": cat_score_map.get("memory", min(35, round(ram_pct * 0.4))), "severity": _score_to_severity(cat_score_map.get("memory", min(35, round(ram_pct * 0.4))))},
        {"label": "CPU", "score": cat_score_map.get("cpu", min(35, round(cpu_pct * 0.4))), "severity": _score_to_severity(cat_score_map.get("cpu", min(35, round(cpu_pct * 0.4))))},
        {"label": "Disk", "score": cat_score_map.get("disk", min(35, round(max_disk_pct * 0.35))), "severity": _score_to_severity(cat_score_map.get("disk", min(35, round(max_disk_pct * 0.35))))},
        {"label": "Network", "score": cat_score_map.get("network", min(30, round(net_mbps * 0.5))), "severity": _score_to_severity(cat_score_map.get("network", min(30, round(net_mbps * 0.5))))},
    ]
    if "background_interference" in cat_score_map:
        s = cat_score_map["background_interference"]
        category_scores.append({"label": "Background", "score": s, "severity": _score_to_severity(s)})
    if "combined" in cat_score_map:
        s = cat_score_map["combined"]
        category_scores.append({"label": "Combined", "score": s, "severity": _score_to_severity(s)})
    category_scores.sort(key=lambda item: item["score"], reverse=True)

    # --- G. Insufficient Evidence / Normal Operation ---
    if not candidates:
        evidence_items.extend(
            [
                {"metric": "CPU usage", "value": cpu_pct, "unit": "%", "observation": "Within normal operating range."},
                {"metric": "RAM usage", "value": ram_pct, "unit": "%", "observation": f"{avail_mb} MB available."},
                {"metric": "Max disk usage", "value": max_disk_pct, "unit": "%", "observation": "Adequate free space available."},
            ]
        )
        primary = {
            "category": "insufficient_evidence",
            "title": "No Clear Performance Bottleneck Detected",
            "severity": "normal",
            "evidence_score": 0,
            "explanation": "No clear performance bottleneck was identified from the available system data.",
        }
        return {
            "primary_root_cause": primary,
            "candidates": [],
            "category_scores": category_scores,
            "contributing_factors": [],
            "evidence": evidence_items,
            "top_processes": [
                {
                    "name": p["name"],
                    "pid": p["pid"],
                    "cpu_percent": p.get("cpu_percent", 0.0),
                    "memory_mb": round(p.get("memory_bytes", 0) / (1024 * 1024), 1),
                }
                for p in procs_by_mem[:5]
            ],
            "recommendations": [
                "System metrics are currently within normal thresholds. If slowness persists, check specific applications or re-run analysis during a slowdown."
            ],
            "limitations": list(dict.fromkeys(limitations)),
            "summary": "No clear performance bottleneck was identified from the available system data.",
            "historical_snapshots_count": len(db_snapshots),
        }

    top = candidates[0]
    contributing_factors = [c["explanation"] for c in candidates[1:4]]

    # Deterministic safe recommendations based on detected categories
    recs = []
    if "memory" in cat_map or top["category"] in ("memory", "combined"):
        recs.append("Close unused browser tabs or memory-heavy applications and recheck available RAM.")
    if "cpu" in cat_map or top["category"] == "cpu":
        recs.append("Review top CPU-consuming processes in the Processes tab and pause heavy background tasks if unneeded.")
    if "disk" in cat_map or top["category"] == "disk":
        recs.append("Use the Storage tab to inspect large folders or temporary files if disk space is low.")
    if "background_interference" in cat_map:
        recs.append("Review Startup Apps in Windows Settings to disable non-essential auto-launching programs.")
    if not recs:
        recs.append("Monitor resource trends over a few minutes to confirm whether the load is temporary.")

    top_procs_combined = top.get("contributing_processes") or [
        {
            "name": p["name"],
            "pid": p["pid"],
            "cpu_percent": p.get("cpu_percent", 0.0),
            "memory_mb": round(p.get("memory_bytes", 0) / (1024 * 1024), 1),
        }
        for p in procs_by_mem[:5]
    ]

    return {
        "primary_root_cause": {
            "category": top["category"],
            "title": top["title"],
            "severity": top["severity"],
            "evidence_score": top["evidence_score"],
            "explanation": top["explanation"],
        },
        "candidates": candidates,
        "category_scores": category_scores,
        "contributing_factors": contributing_factors,
        "evidence": evidence_items,
        "top_processes": top_procs_combined[:6],
        "recommendations": recs,
        "limitations": list(dict.fromkeys(limitations)),
        "summary": f"{top['title']} ({top['severity'].upper()}, score {top['evidence_score']}/100): {top['explanation']}",
        "historical_snapshots_count": len(db_snapshots),
    }
