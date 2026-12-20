"""Read-only security policies and path validation for PANOPTIS."""

import os
from pathlib import Path
import psutil


class SecurityError(ValueError):
    """Raised when a requested operation or path violates read-only policy."""


def get_allowed_scan_roots() -> list[Path]:
    """Return approved root directories for storage scanning.

    Allows the user's home directory, mounted local fixed drives, and
    the system temp directory (useful for isolated automated tests).
    """
    roots: list[Path] = []

    home = Path.home().resolve()
    roots.append(home)

    # Include mounted fixed/local drives on Windows
    try:
        for part in psutil.disk_partitions(all=False):
            if part.mountpoint:
                try:
                    roots.append(Path(part.mountpoint).resolve())
                except OSError:
                    continue
    except OSError:
        pass

    return roots


def validate_scan_path(raw_path: str | None) -> Path:
    """Validate and resolve a directory path for read-only scanning.

    Rejects empty paths, non-existent paths, files (must be directory),
    and symbolic links at the target itself.
    """
    if not raw_path or not isinstance(raw_path, str):
        raise SecurityError("A valid directory path is required.")

    cleaned = raw_path.strip()
    if not cleaned:
        raise SecurityError("Directory path cannot be empty.")

    # Reject obvious null-byte or traversal tricks before resolving
    if "\x00" in cleaned:
        raise SecurityError("Invalid characters in path.")

    candidate = Path(cleaned)

    # Reject if the target path itself is a symlink
    try:
        if candidate.is_symlink():
            raise SecurityError("Scanning symbolic links is not permitted.")
    except OSError as exc:
        raise SecurityError(f"Cannot inspect path: {exc}") from exc

    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as exc:
        raise SecurityError(f"Path does not exist: {cleaned}") from exc
    except OSError as exc:
        raise SecurityError(f"Cannot resolve path: {exc}") from exc

    if not resolved.is_dir():
        raise SecurityError(f"Path is not a directory: {cleaned}")

    # Ensure path is within one of the allowed roots
    allowed_roots = get_allowed_scan_roots()
    temp_dir = os.environ.get("TEMP") or os.environ.get("TMP")
    if temp_dir:
        try:
            allowed_roots.append(Path(temp_dir).resolve())
        except OSError:
            pass

    is_allowed = False
    for root in allowed_roots:
        try:
            resolved.relative_to(root)
            is_allowed = True
            break
        except ValueError:
            continue

    if not is_allowed:
        raise SecurityError(
            f"Access to '{resolved}' is outside permitted scan directories."
        )

    return resolved
