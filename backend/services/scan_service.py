"""Single-pass background storage scan service with caching and cancellation."""

import heapq
import os
import threading
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from config import Config
from backend.diagnostics.file_analyzer import (
    _build_scan_meta,
    _categorize_extension,
    find_duplicate_files,
)
from backend.services.cache_service import CacheService
from backend.utils.helpers import format_bytes
from backend.utils.security import SecurityError, validate_scan_path

SCAN_CACHE_TTL_SECONDS = 300.0  # 5 minutes


def _single_pass_scan(
    root: Path,
    limit: int = 10,
    cancel_event: threading.Event | None = None,
    progress_cb=None,
) -> dict:
    """Compute largest folders, largest files, and file-type distribution in one traversal."""
    limit = max(1, min(int(limit), 50))
    start_time = time.monotonic()

    stats = {
        "entries_scanned": 0,
        "skipped_inaccessible": 0,
        "symlinks_skipped": 0,
        "timed_out": False,
        "entry_limit_reached": False,
        "cancelled": False,
    }

    folders: list[dict] = []
    top_files_heap: list[tuple[int, str, dict]] = []
    by_category = defaultdict(lambda: {"count": 0, "size_bytes": 0})
    total_size = 0
    total_files = 0
    direct_files_size = 0
    direct_files_count = 0

    def _record_file(file_path: str, name: str, suffix: str, size_bytes: int) -> None:
        nonlocal total_size, total_files
        total_size += size_bytes
        total_files += 1
        cat = _categorize_extension(suffix)
        by_category[cat]["count"] += 1
        by_category[cat]["size_bytes"] += size_bytes

        item = {
            "name": name,
            "path": file_path,
            "extension": suffix.lower() or "(none)",
            "size_bytes": size_bytes,
            "size_formatted": format_bytes(size_bytes),
        }
        if len(top_files_heap) < limit:
            heapq.heappush(top_files_heap, (size_bytes, file_path, item))
        elif size_bytes > top_files_heap[0][0]:
            heapq.heapreplace(top_files_heap, (size_bytes, file_path, item))

    try:
        with os.scandir(root) as it:
            immediate_entries = list(it)
    except (PermissionError, OSError) as exc:
        return {"error": f"Cannot access directory: {exc}"}

    for entry in immediate_entries:
        if cancel_event and cancel_event.is_set():
            stats["cancelled"] = True
            break
        if time.monotonic() - start_time > Config.SCAN_TIMEOUT_SECONDS:
            stats["timed_out"] = True
            break
        if stats["entries_scanned"] >= Config.SCAN_MAX_ENTRIES:
            stats["entry_limit_reached"] = True
            break

        try:
            if entry.is_symlink():
                stats["symlinks_skipped"] += 1
                continue

            if entry.is_file(follow_symlinks=False):
                st = entry.stat(follow_symlinks=False)
                stats["entries_scanned"] += 1
                direct_files_size += st.st_size
                direct_files_count += 1
                _record_file(entry.path, entry.name, Path(entry.name).suffix, st.st_size)

            elif entry.is_dir(follow_symlinks=False):
                if progress_cb:
                    progress_cb(stats["entries_scanned"], entry.name)

                folder_size = 0
                folder_files = 0
                stack: list[tuple[str, int]] = [(entry.path, 1)]

                while stack:
                    if cancel_event and cancel_event.is_set():
                        stats["cancelled"] = True
                        break
                    if time.monotonic() - start_time > Config.SCAN_TIMEOUT_SECONDS:
                        stats["timed_out"] = True
                        break
                    if stats["entries_scanned"] >= Config.SCAN_MAX_ENTRIES:
                        stats["entry_limit_reached"] = True
                        break

                    cur_dir, depth = stack.pop()
                    try:
                        with os.scandir(cur_dir) as sub_it:
                            for sub_entry in sub_it:
                                stats["entries_scanned"] += 1
                                if stats["entries_scanned"] >= Config.SCAN_MAX_ENTRIES:
                                    stats["entry_limit_reached"] = True
                                    break
                                if time.monotonic() - start_time > Config.SCAN_TIMEOUT_SECONDS:
                                    stats["timed_out"] = True
                                    break
                                if cancel_event and cancel_event.is_set():
                                    stats["cancelled"] = True
                                    break

                                try:
                                    if sub_entry.is_symlink():
                                        stats["symlinks_skipped"] += 1
                                        continue
                                    if sub_entry.is_dir(follow_symlinks=False):
                                        if depth < Config.SCAN_MAX_DEPTH:
                                            stack.append((sub_entry.path, depth + 1))
                                    elif sub_entry.is_file(follow_symlinks=False):
                                        st = sub_entry.stat(follow_symlinks=False)
                                        folder_size += st.st_size
                                        folder_files += 1
                                        _record_file(
                                            sub_entry.path,
                                            sub_entry.name,
                                            Path(sub_entry.name).suffix,
                                            st.st_size,
                                        )
                                except (PermissionError, OSError):
                                    stats["skipped_inaccessible"] += 1
                                    continue
                    except (PermissionError, OSError):
                        stats["skipped_inaccessible"] += 1
                        continue

                folders.append(
                    {
                        "name": entry.name,
                        "path": entry.path,
                        "size_bytes": folder_size,
                        "size_formatted": format_bytes(folder_size),
                        "file_count": folder_files,
                    }
                )
        except (PermissionError, OSError):
            stats["skipped_inaccessible"] += 1
            continue

    folders.sort(key=lambda f: f["size_bytes"], reverse=True)
    largest_files = [
        item for _, _, item in sorted(top_files_heap, key=lambda x: x[0], reverse=True)
    ]

    categories = []
    for cat, data in by_category.items():
        pct = round((data["size_bytes"] / total_size) * 100, 1) if total_size > 0 else 0.0
        categories.append(
            {
                "category": cat,
                "file_count": data["count"],
                "size_bytes": data["size_bytes"],
                "size_formatted": format_bytes(data["size_bytes"]),
                "percent": pct,
            }
        )
    categories.sort(key=lambda c: c["size_bytes"], reverse=True)

    scan_meta = _build_scan_meta(root, stats)
    if stats["cancelled"]:
        scan_meta["incomplete"] = True
        scan_meta["notes"].append("Scan was cancelled by user; showing partial results.")

    return {
        "folders": folders[:limit],
        "direct_files_size_bytes": direct_files_size,
        "direct_files_size_formatted": format_bytes(direct_files_size),
        "direct_files_count": direct_files_count,
        "files": largest_files,
        "total_files_found": total_files,
        "categories": categories,
        "total_files": total_files,
        "total_size_bytes": total_size,
        "total_size_formatted": format_bytes(total_size),
        "scan_meta": scan_meta,
    }


