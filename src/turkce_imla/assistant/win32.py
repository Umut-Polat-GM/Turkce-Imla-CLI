"""Windows'ta odaktaki metin alanını okuma, kelime konumlarını bulma ve düzeltme.

İki "hedef" türü vardır:

* ``EditTarget``  — Klasik Win32 metin kutuları (Not Defteri, çoğu iletişim kutusu).
  Metin ``WM_GETTEXT``, karakter konumları ``EM_POSFROMCHAR`` ile okunur;
  düzeltme ``EM_REPLACESEL`` ile yapılır (uygulamanın Geri Al geçmişine girer).
* ``UIATarget``   — UI Automation ``TextPattern`` destekleyen her şey (WordPad,
  tarayıcılardaki metin alanları, modern uygulamalar). ``comtypes`` gerektirir.

Gizlilik: Parola alanları ve salt okunur alanlar asla okunmaz.
"""

from __future__ import annotations

import ctypes
import logging
import os
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

from ..checker import Checker
from .model import IgnoreList, Mark, Rect, Span, is_word_issue, locate_issues, utf16_offsets

log = logging.getLogger("turkce_imla.assistant")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ------------------------------------------------------------------ imzalar
LRESULT = ctypes.c_ssize_t
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
]
user32.SendMessageTimeoutW.restype = LRESULT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

try:  # Windows 10 1607+
    user32.GetWindowDpiAwarenessContext.argtypes = [wintypes.HWND]
    user32.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.LogicalToPhysicalPointForPerMonitorDPI.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    _HAS_DPI_API = True
except AttributeError:  # pragma: no cover
    _HAS_DPI_API = False


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]

# SendInput ile Unicode metin yazma
INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 0x2, 0x4


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]

# Mesajlar ve stiller
WM_GETTEXT, WM_GETTEXTLENGTH = 0x000D, 0x000E
EM_GETSEL, EM_SETSEL, EM_GETLINECOUNT, EM_LINEINDEX = 0x00B0, 0x00B1, 0x00BA, 0x00BB
EM_REPLACESEL, EM_GETFIRSTVISIBLELINE, EM_POSFROMCHAR = 0x00C2, 0x00CE, 0x00D6
ES_PASSWORD, ES_READONLY, GWL_STYLE = 0x20, 0x800, -16
SMTO_ABORTIFHUNG = 0x2
TIMEOUT_MS = 200
MAX_TEXT = 300_000


# --------------------------------------------------------------- yardımcılar
def send(hwnd, msg, wparam=0, lparam=0) -> int | None:
    """Askıda kalan uygulamada donmamak için zaman aşımlı SendMessage."""
    result = ctypes.c_size_t()
    ok = user32.SendMessageTimeoutW(hwnd, msg, wparam, lparam, SMTO_ABORTIFHUNG, TIMEOUT_MS, ctypes.byref(result))
    return result.value if ok else None


def class_name(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def process_info(hwnd) -> tuple[int, int, str]:
    """``(iş parçacığı, süreç kimliği, süreç adı)``."""
    pid = wintypes.DWORD()
    tid = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    name = ""
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                name = os.path.basename(buf.value).lower()
        finally:
            kernel32.CloseHandle(handle)
    return tid, pid.value, name


def gui_thread_info(tid: int) -> GUITHREADINFO | None:
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    return info if user32.GetGUIThreadInfo(tid, ctypes.byref(info)) else None


def client_to_physical(hwnd, x: int, y: int) -> tuple[int, int]:
    """Hedef pencerenin istemci koordinatını fiziksel ekran pikseline çevirir.

    DPI farkında olmayan (ölçeklenen) uygulamalarda da doğru sonuç verir.
    """
    pt = wintypes.POINT(x, y)
    if _HAS_DPI_API:
        old = user32.SetThreadDpiAwarenessContext(user32.GetWindowDpiAwarenessContext(hwnd))
        try:
            user32.ClientToScreen(hwnd, ctypes.byref(pt))
        finally:
            user32.SetThreadDpiAwarenessContext(old)
        user32.LogicalToPhysicalPointForPerMonitorDPI(hwnd, ctypes.byref(pt))
    else:  # pragma: no cover
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y


def type_text(text: str) -> None:
    """Etkin pencereye metni Unicode tuş olaylarıyla yazar (seçimi değiştirir)."""
    units = text.encode("utf-16-le")
    events = []
    for i in range(0, len(units), 2):
        code = int.from_bytes(units[i : i + 2], "little")
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            events.append(INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, code, flags, 0, 0))))
    if not events:  # boş metin: seçimi sil
        for flags in (0, KEYEVENTF_KEYUP):
            events.append(INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0x2E, 0, flags, 0, 0))))
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


