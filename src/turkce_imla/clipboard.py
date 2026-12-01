"""Platformdan bağımsız pano (clipboard) erişimi.

Sıra:
1. ``pyperclip`` kuruluysa onu kullan (``pip install "turkce-imla[clipboard]"``).
2. Değilse yerleşik yedekler:
   * **Windows**: ``ctypes`` ile Win32 API (``CF_UNICODETEXT``) — ek bağımlılık yok.
   * **macOS**: ``pbpaste`` / ``pbcopy`` (UTF-8 locale ile).
   * **Linux**: Wayland'de ``wl-paste``/``wl-copy``, X11'de ``xclip`` ya da ``xsel``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time


class ClipboardError(RuntimeError):
    pass


def get_text() -> str:
    try:
        import pyperclip  # type: ignore[import-untyped]

        return pyperclip.paste() or ""
    except ImportError:
        pass
    except Exception as exc:  # pyperclip.PyperclipException vb.
        raise ClipboardError(str(exc)) from exc

    if sys.platform == "win32":
        return _win_get()
    return _run_get(_unix_commands()[0])


def set_text(text: str) -> None:
    try:
        import pyperclip  # type: ignore[import-untyped]

        pyperclip.copy(text)
        return
    except ImportError:
        pass
    except Exception as exc:
        raise ClipboardError(str(exc)) from exc

    if sys.platform == "win32":
        _win_set(text)
    else:
        _run_set(_unix_commands()[1], text)


# ------------------------------------------------------------------ macOS/Linux
def _unix_commands() -> tuple[list[str], list[str]]:
    if sys.platform == "darwin":
        return ["pbpaste"], ["pbcopy"]
    candidates = []
    if os.environ.get("WAYLAND_DISPLAY"):
        candidates.append((["wl-paste", "--no-newline"], ["wl-copy"]))
    candidates += [
        (["xclip", "-selection", "clipboard", "-o"], ["xclip", "-selection", "clipboard", "-i"]),
        (["xsel", "--clipboard", "--output"], ["xsel", "--clipboard", "--input"]),
    ]
    for get_cmd, set_cmd in candidates:
        if shutil.which(get_cmd[0]):
            return get_cmd, set_cmd
    raise ClipboardError(
        "Pano aracı bulunamadı. 'wl-clipboard', 'xclip' ya da 'xsel' kurun "
        "veya: pip install \"turkce-imla[clipboard]\""
    )


def _utf8_env() -> dict:
    env = dict(os.environ)
    env.setdefault("LANG", "en_US.UTF-8")
    env["LC_CTYPE"] = env.get("LC_CTYPE") or "UTF-8"
    return env


def _run_get(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, check=True, env=_utf8_env(), timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClipboardError(f"{cmd[0]} çalıştırılamadı: {exc}") from exc
    return out.stdout.decode("utf-8", errors="replace")


def _run_set(cmd: list[str], text: str) -> None:
    try:
        subprocess.run(cmd, input=text.encode("utf-8"), check=True, env=_utf8_env(), timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClipboardError(f"{cmd[0]} çalıştırılamadı: {exc}") from exc


# --------------------------------------------------------------------- Windows
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _win_api():  # pragma: no cover - yalnızca Windows'ta çalışır
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    return ctypes, user32, kernel32


def _win_open(user32) -> None:  # pragma: no cover
    # Pano başka bir uygulama tarafından kısa süreliğine kilitli olabilir.
    for _ in range(20):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.05)
    raise ClipboardError("Pano açılamadı (başka bir uygulama kullanıyor olabilir).")


def _win_get() -> str:  # pragma: no cover
    ctypes, user32, kernel32 = _win_api()
    _win_open(user32)
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _win_set(text: str) -> None:  # pragma: no cover
    ctypes, user32, kernel32 = _win_api()
    data = (text + "\0").encode("utf-16-le")
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise ClipboardError("Bellek ayrılamadı.")
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        raise ClipboardError("Bellek kilitlenemedi.")
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)

    _win_open(user32)
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise ClipboardError("Panoya yazılamadı.")
        # Başarılı olursa belleğin sahibi artık sistemdir; serbest bırakılmaz.
    finally:
        user32.CloseClipboard()
