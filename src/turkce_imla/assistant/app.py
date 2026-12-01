"""Yazım asistanı: arka planda çalışır, yanlış kelimelerin altını çizip öneri balonu gösterir.

Mimari:
* **İşçi iş parçacığı** her ~300 ms'de odaktaki metin alanını okur, denetler,
  kelimelerin ekran konumlarını hesaplar ve bir ``Snapshot`` yayımlar. Tüm UI
  Automation (COM) nesneleri bu iş parçacığında yaşar; düzeltme ve yoksayma
  komutları da bir kuyruk üzerinden burada işlenir.
* **Ana iş parçacığı** Tk katmanını çalıştırır ve son ``Snapshot``'ı çizer.
* İsteğe bağlı olarak Ctrl+Shift+Y kısayolu da aynı süreçte dinlenir.
"""

from __future__ import annotations

import ctypes
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path

from ..checker import Checker
from .model import CardController, IgnoreList, Snapshot

log = logging.getLogger("turkce_imla.assistant")

#: Kendi yazım denetimi olan ya da metin denetimi anlamsız olan uygulamalar.
DEFAULT_EXCLUDED = frozenset({
    # Microsoft Office: kendi yazım denetimi var
    "winword.exe", "outlook.exe", "powerpnt.exe", "onenote.exe", "excel.exe", "msaccess.exe",
    # Terminaller ve kod editörleri
    "windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
    "code.exe", "devenv.exe", "idea64.exe", "pycharm64.exe", "sublime_text.exe",
    # Parola yöneticileri
    "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe",
})

MUTEX_NAME = "Local\\TurkceImlaAsistan"


class AssistantError(RuntimeError):
    pass


def pid_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "turkce-imla" / "asistan.pid"


def _set_dpi_awareness() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except Exception:  # pragma: no cover - eski Windows
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def _acquire_single_instance():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        raise AssistantError("Yazım asistanı zaten çalışıyor. Durdurmak için: imla --stop")
    return handle