class ScanService:
    """Manages cached directory scans and bounded background scan jobs."""

    def __init__(self, max_workers: int = 2):
        self.cache = CacheService()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="panoptis-scan")
        self._jobs_lock = threading.Lock()
        self._jobs: dict[str, dict] = {}

    def _cache_key(self, resolved_path: Path, kind: str = "scan") -> str:
        return f"{kind}:{str(resolved_path).lower()}"

    def get_or_scan(self, path: str | None = None, limit: int = 10, force_refresh: bool = False) -> dict:
        """Return cached single-pass scan for path or compute it."""
        target_raw = path or str(Path.home())
        try:
            root = validate_scan_path(target_raw)
        except SecurityError as exc:
            return {"error": str(exc)}

        key = self._cache_key(root, "scan")
        if force_refresh:
            data = _single_pass_scan(root, limit=limit)
            if "error" not in data:
                self.cache.set(key, data)
            return data

        entry = self.cache.get_or_compute(
            key,
            SCAN_CACHE_TTL_SECONDS,
            lambda: _single_pass_scan(root, limit=limit),
        )
        result = dict(entry["data"] or {})
        result["cache_meta"] = {
            "collected_at_iso": entry["collected_at_iso"],
            "age_seconds": entry["age_seconds"],
            "is_stale": entry["is_stale"],
            "cached": True,
        }
        return result

    def get_or_duplicates(self, path: str | None = None, limit: int = 20, force_refresh: bool = False) -> dict:
        """Return cached duplicate-file scan or compute it separately from normal scans."""
        target_raw = path or str(Path.home())
        try:
            root = validate_scan_path(target_raw)
        except SecurityError as exc:
            return {"error": str(exc), "duplicate_groups": []}

        key = self._cache_key(root, "duplicates")
        if force_refresh:
            data = find_duplicate_files(str(root), limit=limit)
            if "error" not in data:
                self.cache.set(key, data)
            return data

        entry = self.cache.get_or_compute(
            key,
            SCAN_CACHE_TTL_SECONDS,
            lambda: find_duplicate_files(str(root), limit=limit),
        )
        result = dict(entry["data"] or {})
        result["cache_meta"] = {
            "collected_at_iso": entry["collected_at_iso"],
            "age_seconds": entry["age_seconds"],
            "is_stale": entry["is_stale"],
            "cached": True,
        }
        return result

    def start_scan_job(self, path: str | None = None, limit: int = 10, force_refresh: bool = False) -> dict:
        """Start a non-blocking background storage scan job (or return cached immediately)."""
        target_raw = path or str(Path.home())
        try:
            root = validate_scan_path(target_raw)
        except SecurityError as exc:
            return {"error": str(exc)}

        key = self._cache_key(root, "scan")
        if not force_refresh:
            cached = self.cache.get(key, max_age_seconds=SCAN_CACHE_TTL_SECONDS)
            if cached and cached["data"] is not None and not cached["is_stale"]:
                job_id = str(uuid.uuid4())
                with self._jobs_lock:
                    self._jobs[job_id] = {
                        "job_id": job_id,
                        "path": str(root),
                        "status": "completed",
                        "cached": True,
                        "collected_at_iso": cached["collected_at_iso"],
                        "age_seconds": cached["age_seconds"],
                        "entries_scanned": cached["data"].get("scan_meta", {}).get("entries_scanned", 0),
                        "current_folder": "",
                        "result": cached["data"],
                        "error": None,
                        "cancel_event": threading.Event(),
                    }
                return {"job_id": job_id, "status": "completed", "cached": True, "path": str(root)}

        job_id = str(uuid.uuid4())
        cancel_event = threading.Event()
        with self._jobs_lock:
            # Prune old completed jobs beyond 25
            if len(self._jobs) > 25:
                oldest_keys = [
                    k for k, v in self._jobs.items() if v["status"] in ("completed", "cancelled", "failed")
                ][:10]
                for k in oldest_keys:
                    self._jobs.pop(k, None)

            self._jobs[job_id] = {
                "job_id": job_id,
                "path": str(root),
                "status": "running",
                "cached": False,
                "collected_at_iso": None,
                "age_seconds": 0,
                "entries_scanned": 0,
                "current_folder": "Starting...",
                "result": None,
                "error": None,
                "cancel_event": cancel_event,
            }

        def _worker():
            def _on_progress(entries_scanned: int, folder_name: str):
                with self._jobs_lock:
                    job = self._jobs.get(job_id)
                    if job:
                        job["entries_scanned"] = entries_scanned
                        job["current_folder"] = folder_name

            try:
                data = _single_pass_scan(
                    root,
                    limit=limit,
                    cancel_event=cancel_event,
                    progress_cb=_on_progress,
                )
                with self._jobs_lock:
                    job = self._jobs.get(job_id)
                    if not job:
                        return
                    if "error" in data:
                        job["status"] = "failed"
                        job["error"] = data["error"]
                    elif cancel_event.is_set():
                        job["status"] = "cancelled"
                        job["result"] = data
                        job["entries_scanned"] = data.get("scan_meta", {}).get("entries_scanned", 0)
                    else:
                        self.cache.set(key, data)
                        job["status"] = "completed"
                        job["result"] = data
                        job["collected_at_iso"] = datetime.now(timezone.utc).isoformat()
                        job["entries_scanned"] = data.get("scan_meta", {}).get("entries_scanned", 0)
            except Exception as exc:
                with self._jobs_lock:
                    job = self._jobs.get(job_id)
                    if job:
                        job["status"] = "failed"
                        job["error"] = str(exc)

        self._executor.submit(_worker)
        return {"job_id": job_id, "status": "running", "cached": False, "path": str(root)}

    def get_job_status(self, job_id: str) -> dict | None:
        with self._jobs_lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return {
                "job_id": job["job_id"],
                "path": job["path"],
                "status": job["status"],
                "cached": job["cached"],
                "collected_at_iso": job["collected_at_iso"],
                "age_seconds": job["age_seconds"],
                "entries_scanned": job["entries_scanned"],
                "current_folder": job["current_folder"],
                "result": job["result"],
                "error": job["error"],
            }

    def cancel_job(self, job_id: str) -> bool:
        with self._jobs_lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            job["cancel_event"].set()
            return True


scan_service = ScanService()
