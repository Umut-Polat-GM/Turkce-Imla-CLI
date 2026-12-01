"""Genel kısayol tuşu: herhangi bir uygulamada seçili metni yerinde düzeltir.

Akış (kısayola basıldığında):

1. Kullanıcının kısayol tuşlarını bırakması beklenir (yoksa gönderilen Ctrl+C,
   Ctrl+Shift+C gibi başka bir komuta dönüşür).
2. Panodaki mevcut metin saklanır.
3. Etkin pencereye Ctrl+C gönderilir; panonun değiştiği sıra numarasından anlaşılır.
4. Metin düzeltilir. Değişiklik yoksa hiçbir şey yapıştırılmaz (biçimlendirme korunur).
5. Düzeltilmiş metin panoya yazılır, Ctrl+V gönderilir.
6. Kısa bir beklemeden sonra panonun eski metni geri yüklenir.

Şimdilik yalnızca Windows desteklenir (``RegisterHotKey`` + ``keybd_event``,
ek bağımlılık yok). Akış mantığı platformdan bağımsız yazıldığı için testlerde
sahte bir ``SelectionIO`` ile sınanır.
"""

from __future__ import annotations

import logging
import sys
import time
from dataclasses import dataclass
from typing import Protocol

from .checker import Checker

log = logging.getLogger("turkce_imla.hotkey")

DEFAULT_HOTKEY = "ctrl+shift+y"

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
_MODIFIERS = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
}
_MOD_VKS = {MOD_ALT: (0x12,), MOD_CONTROL: (0x11,), MOD_SHIFT: (0x10,), MOD_WIN: (0x5B, 0x5C)}
_MOD_NAMES = {MOD_CONTROL: "Ctrl", MOD_ALT: "Alt", MOD_SHIFT: "Shift", MOD_WIN: "Win"}


class HotkeyError(RuntimeError):
    pass


@dataclass(frozen=True)
class Hotkey:
    modifiers: int
    vk: int
    key_name: str

    def __str__(self) -> str:
        mods = [name for bit, name in _MOD_NAMES.items() if self.modifiers & bit]
        return "+".join([*mods, self.key_name])

    @property
    def held_vks(self) -> tuple[int, ...]:
        """Bırakılması beklenecek tüm tuşların sanal tuş kodları."""
        vks = [vk for bit, codes in _MOD_VKS.items() if self.modifiers & bit for vk in codes]
        return (*vks, self.vk)


def parse_hotkey(spec: str) -> Hotkey:
    """``"ctrl+shift+y"``, ``"Ctrl+Alt+F9"`` gibi bir tanımı çözer."""
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    modifiers = 0
    keys: list[str] = []
    for part in parts:
        if part in _MODIFIERS:
            modifiers |= _MODIFIERS[part]
        else:
            keys.append(part)
    if len(keys) != 1:
        raise HotkeyError(f"{spec!r}: tam olarak bir tuş olmalı (ör. ctrl+shift+y)")
    if not modifiers:
        raise HotkeyError(f"{spec!r}: en az bir değiştirici (ctrl, alt, shift, win) gerekli")
    key = keys[0]
    if len(key) == 1 and key.isascii() and key.isalnum():
        return Hotkey(modifiers, ord(key.upper()), key.upper())
    if key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return Hotkey(modifiers, 0x6F + int(key[1:]), key.upper())
    raise HotkeyError(
        f"{spec!r}: desteklenmeyen tuş {key!r}. A-Z, 0-9 ya da F1-F24 kullanın "
        "(Türkçe harfler klavye düzenine göre değiştiği için desteklenmez)."
    )


# ---------------------------------------------------------------------- akış
class SelectionIO(Protocol):
    """Kısayol akışının işletim sistemiyle konuştuğu arayüz (testlerde taklit edilir)."""

    def keys_down(self, vks: tuple[int, ...]) -> bool: ...
    def clipboard_sequence(self) -> int: ...
    def get_text(self) -> str | None: ...
    def set_text(self, text: str) -> None: ...
    def send_copy(self) -> None: ...
    def send_paste(self) -> None: ...


@dataclass
class Timing:
    release_timeout: float = 2.0
    copy_timeout: float = 1.0
    paste_settle: float = 0.5
    poll: float = 0.02


