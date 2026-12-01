"""Yazım asistanını Windows oturum açılışında otomatik başlatma.

Yönetici izni gerektirmeyen ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``
anahtarı kullanılır. Komut, konsol penceresi açmayan ``pythonw.exe`` ile çalışır.
Kaldırmak için: ``imla --uninstall-startup``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "TurkceImlaAsistan"
OLD_VALUE_NAMES = ("TurkceImlaKisayol",)  # önceki sürümlerden kalan kayıtlar


class StartupError(RuntimeError):
    pass


def _require_windows() -> None:
    if sys.platform != "win32":
        raise StartupError("Otomatik başlatma şimdilik yalnızca Windows'ta destekleniyor.")


def pythonw_path() -> Path:
    exe = Path(sys.executable)
    candidate = exe.with_name("pythonw.exe")
    return candidate if candidate.exists() else exe


def in_virtualenv() -> bool:
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def startup_command(args: list[str]) -> list[str]:
    return [str(pythonw_path()), "-m", "turkce_imla", *args]


def log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "turkce-imla" / "imla.log"


def install_startup(args: list[str]) -> str:
    _require_windows()
    import winreg

    command = subprocess.list2cmdline(startup_command(args))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
        for old in OLD_VALUE_NAMES:
            try:
                winreg.DeleteValue(key, old)
            except FileNotFoundError:
                pass
    return command


def uninstall_startup() -> bool:
    _require_windows()
    import winreg

    removed = False
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        for name in (VALUE_NAME, *OLD_VALUE_NAMES):
            try:
                winreg.DeleteValue(key, name)
                removed = True
            except FileNotFoundError:
                pass
    return removed


def startup_status() -> str | None:
    _require_windows()
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, VALUE_NAME)[0]
    except FileNotFoundError:
        return None


def launch_background(args: list[str]) -> None:
    """Asistanı şimdi, konsolsuz ve bağımsız bir süreç olarak başlatır."""
    _require_windows()
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        startup_command(args),
        creationflags=flags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
