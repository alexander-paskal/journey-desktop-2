from __future__ import annotations

import os
import platform
import shutil
import subprocess

from .schemas import MachineProfile


TOOLS = [
    "python",
    "python3",
    "node",
    "npm",
    "git",
    "gcc",
    "g++",
    "clang",
    "cmake",
    "make",
    "cargo",
    "rustc",
    "java",
    "nvcc",
    "nvidia-smi",
]


def _version(executable: str) -> str:
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        output = (result.stdout or result.stderr).strip().splitlines()
        return output[0][:200] if output else "installed"
    except (OSError, subprocess.SubprocessError):
        return "installed"


def _memory_gb() -> float | None:
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round(pages * page_size / (1024**3), 1)
    except (AttributeError, OSError, ValueError):
        return None


def _gpus() -> list[str]:
    executable = shutil.which("nvidia-smi")
    if not executable:
        return []
    try:
        result = subprocess.run(
            [executable, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


def collect_machine_profile(notes: str = "") -> MachineProfile:
    installed = {}
    for tool in TOOLS:
        executable = shutil.which(tool)
        if executable:
            installed[tool] = _version(executable)

    shells = [
        shell
        for shell in [os.environ.get("SHELL"), os.environ.get("COMSPEC")]
        if shell
    ]
    return MachineProfile(
        os=platform.system(),
        os_version=platform.version(),
        architecture=platform.machine(),
        cpu=platform.processor() or platform.machine(),
        logical_cores=os.cpu_count() or 1,
        memory_gb=_memory_gb(),
        gpu=_gpus(),
        shells=shells,
        installed_tools=installed,
        notes=notes,
    )
