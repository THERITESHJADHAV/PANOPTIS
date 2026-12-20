"""Approved read-only diagnostic tool registry and Gemini function declarations."""

from google.genai import types

from backend.diagnostics.system_info import get_system_info
from backend.diagnostics.cpu_monitor import get_cpu_usage, get_cpu_information
from backend.diagnostics.memory_monitor import get_memory_usage
from backend.diagnostics.disk_monitor import get_available_drives, get_disk_usage
from backend.diagnostics.file_analyzer import (
    get_largest_folders,
    get_largest_files,
    get_file_type_distribution,
    find_duplicate_files,
)
from backend.diagnostics.process_monitor import (
    get_running_processes,
    get_process_details,
    get_top_cpu_processes,
    get_top_memory_processes,
)
from backend.diagnostics.startup_monitor import get_startup_apps
from backend.diagnostics.network_monitor import get_network_stats, get_network_interfaces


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


# Central allowlist of strictly read-only diagnostic tools
TOOL_REGISTRY: dict[str, dict] = {
    "get_system_info": {
        "func": get_system_info,
        "description": "Get general computer info: hostname, OS, processor, cores, total RAM, uptime, and battery.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_cpu_usage": {
        "func": get_cpu_usage,
        "description": "Get current overall and per-core CPU utilization percentages.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_cpu_information": {
        "func": get_cpu_information,
        "description": "Get CPU model, architecture, physical/logical core counts, and clock frequency.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_memory_usage": {
        "func": get_memory_usage,
        "description": "Get total, used, available RAM and swap memory statistics.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_available_drives": {
        "func": get_available_drives,
        "description": "List all accessible storage drives/partitions and their capacities.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_disk_usage": {
        "func": get_disk_usage,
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
        "func": get_largest_folders,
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
        "func": get_largest_files,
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
        "func": get_file_type_distribution,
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
        "func": find_duplicate_files,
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
        "func": get_running_processes,
        "description": "List running processes with optional search filter and sorting by memory, cpu, name, or pid.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max processes to return (1-100)."},
                "search": {"type": "STRING", "description": "Optional process name substring filter."},
                "sort_by": {"type": "STRING", "description": "Sort field: 'memory', 'cpu', 'name', or 'pid'."},
            },
        },
        "validate": lambda args: {
            "limit": _clamp_limit(args, default=25, max_val=100),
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
        "func": get_top_cpu_processes,
        "description": "Get the top processes currently consuming the most CPU.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Number of top processes (1-30)."}
            },
        },
        "validate": lambda args: {"limit": _clamp_limit(args, default=10, max_val=30)},
    },
    "get_top_memory_processes": {
        "func": get_top_memory_processes,
        "description": "Get the top processes currently consuming the most RAM.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Number of top processes (1-30)."}
            },
        },
        "validate": lambda args: {"limit": _clamp_limit(args, default=10, max_val=30)},
    },
    "get_startup_apps": {
        "func": get_startup_apps,
        "description": "Inspect Windows startup registry keys and startup folders (read-only).",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_network_stats": {
        "func": get_network_stats,
        "description": "Get cumulative network bytes/packets sent and received.",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
    "get_network_interfaces": {
        "func": get_network_interfaces,
        "description": "Get network interface status, speed, and IP/MAC addresses (no packet inspection).",
        "parameters": {"type": "OBJECT", "properties": {}},
        "validate": lambda args: {},
    },
}


def get_gemini_tools() -> list[types.Tool]:
    """Build Gemini Tool declarations from the approved TOOL_REGISTRY."""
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