# ------------------------------------------------------------------- hedefler
Action = Callable[[str], bool]


@dataclass
class ScanResult:
    window: int
    marks: list[Mark]
    actions: dict[int, tuple[Action, object]]  # mark id → (düzeltme fonksiyonu, yoksayma için issue)
    area: Rect | None = None  # yazı alanının fiziksel ekran dikdörtgeni


@dataclass
class Foreground:
    window: int
    focus: int
    tid: int
    pid: int
    process: str
    caret: GUITHREADINFO | None


def foreground() -> Foreground | None:
    hwnd = user32.GetForegroundWindow()
    if not hwnd or user32.IsIconic(hwnd):
        return None
    tid, pid, name = process_info(hwnd)
    info = gui_thread_info(tid)
    focus = info.hwndFocus if info and info.hwndFocus else 0
    return Foreground(int(hwnd), int(focus or 0), tid, pid, name, info)


def _mark(mid: int, rects: list[Rect], issue, selected: bool, caret_distance: float) -> Mark:
    return Mark(mid, rects, issue.original, issue.replacements, issue.message, issue.severity,
                selected=selected, caret_distance=caret_distance, category=issue.category,
                note=(issue.extra or {}).get("note", ""), rule_id=issue.rule_id)


def _filter_spans(spans: list[Span], window: int, ignore: IgnoreList) -> list[Span]:
    return [
        s for s in spans
        if is_word_issue(s.issue)
        and (s.issue.fixable or s.issue.rule_id == "SOZLUK")  # önerisiz sözlük işaretleri de gösterilir
        and (window, s.issue) not in ignore
    ]


