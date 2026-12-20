"""Approved read-only diagnostic tool registry backed by shared monitoring & scan services."""

from backend.diagnostics.disk_monitor import get_disk_usage
from backend.diagnostics.process_monitor import (
    filter_and_sort_processes,
    get_process_details,
)
from backend.services.monitoring_service import monitoring_service
from backend.services.scan_service import scan_service


def _clamp_limit(args: dict, default: int = 10, max_val: int = 50) -> int:
    raw = args.get("limit", default)
    try:
        val = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'limit' must be an integer, got {raw!r}") from exc
    return max(1, min(val, max_val))


def _validate_optional_str(args: dict, key: str) -> str | None:
    val = args.get(key)
    if val is None:
        return None
    if not isinstance(val, str):
        raise ValueError(f"'{key}' must be a string.")
    return val.strip() or None


def _validate_pid(args: dict) -> dict:
    if "pid" not in args:
        raise ValueError("'pid' is required.")
    try:
        pid = int(args["pid"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'pid' must be an integer, got {args['pid']!r}") from exc
    if pid < 0:
        raise ValueError("'pid' must be non-negative.")
    return {"pid": pid}


# --- Service-backed tool wrappers (compact, timestamped payloads) ---

def _tool_system_info() -> dict:
    entry = monitoring_service.get_system_info()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_cpu_usage() -> dict:
    entry = monitoring_service.get_cpu()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_cpu_info() -> dict:
    entry = monitoring_service.get_cpu_info()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_memory_usage() -> dict:
    entry = monitoring_service.get_memory()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_available_drives() -> dict:
    entry = monitoring_service.get_disks()
    drives = (entry["data"] or {}).get("available_drives", [])
    return {"drives": drives, "collected_at": entry["collected_at_iso"]}


def _tool_disk_usage(drive: str | None = None) -> dict:
    entry = monitoring_service.get_disks()
    if drive:
        data = get_disk_usage(drive=drive)
    else:
        data = dict((entry["data"] or {}).get("usage") or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_running_processes(limit: int = 20, search: str | None = None, sort_by: str = "memory") -> dict:
    entry = monitoring_service.get_processes()
    res = filter_and_sort_processes(
        entry["data"] or [],
        limit=min(limit, 25),
        search=search,
        sort_by=sort_by,
    )
    res["collected_at"] = entry["collected_at_iso"]
    return res


def _tool_top_cpu_processes(limit: int = 10) -> dict:
    entry = monitoring_service.get_processes()
    res = filter_and_sort_processes(entry["data"] or [], limit=min(limit, 20), sort_by="cpu")
    return {"count": res["returned_count"], "processes": res["processes"], "collected_at": entry["collected_at_iso"]}


def _tool_top_memory_processes(limit: int = 10) -> dict:
    entry = monitoring_service.get_processes()
    res = filter_and_sort_processes(entry["data"] or [], limit=min(limit, 20), sort_by="memory")
    return {"count": res["returned_count"], "processes": res["processes"], "collected_at": entry["collected_at_iso"]}


def _tool_startup_apps() -> dict:
    entry = monitoring_service.get_startup_apps()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_network_stats() -> dict:
    entry = monitoring_service.get_network_stats()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_network_interfaces() -> dict:
    entry = monitoring_service.get_network_interfaces()
    data = dict(entry["data"] or {})
    data["collected_at"] = entry["collected_at_iso"]
    return data


def _tool_largest_folders(path: str | None = None, limit: int = 10) -> dict:
    data = scan_service.get_or_scan(path=path, limit=limit)
    if "error" in data:
        return {"error": data["error"], "folders": []}
    return {
        "folders": data.get("folders", []),
        "direct_files_size_formatted": data.get("direct_files_size_formatted", "0 B"),
        "scan_meta": data.get("scan_meta", {}),
        "cache_meta": data.get("cache_meta", {}),
    }


def _tool_largest_files(path: str | None = None, limit: int = 10) -> dict:
    data = scan_service.get_or_scan(path=path, limit=limit)
    if "error" in data:
        return {"error": data["error"], "files": []}
    return {
        "files": data.get("files", []),
        "total_files_found": data.get("total_files_found", 0),
        "scan_meta": data.get("scan_meta", {}),
        "cache_meta": data.get("cache_meta", {}),
    }


def _tool_file_type_distribution(path: str | None = None) -> dict:
    data = scan_service.get_or_scan(path=path)
    if "error" in data:
        return {"error": data["error"], "categories": []}
    return {
        "categories": data.get("categories", []),
        "total_files": data.get("total_files", 0),
        "total_size_formatted": data.get("total_size_formatted", "0 B"),
        "scan_meta": data.get("scan_meta", {}),
        "cache_meta": data.get("cache_meta", {}),
    }


def _tool_find_duplicates(path: str | None = None, limit: int = 10) -> dict:
    return scan_service.get_or_duplicates(path=path, limit=limit)


# Central allowlist of strictly read-only diagnostic tools
TOOL_REGISTRY: dict[str, dict] = {
    "get_system_info": {
        "func": _tool_system_info,
        "description": "Get general computer info: hostname, OS, processor, cores, total RAM, uptime, and battery.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_cpu_usage": {
        "func": _tool_cpu_usage,
        "description": "Get current overall and per-core CPU utilization percentages.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_cpu_information": {
        "func": _tool_cpu_info,
        "description": "Get CPU model, architecture, physical/logical core counts, and clock frequency.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_memory_usage": {
        "func": _tool_memory_usage,
        "description": "Get total, used, available RAM and swap memory statistics.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_available_drives": {
        "func": _tool_available_drives,
        "description": "List all accessible storage drives/partitions and their capacities.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_disk_usage": {
        "func": _tool_disk_usage,
        "description": "Get total, used, and free disk space for all drives or a specific drive (e.g. 'C:').",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "drive": {"type": "STRING", "description": "Optional drive letter or mountpoint, e.g. 'C:\\' or 'C:'"}
            },
        },
        "validate": lambda args: {"drive": _validate_optional_str(args, "drive")},
    },
    "get_largest_folders": {
        "func": _tool_largest_folders,
        "description": "Find the largest immediate subfolders inside a directory path (defaults to user home if omitted).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Directory path to inspect, e.g. 'C:\\Users\\Name' or 'C:\\'"},
                "limit": {"type": "INTEGER", "description": "Maximum number of folders to return (1-50)."},
            },
        },
        "validate": lambda args: {
            "path": _validate_optional_str(args, "path"),
            "limit": _clamp_limit(args, default=10, max_val=50),
        },
    },
    "get_largest_files": {
        "func": _tool_largest_files,
        "description": "Find the largest files inside a directory path (defaults to user home if omitted).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Directory path to inspect."},
                "limit": {"type": "INTEGER", "description": "Maximum number of files to return (1-50)."},
            },
        },
        "validate": lambda args: {
            "path": _validate_optional_str(args, "path"),
            "limit": _clamp_limit(args, default=10, max_val=50),
        },
    },
    "get_file_type_distribution": {
        "func": _tool_file_type_distribution,
        "description": "Categorize files in a directory by type (Media, Documents, Archives, Executables, Code & Data, Other).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Directory path to inspect."}
            },
        },
        "validate": lambda args: {"path": _validate_optional_str(args, "path")},
    },
    "find_duplicate_files": {
        "func": _tool_find_duplicates,
        "description": "Detect duplicate files in a directory using file sizes and SHA-256 hashes.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Directory path to scan for duplicates."},
                "limit": {"type": "INTEGER", "description": "Maximum duplicate groups to return (1-50)."},
            },
        },
        "validate": lambda args: {
            "path": _validate_optional_str(args, "path"),
            "limit": _clamp_limit(args, default=10, max_val=50),
        },
    },
    "get_running_processes": {
        "func": _tool_running_processes,
        "description": "List running processes with optional search filter and sorting by memory, cpu, name, or pid.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max processes to return (1-25)."},
                "search": {"type": "STRING", "description": "Optional process name substring filter."},
                "sort_by": {"type": "STRING", "description": "Sort field: 'memory', 'cpu', 'name', or 'pid'."},
            },
        },
        "validate": lambda args: {
            "limit": _clamp_limit(args, default=20, max_val=25),
            "search": _validate_optional_str(args, "search"),
            "sort_by": (
                args.get("sort_by")
                if args.get("sort_by") in ("memory", "cpu", "name", "pid")
                else "memory"
            ),
        },
    },
    "get_process_details": {
        "func": get_process_details,
        "description": "Get detailed read-only metadata for a single process by its numeric PID.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "pid": {"type": "INTEGER", "description": "Process ID (PID) to inspect."}
            },
            "required": ["pid"],
        },
        "validate": _validate_pid,
    },
    "get_top_cpu_processes": {
        "func": _tool_top_cpu_processes,
        "description": "Get the top processes currently consuming the most CPU.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Number of top processes (1-20)."}
            },
        },
        "validate": lambda args: {"limit": _clamp_limit(args, default=10, max_val=20)},
    },
    "get_top_memory_processes": {
        "func": _tool_top_memory_processes,
        "description": "Get the top processes currently consuming the most RAM.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Number of top processes (1-20)."}
            },
        },
        "validate": lambda args: {"limit": _clamp_limit(args, default=10, max_val=20)},
    },
    "get_startup_apps": {
        "func": _tool_startup_apps,
        "description": "Inspect Windows startup registry keys and startup folders (read-only).",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_network_stats": {
        "func": _tool_network_stats,
        "description": "Get cumulative network bytes/packets sent and received.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_network_interfaces": {
        "func": _tool_network_interfaces,
        "description": "Get network interface status, speed, and IP/MAC addresses (no packet inspection).",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
}


def get_gemini_tools() -> list:
    """Build Gemini Tool declarations lazily from the approved TOOL_REGISTRY."""
    from google.genai import types

    declarations = []
    for name, spec in TOOL_REGISTRY.items():
        declarations.append(
            types.FunctionDeclaration(
                name=name,
                description=spec["description"],
                parameters=spec["parameters"],
            )
        )
    return [types.Tool(function_declarations=declarations)]


def execute_approved_tool(tool_name: str, raw_args: dict | None) -> dict:
    """Validate and execute an approved read-only diagnostic tool."""
    if tool_name not in TOOL_REGISTRY:
        return {
            "ok": False,
            "error": f"Tool '{tool_name}' is not in the approved read-only registry.",
        }

    spec = TOOL_REGISTRY[tool_name]
    args = raw_args if isinstance(raw_args, dict) else {}

    try:
        validated_args = spec["validate"](args)
    except ValueError as exc:
        return {"ok": False, "error": f"Invalid arguments for '{tool_name}': {exc}"}

    try:
        result = spec["func"](**validated_args)
        return {"ok": True, "result": result}
    except Exception as exc:
        return {"ok": False, "error": f"Diagnostic execution error in '{tool_name}': {exc}"}