def fix_selection(checker: Checker, io: SelectionIO, hotkey: Hotkey, timing: Timing = Timing()) -> str:
    """Seçili metni düzeltir. Sonucu açıklayan kısa bir durum kodu döndürür:

    ``"düzeltildi"``, ``"değişiklik-yok"``, ``"seçim-yok"``, ``"tuşlar-bırakılmadı"``.
    """
    deadline = time.monotonic() + timing.release_timeout
    while io.keys_down(hotkey.held_vks):
        if time.monotonic() > deadline:
            return "tuşlar-bırakılmadı"
        time.sleep(timing.poll)

    saved = io.get_text()
    seq = io.clipboard_sequence()
    io.send_copy()

    deadline = time.monotonic() + timing.copy_timeout
    while io.clipboard_sequence() == seq:
        if time.monotonic() > deadline:
            return "seçim-yok"
        time.sleep(timing.poll)
    time.sleep(timing.poll)  # bazı uygulamalar panoyu birkaç adımda doldurur

    text = io.get_text() or ""

    def restore() -> None:
        if saved is not None:
            io.set_text(saved)

    if not text.strip():
        restore()
        return "seçim-yok"

    result = checker.fix(text)
    if not result.changed:
        restore()
        return "değişiklik-yok"

    io.set_text(result.text)
    io.send_paste()
    time.sleep(timing.paste_settle)  # uygulama yapıştırmayı bitirmeden pano değişmesin
    restore()
    log.info("%d düzeltme: %s", len(result.applied), "; ".join(i.message for i in result.applied))
    return "düzeltildi"


# ------------------------------------------------------------------- Windows
class WindowsSelectionIO:  # pragma: no cover - gerçek klavye/pano gerektirir
    CF_UNICODETEXT = 13
    VK_CONTROL, VK_C, VK_V = 0x11, 0x43, 0x56
    KEYEVENTF_KEYUP = 0x2

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        u = ctypes.WinDLL("user32", use_last_error=True)
        u.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.GetClipboardSequenceNumber.argtypes = []
        u.GetClipboardSequenceNumber.restype = wintypes.DWORD
        u.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        u.IsClipboardFormatAvailable.restype = wintypes.BOOL
        u.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
        u.keybd_event.restype = None
        self.user32 = u

    def keys_down(self, vks: tuple[int, ...]) -> bool:
        return any(self.user32.GetAsyncKeyState(vk) & 0x8000 for vk in vks)

    def clipboard_sequence(self) -> int:
        return int(self.user32.GetClipboardSequenceNumber())

    def get_text(self) -> str | None:
        from . import clipboard

        if not self.user32.IsClipboardFormatAvailable(self.CF_UNICODETEXT):
            return None
        return clipboard.get_text()

    def set_text(self, text: str) -> None:
        from . import clipboard

        clipboard.set_text(text)

    def _chord(self, vk: int) -> None:
        ke = self.user32.keybd_event
        ke(self.VK_CONTROL, 0, 0, 0)
        ke(vk, 0, 0, 0)
        ke(vk, 0, self.KEYEVENTF_KEYUP, 0)
        ke(self.VK_CONTROL, 0, self.KEYEVENTF_KEYUP, 0)

    def send_copy(self) -> None:
        self._chord(self.VK_C)

    def send_paste(self) -> None:
        self._chord(self.VK_V)


def _beep(kind: str) -> None:  # pragma: no cover
    try:
        import winsound

        winsound.MessageBeep({"ok": 0x0, "bilgi": 0x40, "hata": 0x10}[kind])
    except Exception:
        pass


def run_hotkey_loop(checker: Checker, hotkey: Hotkey) -> None:  # pragma: no cover
    """Kısayolu kaydeder ve Ctrl+C (ya da süreç sonlandırılana) kadar dinler."""
    if sys.platform != "win32":
        raise HotkeyError("Kısayol modu şimdilik yalnızca Windows'ta destekleniyor. "
                          "macOS/Linux'ta 'imla --clipboard' komutunu sistem kısayoluna atayabilirsiniz.")
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL("user32", use_last_error=True)
    u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    u.RegisterHotKey.restype = wintypes.BOOL
    u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    u.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    u.PeekMessageW.restype = wintypes.BOOL

    hotkey_id, wm_hotkey, pm_remove = 1, 0x0312, 0x1
    if not u.RegisterHotKey(None, hotkey_id, hotkey.modifiers | MOD_NOREPEAT, hotkey.vk):
        raise HotkeyError(
            f"{hotkey} kısayolu kaydedilemedi. Başka bir program bu kısayolu kullanıyor "
            "ya da imla kısayol modu zaten çalışıyor olabilir."
        )
    io = WindowsSelectionIO()
    log.info("%s kısayolu etkin. Herhangi bir uygulamada metni seçip %s tuşlarına basın.", hotkey, hotkey)
    msg = wintypes.MSG()
    try:
        while True:
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, pm_remove):
                if msg.message == wm_hotkey and msg.wParam == hotkey_id:
                    try:
                        status = fix_selection(checker, io, hotkey)
                    except Exception:
                        log.exception("Seçim düzeltilirken hata oluştu")
                        _beep("hata")
                        continue
                    log.info("Sonuç: %s", status)
                    if status == "değişiklik-yok":
                        _beep("bilgi")
                    elif status != "düzeltildi":
                        _beep("hata")
            time.sleep(0.05)  # Ctrl+C ile kesilebilsin diye engellemeyen döngü
    finally:
        u.UnregisterHotKey(None, hotkey_id)