class EditTarget:
    """Klasik Win32 ``Edit`` denetimi."""

    def __init__(self, fg: Foreground, checker: Checker) -> None:
        self.fg = fg
        self.hwnd = fg.focus
        self.checker = checker
        self._cache: tuple[str, list] | None = None

    @staticmethod
    def supports(fg: Foreground) -> bool:
        if not fg.focus or class_name(fg.focus).lower() != "edit":
            return False
        style = user32.GetWindowLongW(fg.focus, GWL_STYLE)
        return not (style & ES_PASSWORD or style & ES_READONLY)

    def _text(self) -> str | None:
        length = send(self.hwnd, WM_GETTEXTLENGTH)
        if length is None or length > MAX_TEXT:
            return None
        buf = ctypes.create_unicode_buffer(length + 1)
        if send(self.hwnd, WM_GETTEXT, length + 1, ctypes.addressof(buf)) is None:
            return None
        return buf.value

    def _pos(self, index: int) -> tuple[int, int] | None:
        res = send(self.hwnd, EM_POSFROMCHAR, index, 0)
        if res is None or res & 0xFFFFFFFF == 0xFFFFFFFF:
            return None
        x = ctypes.c_short(res & 0xFFFF).value
        y = ctypes.c_short((res >> 16) & 0xFFFF).value
        return x, y

    def _line_height(self, first_line: int, line_count: int) -> int:
        info = self.fg.caret
        if info and info.hwndCaret == self.hwnd:
            h = info.rcCaret.bottom - info.rcCaret.top
            if h > 4:
                return h
        for a, b in ((first_line, first_line + 1), (first_line - 1, first_line)):
            if 0 <= a and b < line_count:
                pa = self._pos(send(self.hwnd, EM_LINEINDEX, a, 0) or 0)
                pb = self._pos(send(self.hwnd, EM_LINEINDEX, b, 0) or 0)
                if pa and pb and pb[1] > pa[1]:
                    return pb[1] - pa[1]
        return 20

    def scan(self, ignore: IgnoreList) -> ScanResult | None:
        text = self._text()
        if text is None:
            return None
        client = wintypes.RECT()
        user32.GetClientRect(self.hwnd, ctypes.byref(client))
        line_count = send(self.hwnd, EM_GETLINECOUNT) or 1
        first = send(self.hwnd, EM_GETFIRSTVISIBLELINE) or 0
        lh = self._line_height(first, line_count)
        last = min(line_count - 1, first + client.bottom // max(lh, 1) + 1)

        bmp = not text or max(text) <= "￿"
        u16 = None if bmp else utf16_offsets(text)

        def to_py(u: int) -> int:  # UTF-16 → Python ofseti
            if bmp:
                return min(u, len(text))
            import bisect

            return bisect.bisect_left(u16, u)

        def to_u16(p: int) -> int:
            return p if bmp else u16[p]

        v_start = to_py(send(self.hwnd, EM_LINEINDEX, first, 0) or 0)
        nxt = send(self.hwnd, EM_LINEINDEX, last + 1, 0) if last + 1 < line_count else None
        v_end = len(text) if nxt is None or nxt > 0xFFFFFFF else to_py(nxt)
        visible = text[v_start:v_end]

        if self._cache and self._cache[0] == visible:
            issues = self._cache[1]
        else:
            issues = self.checker.check(visible)
            self._cache = (visible, issues)
        spans = _filter_spans(locate_issues(visible, issues), self.fg.window, ignore)

        sel = send(self.hwnd, EM_GETSEL)
        sel_start = sel_end = None
        if sel is not None and len(text) < 0xFFFF:
            sel_start, sel_end = sel & 0xFFFF, (sel >> 16) & 0xFFFF

        marks, actions = [], {}
        for span in spans:
            a, b = to_u16(v_start + span.start), to_u16(v_start + span.end)
            if sel_start is not None and sel_start == sel_end == b:
                continue  # kelime hâlâ yazılıyor; boşluk gelince işaretlenir
            rects = self._rects(a, b, lh, client)
            if not rects:
                continue
            selected = sel_start is not None and (
                (sel_start != sel_end and sel_start < b and a < sel_end)  # çift tıklama / seçim
                or (sel_start == sel_end and a < sel_start < b)  # imleç kelimenin içinde (tıklama)
            )
            caret_dist = abs((sel_end if sel_end is not None else 0) - a)
            mid = hash((self.fg.window, a, span.issue.original)) & 0x7FFFFFFF
            marks.append(_mark(mid, rects, span.issue, selected, caret_dist))
            actions[mid] = (self._make_action(a, b, span.issue.original), span.issue)
        l, t = client_to_physical(self.hwnd, 0, 0)
        r, b = client_to_physical(self.hwnd, client.right, client.bottom)
        return ScanResult(self.fg.window, marks, actions, (l, t, r, b))

    def _rects(self, a: int, b: int, lh: int, client: wintypes.RECT) -> list[Rect]:
        points = [self._pos(i) for i in range(a, b + 1)]
        segments: list[list[float]] = []
        widths: list[int] = []
        for i in range(b - a):
            p, q = points[i], points[i + 1]
            if p is None:
                continue
            if q is not None and q[1] == p[1] and q[0] > p[0]:
                right = q[0]
                widths.append(q[0] - p[0])
            else:
                right = p[0] + (sum(widths) / len(widths) if widths else lh * 0.5)
            if segments and segments[-1][1] == p[1]:
                segments[-1][2] = right
            else:
                segments.append([p[0], p[1], right])
        rects: list[Rect] = []
        for x1, y, x2 in segments:
            if y < 0 or y + lh > client.bottom + 2 or x2 < 0 or x1 > client.right:
                continue  # görünür alanın dışında
            l, t = client_to_physical(self.hwnd, int(max(x1, 0)), int(y))
            r, btm = client_to_physical(self.hwnd, int(min(x2, client.right)), int(y + lh))
            rects.append((l, t, r, btm))
        return rects

    def _make_action(self, a: int, b: int, original: str) -> Action:
        hwnd = self.hwnd

        def apply(replacement: str) -> bool:
            # Metin değiştiyse yanlış yere yazmamak için önce doğrula.
            target = EditTarget._text(self)
            if target is None:
                return False
            bmp = max(target, default="a") <= "￿"
            u16 = None if bmp else utf16_offsets(target)
            pa = a if bmp else __import__("bisect").bisect_left(u16, a)
            pb = b if bmp else __import__("bisect").bisect_left(u16, b)
            if target[pa:pb] != original:
                return False
            send(hwnd, EM_SETSEL, a, b)
            buf = ctypes.create_unicode_buffer(replacement)
            send(hwnd, EM_REPLACESEL, 1, ctypes.addressof(buf))  # 1 = Geri Al'a ekle
            after = EditTarget._text(self)
            if after is not None and after == target:  # süreçler arası iletilmediyse yazarak dene
                send(hwnd, EM_SETSEL, a, b)
                type_text(replacement)
            return True

        return apply


class UIATarget:
    """UI Automation ``TextPattern`` destekleyen odaklı öğe."""

    _automation = None
    _UIA = None

    def __init__(self, fg: Foreground, checker: Checker) -> None:
        self.fg = fg
        self.checker = checker

    @classmethod
    def available(cls) -> bool:
        if cls._automation is not None:
            return True
        try:
            import comtypes.client

            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as UIA  # type: ignore

            cls._UIA = UIA
            cls._automation = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
            return True
        except Exception as exc:  # comtypes yok ya da UIA kullanılamıyor
            log.debug("UI Automation kullanılamıyor: %s", exc)
            return False

    def scan(self, ignore: IgnoreList) -> ScanResult | None:
        UIA, auto = self._UIA, self._automation
        try:
            el = auto.GetFocusedElement()
            if not el or el.CurrentProcessId != self.fg.pid or el.CurrentIsPassword:
                return None
            ptr = el.GetCurrentPatternAs(10014, UIA.IUIAutomationTextPattern._iid_)
            if not ptr:
                return None
            tp = ctypes.cast(ptr, ctypes.POINTER(UIA.IUIAutomationTextPattern))
            if el.GetCurrentPropertyValue(30046) is True:  # ValuePattern.IsReadOnly
                return None
            visible = tp.GetVisibleRanges()
            selection = tp.GetSelection()
            sel = selection.GetElement(0) if selection and selection.Length else None
        except Exception as exc:
            log.debug("UIA okunamadı: %s", exc)
            return None

        marks, actions = [], {}
        order = 0
        for i in range(visible.Length):
            rng = visible.GetElement(i)
            try:
                text = rng.GetText(20_000)
            except Exception:
                continue
            spans = _filter_spans(locate_issues(text, self.checker.check(text)), self.fg.window, ignore)
            search = rng.Clone()
            for span in spans:
                try:
                    found = search.FindText(span.issue.original, False, False)
                    if not found:
                        continue
                    search.MoveEndpointByRange(0, found, 1)  # aramaya bulunanın sonundan devam et
                    selected = typing = False
                    if sel is not None:
                        collapsed = sel.CompareEndpoints(0, sel, 1) == 0
                        if collapsed and sel.CompareEndpoints(0, found, 1) == 0:
                            typing = True
                        elif collapsed:  # imleç kelimenin içinde (tıklama)
                            selected = sel.CompareEndpoints(0, found, 0) > 0 and sel.CompareEndpoints(0, found, 1) < 0
                        else:
                            selected = sel.CompareEndpoints(0, found, 1) < 0 and sel.CompareEndpoints(1, found, 0) > 0
                    if typing:
                        continue
                    raw = found.GetBoundingRectangles() or ()
                    rects = [
                        (raw[j], raw[j + 1], raw[j] + raw[j + 2], raw[j + 1] + raw[j + 3])
                        for j in range(0, len(raw) - 3, 4)
                        if raw[j + 2] > 0 and raw[j + 3] > 0
                    ]
                except Exception as exc:
                    log.debug("UIA aralığı işlenemedi: %s", exc)
                    continue
                if not rects:
                    continue
                order += 1
                mid = hash((self.fg.window, i, order, span.issue.original)) & 0x7FFFFFFF
                marks.append(_mark(mid, rects, span.issue, selected, order))
                actions[mid] = (self._make_action(found, span.issue.original), span.issue)
        area = None
        try:
            br = el.CurrentBoundingRectangle
            if br.right > br.left and br.bottom > br.top:
                area = (br.left, br.top, br.right, br.bottom)
        except Exception:
            pass
        return ScanResult(self.fg.window, marks, actions, area)

    @staticmethod
    def _make_action(found, original: str) -> Action:
        def apply(replacement: str) -> bool:
            try:
                if found.GetText(len(original) + 1) != original:
                    return False
                found.Select()
            except Exception:
                return False
            time.sleep(0.03)
            type_text(replacement)
            return True

        return apply


def make_target(fg: Foreground, checker: Checker):
    if EditTarget.supports(fg):
        return EditTarget(fg, checker)
    if UIATarget.available():
        return UIATarget(fg, checker)
    return None
