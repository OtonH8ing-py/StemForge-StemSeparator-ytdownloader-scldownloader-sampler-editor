from __future__ import annotations

from pathlib import Path

from .app_logger import log_to_file
from .config import APP_RUNTIME_PATH


def prepare_portable_venv(venv_name: str) -> None:
    """
    Reubica un venv copiado dentro del portable para que use el runtime Python
    que viaja junto al exe, en vez de depender de C:\\Program Files\\Python311.
    """
    runtime_dir = Path(APP_RUNTIME_PATH) / "python311_runtime"
    venv_dir = Path(APP_RUNTIME_PATH) / venv_name
    cfg_path = venv_dir / "pyvenv.cfg"
    python_exe = runtime_dir / "python.exe"

    if not cfg_path.exists() or not python_exe.exists():
        return

    runtime = str(runtime_dir.resolve())
    executable = str(python_exe.resolve())
    content = (
        f"home = {runtime}\n"
        "include-system-site-packages = false\n"
        "version = 3.11.9\n"
        f"executable = {executable}\n"
        f"command = {executable} -m venv {venv_dir.resolve()}\n"
    )

    try:
        previous = cfg_path.read_text(encoding="utf-8", errors="ignore")
        if previous != content:
            cfg_path.write_text(content, encoding="utf-8")
            log_to_file(f"[PORTABLE] reubicado {venv_name} -> {runtime}")
    except Exception as exc:
        log_to_file(f"[PORTABLE] no se pudo reubicar {venv_name}: {exc}")