class Assistant:
    def __init__(self, checker: Checker, *, excluded: set[str] | frozenset[str] = DEFAULT_EXCLUDED,
                 interval: float = 0.3, hotkey=None) -> None:
        self.checker = checker
        self.excluded = {e.lower() for e in excluded}
        self.interval = interval
        self.hotkey = hotkey
        self.ignore = IgnoreList()
        self.commands: queue.Queue = queue.Queue()
        self.latest = Snapshot()
        self._stop = threading.Event()
        self._own_pid = os.getpid()

    # ------------------------------------------------------------- yaşam döngüsü
    def run(self) -> None:
        if sys.platform != "win32":
            raise AssistantError("Yazım asistanı şimdilik yalnızca Windows'ta çalışıyor.")
        _set_dpi_awareness()
        self._mutex = _acquire_single_instance()
        pid_path = pid_file()
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        pid_path.write_text(str(self._own_pid), encoding="ascii")

        if self.hotkey is not None:
            from ..hotkey import HotkeyError, run_hotkey_loop

            def hotkey_thread():
                try:
                    run_hotkey_loop(self.checker, self.hotkey)
                except HotkeyError as exc:
                    log.error("Kısayol kaydedilemedi: %s", exc)

            threading.Thread(target=hotkey_thread, name="kisayol", daemon=True).start()

        threading.Thread(target=self._worker, name="tarayici", daemon=True).start()

        from .overlay import Overlay

        self.cards = CardController()
        self.overlay = Overlay(self._request_apply, self._request_dismiss, self._badge_clicked, self._request_add_word)
        log.info("Yazım asistanı başladı. Hariç tutulan uygulamalar: %s", ", ".join(sorted(self.excluded)))
        self.overlay.root.after(50, self._pump)
        try:
            self.overlay.root.mainloop()
        finally:
            self._stop.set()
            try:
                pid_path.unlink()
            except OSError:
                pass

    # ------------------------------------------------------------- ana iş parçacığı
    def _pump(self) -> None:
        from .overlay import cursor_pos, user32

        snap = self.latest
        fg = user32.GetForegroundWindow()
        if not snap.marks or (fg and int(fg) != snap.window):
            self.cards.close()
            self.overlay.clear()  # pencere değiştiyse hemen gizle
        else:
            open_id = self.cards.update(time.monotonic(), cursor_pos(), snap.marks, self.overlay.card_rect)
            self.overlay.render(snap, open_id)
        self.overlay.root.after(40, self._pump)

    def _badge_clicked(self) -> None:
        self.cards.cycle(self.latest.marks)

    def _request_apply(self, mark_id: int, replacement: str) -> None:
        self.cards.close()
        self.commands.put(("apply", mark_id, replacement))

    def _request_add_word(self, mark_id: int) -> None:
        self.cards.close()
        self.latest = Snapshot(self.latest.window, [m for m in self.latest.marks if m.id != mark_id], self.latest.area)
        self.commands.put(("add_word", mark_id, None))

    def _request_dismiss(self, mark_id: int) -> None:
        self.cards.close()
        self.latest = Snapshot(self.latest.window, [m for m in self.latest.marks if m.id != mark_id])
        self.commands.put(("dismiss", mark_id, None))

    # ------------------------------------------------------------- işçi iş parçacığı
    def _worker(self) -> None:
        try:
            import comtypes

            comtypes.CoInitialize()
        except Exception:
            pass
        from .win32 import foreground, make_target

        try:  # Sözlüğü ve öneri sıralama verisini baştan hazırla: ilk kart gecikmesin.
            from ..dictionary import get_dictionary

            d = get_dictionary()
            if d is not None:
                d._suffix_frequencies()
                log.info("Türkçe sözlük yüklendi.")
        except Exception:
            log.exception("Sözlük yüklenemedi; yalnızca yerleşik kurallar kullanılacak")

        actions: dict = {}
        window = 0
        target_key = None
        target = None
        while not self._stop.is_set():
            try:
                cmd, mark_id, value = self.commands.get(timeout=self.interval)
                entry = actions.get(mark_id)
                if entry is not None:
                    action, issue = entry
                    if cmd == "apply":
                        ok = action(value)
                        log.info("Düzeltme %s: %r → %r", "uygulandı" if ok else "uygulanamadı", issue.original, value)
                    elif cmd == "dismiss":
                        self.ignore.add(window, issue)
                        log.info("Öneri reddedildi: %r", issue.original)
                    elif cmd == "add_word":
                        from ..dictionary import get_dictionary

                        d = get_dictionary()
                        if d is not None:
                            d.add_user_word(issue.original)
                            target_key = None  # önbelleği temizle, yeniden tara
                            log.info("Kişisel sözlüğe eklendi: %r", issue.original)
                time.sleep(0.05)
            except queue.Empty:
                pass
            try:
                fg = foreground()
                if fg is None or fg.pid == self._own_pid or fg.process in self.excluded:
                    self.latest, actions = Snapshot(), {}
                    continue
                key = (fg.window, fg.focus)
                if key != target_key:
                    target_key, target = key, make_target(fg, self.checker)
                elif target is not None:
                    target.fg = fg  # imleç bilgisi güncel kalsın
                result = target.scan(self.ignore) if target else None
                if result is None:
                    self.latest, actions = Snapshot(), {}
                    continue
                window, actions = result.window, result.actions
                self.latest = Snapshot(result.window, result.marks, result.area)
            except Exception:
                log.exception("Tarama hatası")
                self.latest, actions, target_key = Snapshot(), {}, None
                time.sleep(1)


def stop_running() -> bool:
    """Çalışan asistanı (pid dosyasındaki süreç) durdurur."""
    path = pid_file()
    try:
        pid = int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return False
    from .win32 import kernel32

    handle = kernel32.OpenProcess(0x0001 | 0x1000, False, pid)  # TERMINATE | QUERY_LIMITED
    if not handle:
        path.unlink(missing_ok=True)
        return False
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_uint32(1024)
        kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
        if not os.path.basename(buf.value).lower().startswith("python"):
            return False  # pid başka bir sürece geçmiş; dokunma
        ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(handle), 0)
    finally:
        kernel32.CloseHandle(handle)
    path.unlink(missing_ok=True)
    return True
