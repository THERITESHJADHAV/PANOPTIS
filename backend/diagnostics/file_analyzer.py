"""Read-only filesystem analysis diagnostics with safety limits."""

import hashlib
import os
import time
from collections import defaultdict
from pathlib import Path

from config import Config
from backend.utils.helpers import format_bytes
from backend.utils.security import SecurityError, validate_scan_path

FILE_CATEGORIES = {
    "Media": {".mp4", ".mkv", ".avi", ".mov", ".mp3", ".wav", ".flac", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv", ".rtf"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".iso"},
    "Executables": {".exe", ".msi", ".dll", ".sys", ".bat", ".ps1", ".cmd"},
    "Code & Data": {".py", ".js", ".ts", ".html", ".css", ".json", ".xml", ".yaml", ".yml", ".sql", ".db", ".sqlite"},
}


def _categorize_extension(ext: str) -> str:
    """Map a file extension to a human-readable category."""
    ext_lower = ext.lower()
    for category, extensions in FILE_CATEGORIES.items():
        if ext_lower in extensions:
            return category
    return "Other"


def _iter_files_safe(
    root: Path,
    max_depth: int = Config.SCAN_MAX_DEPTH,
    max_entries: int = Config.SCAN_MAX_ENTRIES,
    timeout_seconds: float = Config.SCAN_TIMEOUT_SECONDS,
):
    """Safely walk files under root without following symlinks, respecting limits.

    Yields (Path, os.stat_result) and updates the returned stats dict in place.
    """
    stats = {
        "entries_scanned": 0,
        "skipped_inaccessible": 0,
        "symlinks_skipped": 0,
        "timed_out": False,
        "entry_limit_reached": False,
    }
    start_time = time.monotonic()
    stack: list[tuple[Path, int]] = [(root, 0)]

    def _generator():
        while stack:
            if time.monotonic() - start_time > timeout_seconds:
                stats["timed_out"] = True
                break
            if stats["entries_scanned"] >= max_entries:
                stats["entry_limit_reached"] = True
                break

            current_dir, depth = stack.pop()
            try:
                with os.scandir(current_dir) as it:
                    for entry in it:
                        stats["entries_scanned"] += 1
                        if stats["entries_scanned"] >= max_entries:
                            stats["entry_limit_reached"] = True
                            break
                        if time.monotonic() - start_time > timeout_seconds:
                            stats["timed_out"] = True
                            break

                        try:
                            if entry.is_symlink():
                                stats["symlinks_skipped"] += 1
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                if depth < max_depth:
                                    stack.append((Path(entry.path), depth + 1))
                            elif entry.is_file(follow_symlinks=False):
                                st = entry.stat(follow_symlinks=False)
                                yield Path(entry.path), st
                        except (PermissionError, OSError):
                            stats["skipped_inaccessible"] += 1
                            continue
            except (PermissionError, OSError):
                stats["skipped_inaccessible"] += 1
                continue

    return _generator(), stats


def _build_scan_meta(root: Path, stats: dict) -> dict:
    """Summarize scan coverage and any limitations."""
    incomplete = (
        stats["timed_out"]
        or stats["entry_limit_reached"]
        or stats["skipped_inaccessible"] > 0
    )
    notes = []
    if stats["timed_out"]:
        notes.append("Scan reached time limit; results are partial.")
    if stats["entry_limit_reached"]:
        notes.append("Scan reached maximum entry limit; results are partial.")
    if stats["skipped_inaccessible"] > 0:
        notes.append(f"Skipped {stats['skipped_inaccessible']} inaccessible item(s) due to permissions.")
    if stats["symlinks_skipped"] > 0:
        notes.append(f"Skipped {stats['symlinks_skipped']} symbolic link(s) for safety.")

    return {
        "scanned_path": str(root),
        "entries_scanned": stats["entries_scanned"],
        "skipped_inaccessible": stats["skipped_inaccessible"],
        "symlinks_skipped": stats["symlinks_skipped"],
        "incomplete": incomplete,
        "notes": notes,
    }


def get_largest_folders(path: str | None = None, limit: int = 10) -> dict:
    """Calculate sizes of immediate subfolders under path and return the largest."""
    target_raw = path or str(Path.home())
    try:
        root = validate_scan_path(target_raw)
    except SecurityError as exc:
        return {"error": str(exc), "folders": []}

    limit = max(1, min(int(limit), 50))
    start_time = time.monotonic()
    overall_stats = {
        "entries_scanned": 0,
        "skipped_inaccessible": 0,
        "symlinks_skipped": 0,
        "timed_out": False,
        "entry_limit_reached": False,
    }

    folders = []
    direct_files_size = 0
    direct_files_count = 0

    try:
        with os.scandir(root) as it:
            immediate_entries = list(it)
    except (PermissionError, OSError) as exc:
        return {"error": f"Cannot access directory: {exc}", "folders": []}

    for entry in immediate_entries:
        if time.monotonic() - start_time > Config.SCAN_TIMEOUT_SECONDS:
            overall_stats["timed_out"] = True
            break
        try:
            if entry.is_symlink():
                overall_stats["symlinks_skipped"] += 1
                continue
            if entry.is_file(follow_symlinks=False):
                st = entry.stat(follow_symlinks=False)
                direct_files_size += st.st_size
                direct_files_count += 1
                overall_stats["entries_scanned"] += 1
            elif entry.is_dir(follow_symlinks=False):
                remaining_time = max(
                    1.0, Config.SCAN_TIMEOUT_SECONDS - (time.monotonic() - start_time)
                )
                remaining_entries = max(
                    100, Config.SCAN_MAX_ENTRIES - overall_stats["entries_scanned"]
                )
                gen, sub_stats = _iter_files_safe(
                    Path(entry.path),
                    max_depth=max(1, Config.SCAN_MAX_DEPTH - 1),
                    max_entries=remaining_entries,
                    timeout_seconds=remaining_time,
                )
                folder_size = 0
                file_count = 0
                for _, st in gen:
                    folder_size += st.st_size
                    file_count += 1

                overall_stats["entries_scanned"] += sub_stats["entries_scanned"]
                overall_stats["skipped_inaccessible"] += sub_stats["skipped_inaccessible"]
                overall_stats["symlinks_skipped"] += sub_stats["symlinks_skipped"]
                overall_stats["timed_out"] = overall_stats["timed_out"] or sub_stats["timed_out"]
                overall_stats["entry_limit_reached"] = (
                    overall_stats["entry_limit_reached"] or sub_stats["entry_limit_reached"]
                )

                folders.append(
                    {
                        "name": entry.name,
                        "path": entry.path,
                        "size_bytes": folder_size,
                        "size_formatted": format_bytes(folder_size),
                        "file_count": file_count,
                    }
                )
        except (PermissionError, OSError):
            overall_stats["skipped_inaccessible"] += 1
            continue

    folders.sort(key=lambda f: f["size_bytes"], reverse=True)
    return {
        "folders": folders[:limit],
        "direct_files_size_bytes": direct_files_size,
        "direct_files_size_formatted": format_bytes(direct_files_size),
        "direct_files_count": direct_files_count,
        "scan_meta": _build_scan_meta(root, overall_stats),
    }


def get_largest_files(path: str | None = None, limit: int = 10) -> dict:
    """Find the largest files within the validated directory."""
    target_raw = path or str(Path.home())
    try:
        root = validate_scan_path(target_raw)
    except SecurityError as exc:
        return {"error": str(exc), "files": []}

    limit = max(1, min(int(limit), 100))
    gen, stats = _iter_files_safe(root)

    files = []
    for file_path, st in gen:
        files.append(
            {
                "name": file_path.name,
                "path": str(file_path),
                "extension": file_path.suffix.lower() or "(none)",
                "size_bytes": st.st_size,
                "size_formatted": format_bytes(st.st_size),
            }
        )

    files.sort(key=lambda f: f["size_bytes"], reverse=True)
    return {
        "files": files[:limit],
        "total_files_found": len(files),
        "scan_meta": _build_scan_meta(root, stats),
    }


def get_file_type_distribution(path: str | None = None) -> dict:
    """Group files under path by category and extension."""
    target_raw = path or str(Path.home())
    try:
        root = validate_scan_path(target_raw)
    except SecurityError as exc:
        return {"error": str(exc), "categories": []}

    gen, stats = _iter_files_safe(root)
    by_category = defaultdict(lambda: {"count": 0, "size_bytes": 0})
    total_size = 0
    total_files = 0

    for file_path, st in gen:
        cat = _categorize_extension(file_path.suffix)
        by_category[cat]["count"] += 1
        by_category[cat]["size_bytes"] += st.st_size
        total_size += st.st_size
        total_files += 1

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
    return {
        "categories": categories,
        "total_files": total_files,
        "total_size_bytes": total_size,
        "total_size_formatted": format_bytes(total_size),
        "scan_meta": _build_scan_meta(root, stats),
    }


def _hash_file_sha256(file_path: Path, chunk_size: int = 65536) -> str | None:
    """Compute SHA-256 hash of a file in chunks without loading it all into RAM."""
    hasher = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()
    except (PermissionError, OSError):
        return None


def find_duplicate_files(path: str | None = None, limit: int = 20) -> dict:
    """Identify duplicate files by comparing file sizes and SHA-256 hashes."""
    target_raw = path or str(Path.home())
    try:
        root = validate_scan_path(target_raw)
    except SecurityError as exc:
        return {"error": str(exc), "duplicate_groups": []}

    limit = max(1, min(int(limit), 50))
    gen, stats = _iter_files_safe(root)

    # First pass: group non-empty files by exact byte size
    size_groups: dict[int, list[Path]] = defaultdict(list)
    for file_path, st in gen:
        if st.st_size > 0:
            size_groups[st.st_size].append(file_path)

    # Second pass: hash only files that share a size with at least one other file
    duplicate_groups = []
    total_wasted_bytes = 0

    for size_bytes, paths in sorted(size_groups.items(), key=lambda item: item[0], reverse=True):
        if len(paths) < 2:
            continue

        hash_groups: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            digest = _hash_file_sha256(p)
            if digest:
                hash_groups[digest].append(str(p))

        for digest, dup_paths in hash_groups.items():
            if len(dup_paths) >= 2:
                wasted = size_bytes * (len(dup_paths) - 1)
                total_wasted_bytes += wasted
                duplicate_groups.append(
                    {
                        "sha256": digest,
                        "size_bytes": size_bytes,
                        "size_formatted": format_bytes(size_bytes),
                        "wasted_bytes": wasted,
                        "wasted_formatted": format_bytes(wasted),
                        "count": len(dup_paths),
                        "files": dup_paths,
                    }
                )

    duplicate_groups.sort(key=lambda g: g["wasted_bytes"], reverse=True)
    return {
        "duplicate_groups": duplicate_groups[:limit],
        "total_groups": len(duplicate_groups),
        "total_wasted_bytes": total_wasted_bytes,
        "total_wasted_formatted": format_bytes(total_wasted_bytes),
        "scan_meta": _build_scan_meta(root, stats),
    }
