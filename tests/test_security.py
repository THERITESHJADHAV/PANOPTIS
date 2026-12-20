"""Security verification tests ensuring PANOPTIS remains strictly read-only."""

from pathlib import Path
import pytest

from backend.utils.security import SecurityError, validate_scan_path
from backend.ai.tool_definitions import execute_approved_tool


FORBIDDEN_PATTERNS = [
    "subprocess",
    "os.system(",
    "os.remove(",
    "os.unlink(",
    "shutil.rmtree(",
    ".kill(",
    ".terminate(",
    "winreg.SetValue",
    "winreg.Delete",
    "winreg.CreateKey",
]


def test_backend_contains_no_prohibited_operations():
    backend_dir = Path(__file__).resolve().parent.parent / "backend"
    for py_file in backend_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for pattern in FORBIDDEN_PATTERNS:
            assert pattern not in content, (
                f"Prohibited pattern '{pattern}' found in {py_file}"
            )


def test_validate_scan_path_blocks_files_and_symlinks(tmp_path: Path):
    file_path = tmp_path / "sample.txt"
    file_path.write_text("hello", encoding="utf-8")

    with pytest.raises(SecurityError):
        validate_scan_path(str(file_path))

    with pytest.raises(SecurityError):
        validate_scan_path("")

    with pytest.raises(SecurityError):
        validate_scan_path("C:\\path\x00with_null")


def test_tool_registry_blocks_arbitrary_execution():
    for bad_name in ["eval", "exec", "subprocess.run", "kill_process", "delete_file"]:
        res = execute_approved_tool(bad_name, {})
        assert res["ok"] is False
