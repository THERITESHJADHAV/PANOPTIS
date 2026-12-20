"""Read-only Windows startup application inspection."""

import os
import platform
import shlex
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None


def _extract_executable_path(command: str) -> str | None:
    """Extract the target executable path from a startup command string."""
    if not command or not isinstance(command, str):
        return None
    cleaned = command.strip()
    if not cleaned:
        return None

    # Expand Windows environment variables like %ProgramFiles%
    expanded = os.path.expandvars(cleaned)
    if expanded.startswith('"'):
        end_quote = expanded.find('"', 1)
        if end_quote != -1:
            return expanded[1:end_quote]

    try:
        tokens = shlex.split(expanded, posix=False)
        if tokens:
            return tokens[0].strip('"')
    except ValueError:
        pass

    return expanded.split(" ")[0]


def _check_executable_exists(exe_path: str | None) -> bool | None:
    """Check if an extracted executable path exists on disk."""
    if not exe_path:
        return None
    try:
        return Path(exe_path).exists()
    except OSError:
        return None


def get_startup_apps() -> dict:
    """Inspect supported Windows startup registry keys and startup folders (read-only)."""
    entries = []
    notes = []

    if platform.system() != "Windows" or winreg is None:
        return {
            "entries": [],
            "total_count": 0,
            "missing_count": 0,
            "duplicate_count": 0,
            "notes": ["Windows registry startup inspection is only available on Windows."],
        }

    registry_locations = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU\\...\\Run"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKCU\\...\\RunOnce"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKLM\\...\\Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKLM\\...\\RunOnce"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "HKLM\\WOW6432Node\\...\\Run"),
    ]

    for hive, subkey, location_label in registry_locations:
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                index = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, index)
                        index += 1
                        command_str = str(value)
                        exe_path = _extract_executable_path(command_str)
                        exists = _check_executable_exists(exe_path)
                        entries.append(
                            {
                                "name": name,
                                "command": command_str,
                                "executable_path": exe_path,
                                "location": location_label,
                                "source_type": "Registry",
                                "status": "Available" if exists else ("Missing" if exists is False else "Unknown"),
                            }
                        )
                    except OSError:
                        break
        except FileNotFoundError:
            continue
        except PermissionError:
            notes.append(f"Permission denied reading {location_label}.")
        except OSError as exc:
            notes.append(f"Could not read {location_label}: {exc}")

    # Inspect Windows Startup folders
    startup_folders = [
        (os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"), "User Startup Folder"),
        (os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"), "All Users Startup Folder"),
    ]

    for folder_path, label in startup_folders:
        if not folder_path or not os.path.isdir(folder_path):
            continue
        try:
            for item in os.scandir(folder_path):
                if item.name.lower() == "desktop.ini":
                    continue
                entries.append(
                    {
                        "name": Path(item.name).stem,
                        "command": item.path,
                        "executable_path": item.path,
                        "location": label,
                        "source_type": "Startup Folder",
                        "status": "Available" if item.exists() else "Missing",
                    }
                )
        except (PermissionError, OSError):
            notes.append(f"Could not inspect {label}.")

    # Detect duplicate entries by normalized name
    seen_names: dict[str, int] = {}
    for entry in entries:
        norm = entry["name"].strip().lower()
        seen_names[norm] = seen_names.get(norm, 0) + 1

    duplicate_count = 0
    for entry in entries:
        norm = entry["name"].strip().lower()
        is_dup = seen_names.get(norm, 0) > 1
        entry["is_duplicate"] = is_dup
        if is_dup:
            duplicate_count += 1

    missing_count = sum(1 for e in entries if e["status"] == "Missing")

    return {
        "entries": entries,
        "total_count": len(entries),
        "missing_count": missing_count,
        "duplicate_count": duplicate_count,
        "notes": notes,
    }
