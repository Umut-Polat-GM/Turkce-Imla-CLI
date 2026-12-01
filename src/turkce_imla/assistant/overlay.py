"""Ekranın üstünde duran şeffaf katman: alt çizgiler, öneri kartı ve sayaç rozeti.

Görünüm Grammarly'ye benzer:
* Normalde yalnızca yanlış kelimenin altında **düz, yumuşak kırmızı bir çizgi** vardır.
* Kelimeye tıklanınca / çift tıklanınca ya da fare üzerinde bekleyince tek bir
  **öneri kartı** açılır: kategori başlığı, vurgulu öneri satır(lar)ı, isteğe
  bağlı açıklama ve "Yoksay".
* Yazı alanının sağ alt köşesinde **hata sayısı rozeti** durur; tıklamak sıradaki
  hatanın kartını açar.

Teknik:
* Tüm sanal ekranı kaplayan renk anahtarlı (``-transparentcolor``) bir Tk penceresi.
  Anahtar renkli pikseller görünmez ve tıklamayı arkadaki uygulamaya geçirir.
* ``WS_EX_NOACTIVATE`` sayesinde karta tıklamak yazılan uygulamanın odağını çalmaz.
"""

from __future__ import annotations

import ctypes
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes
from dataclasses import replace
from typing import Callable

from ..models import Severity
from .model import Mark, Rect, Snapshot, diff_segments, layout_balloons

KEY = "#ff00ff"  # şeffaf sayılan renk
UNDERLINE = {Severity.ERROR: "#e5484d", Severity.WARNING: "#e8a33d", Severity.INFO: "#3b82f6"}
CARD_BG = "#ffffff"
CARD_BORDER = "#e3e3e3"
SHADOW = "#cfcfcf"
HEADER_FG = "#6b6f76"
SUGGESTION_BG = "#eef2fb"
SUGGESTION_HOVER = "#dfe7f8"
SUGGESTION_FG = "#3557c7"
NOTE_FG = "#6b6f76"
DISMISS_FG = "#5f6368"
ROW_HOVER = "#f3f3f3"
BADGE_BG = "#e5484d"
BADGE_FG = "#ffffff"

NO_SUGGESTION = "Öneri bulunamadı"
ADD_WORD = "Sözlüğe ekle"

CATEGORY_TITLES = {
    "yazım": "Yazım hatası",
    "bitişik-ayrı": "Bitişik / ayrı yazım",
    "özel": "Özel kural",
}

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
GWL_EXSTYLE = -20
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x8, 0x80, 0x08000000


def virtual_screen() -> tuple[int, int, int, int]:
    gsm = user32.GetSystemMetrics
    return gsm(76), gsm(77), gsm(78), gsm(79)  # x, y, genişlik, yükseklik


def cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def card_title(mark: Mark) -> str:
    title = CATEGORY_TITLES.get(mark.category, mark.category.capitalize() if mark.category else "Öneri")
    if mark.severity == Severity.WARNING:
        title = f"Olası {title[0].lower()}{title[1:]}" if mark.category in CATEGORY_TITLES else f"{title} (olası)"
    return title


def wrap_text(text: str, font: tkfont.Font, width: float) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and font.measure(candidate) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


class Overlay:
    def __init__(
        self,
        on_apply: Callable[[int, str], None],
        on_dismiss: Callable[[int], None],
        on_badge: Callable[[], None] | None = None,
        on_add_word: Callable[[int], None] | None = None,
    ) -> None:
        self.on_apply = on_apply
        self.on_dismiss = on_dismiss
        self.on_badge = on_badge or (lambda: None)
        self.on_add_word = on_add_word or (lambda _id: None)
        previous = user32.GetForegroundWindow()

        self.vx, self.vy, vw, vh = virtual_screen()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.geometry(f"{vw}x{vh}+{self.vx}+{self.vy}")
        self.root.configure(bg=KEY)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", KEY)
        self.canvas = tk.Canvas(self.root, bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.root.deiconify()
        self.root.update_idletasks()

        hwnd = int(self.root.wm_frame(), 16)
        style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        self.root.update()
        if previous and user32.GetForegroundWindow() != previous:
            user32.SetForegroundWindow(previous)  # açılışta odağı geri ver

        self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96)
        family = "Segoe UI"
        self.f_header = tkfont.Font(family=family, size=9)
        self.f_sugg = tkfont.Font(family=family, size=11, weight="bold")
        self.f_sugg_changed = tkfont.Font(family=family, size=11, weight="bold", underline=True)
        self.f_note = tkfont.Font(family=family, size=9)
        self.f_row = tkfont.Font(family=family, size=10)
        self.f_icon = tkfont.Font(family="Segoe MDL2 Assets", size=10)
        self.f_badge = tkfont.Font(family=family, size=8, weight="bold")
        self._signature: tuple | None = None
        self._screen = (0, 0, vw, vh)
        #: Açık kartın ekran dikdörtgeni (fare kartın üstündeyken kapanmasın diye).
        self.card_rect: Rect | None = None

    # ------------------------------------------------------------ yardımcılar
    def _px(self, v: float) -> float:
        return v * self.scale

    def _sugg_width(self, original: str, suggestion: str) -> float:
        return sum(
            (self.f_sugg_changed if ch else self.f_sugg).measure(t) for t, ch in diff_segments(original, suggestion)
        )

    def _card_metrics(self, mark: Mark) -> dict:
        px = self._px
        inner = max(
            [self.f_header.measure(card_title(mark))]
            + [self._sugg_width(mark.original, s) + px(16) for s in mark.suggestions]
            + [self.f_note.measure(NO_SUGGESTION)]
            + [self.f_icon.measure("") + px(8) + self.f_row.measure(ADD_WORD)]
        )
        width = max(px(190), min(inner + px(24), px(320)))
        note_lines = wrap_text(mark.note, self.f_note, width - px(24)) if mark.note else []
        header_h, sugg_h, dismiss_h = px(28), px(34), px(32)
        note_h = (self.f_note.metrics("linespace") * len(note_lines) + px(6)) if note_lines else 0
        rows = len(mark.suggestions) or 1  # öneri yoksa "Öneri bulunamadı" satırı
        actions = 2 if mark.can_add_to_dictionary else 1
        height = header_h + sugg_h * rows + note_h + px(4) + dismiss_h * actions + px(4)
        return {"width": width, "height": height, "header_h": header_h, "sugg_h": sugg_h,
                "note_lines": note_lines, "note_h": note_h, "dismiss_h": dismiss_h}

    def _rounded(self, l, t, r, b, radius, **kw):
        rad = min(radius, (r - l) / 2, (b - t) / 2)
        pts = [l + rad, t, r - rad, t, r, t, r, t + rad, r, b - rad, r, b, r - rad, b,
               l + rad, b, l, b, l, b - rad, l, t + rad, l, t]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    # --------------------------------------------------------------- çizim
    def clear(self) -> None:
        if self._signature is not None:
            self.canvas.delete("all")
            self._signature = None
            self.card_rect = None

    def render(self, snapshot: Snapshot, open_id: int | None) -> None:
        sig = (snapshot.signature(), open_id)
        if sig == self._signature:
            return
        self._signature = sig
        self.canvas.delete("all")
        self.card_rect = None

        def local(r: Rect) -> Rect:
            return (r[0] - self.vx, r[1] - self.vy, r[2] - self.vx, r[3] - self.vy)

        marks = [replace(m, rects=[local(r) for r in m.rects]) for m in snapshot.marks]
        for m in marks:
            for rect in m.rects:
                self._underline(rect, UNDERLINE.get(m.severity, UNDERLINE[Severity.ERROR]), thick=m.id == open_id)

        if snapshot.area and marks:
            self._badge(local(snapshot.area), len(marks))

        opened = next((m for m in marks if m.id == open_id), None)
        if opened is not None:
            card = replace(opened, selected=True)  # her durumda yerleştirilsin
            metrics = self._card_metrics(card)
            placed = layout_balloons([card], lambda _m: (metrics["width"], metrics["height"]), self._screen,
                                     gap=self._px(8), max_balloons=1)
            if placed:
                self._card(card, placed[0], metrics)

    def _underline(self, rect: Rect, color: str, thick: bool = False) -> None:
        x1, _, x2, bottom = rect
        w = self._px(3 if thick else 2)
        y = bottom - self._px(1.5)
        self.canvas.create_line(x1 + w / 2, y, x2 - w / 2, y, fill=color, width=round(w), capstyle=tk.ROUND)

    def _badge(self, area: Rect, count: int) -> None:
        c, px = self.canvas, self._px
        r = px(11)
        cx = min(area[2] - px(22), self._screen[2] - r - 2)
        cy = min(area[3] - px(22), self._screen[3] - r - 2)
        text = str(count) if count < 100 else "99+"
        c.create_oval(cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1, fill=CARD_BG, outline="", tags="badge")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=BADGE_BG, outline="", tags="badge")
        c.create_text(cx, cy, text=text, font=self.f_badge, fill=BADGE_FG, tags="badge")
        self._clickable("badge", lambda e: self.on_badge())

    def _card(self, mark: Mark, p, m: dict) -> None:
        c, px = self.canvas, self._px
        tag = f"b{mark.id}"
        l, t, r = p.left, p.top, p.left + p.width
        b = t + p.height
        self.card_rect = (l + self.vx, t + self.vy, r + self.vx, b + self.vy)
        radius = px(8)
        self._rounded(l + px(1), t + px(2), r + px(2), b + px(3), radius, fill=SHADOW, outline="", tags=tag)
        self._rounded(l, t, r, b, radius, fill=CARD_BG, outline=CARD_BORDER, tags=tag)

        x0, y = l + px(12), t
        # Başlık
        c.create_text(x0, y + m["header_h"] / 2 + px(2), text=card_title(mark), anchor="w",
                      font=self.f_header, fill=HEADER_FG, tags=tag)
        y += m["header_h"]

        # Öneri satırları (vurgulu arka plan, değişen harfler altı çizili)
        for i, suggestion in enumerate(mark.suggestions):
            row = f"{tag}s{i}"
            bg = self._rounded(l + px(6), y + px(2), r - px(6), y + m["sugg_h"] - px(2), px(6),
                               fill=SUGGESTION_BG, outline="", tags=(tag, row))
            x = x0
            for part, changed in diff_segments(mark.original, suggestion):
                font = self.f_sugg_changed if changed else self.f_sugg
                c.create_text(x, y + m["sugg_h"] / 2, text=part, anchor="w", font=font,
                              fill=SUGGESTION_FG, tags=(tag, row))
                x += font.measure(part)
            self._clickable(row, lambda e, s=suggestion: self.on_apply(mark.id, s),
                            hover=(bg, SUGGESTION_BG, SUGGESTION_HOVER))
            y += m["sugg_h"]
        if not mark.suggestions:
            c.create_text(x0, y + m["sugg_h"] / 2, text=NO_SUGGESTION, anchor="w", font=self.f_note,
                          fill=NOTE_FG, tags=tag)
            y += m["sugg_h"]

        # Açıklama (ör. "yada" ayrı bir isimdir...)
        if m["note_lines"]:
            y += px(4)
            for line in m["note_lines"]:
                c.create_text(x0, y, text=line, anchor="nw", font=self.f_note, fill=NOTE_FG, tags=tag)
                y += self.f_note.metrics("linespace")
            y += px(2)

        # Yoksay
        y += px(4)
        row = f"{tag}x"
        bg = c.create_rectangle(l + px(1), y, r - px(1), y + m["dismiss_h"], fill=CARD_BG, outline="",
                                tags=(tag, row))
        cy = y + m["dismiss_h"] / 2
        c.create_text(x0, cy, text="", anchor="w", font=self.f_icon, fill=DISMISS_FG, tags=(tag, row))
        c.create_text(x0 + self.f_icon.measure("") + px(8), cy, text="Yoksay", anchor="w",
                      font=self.f_row, fill=DISMISS_FG, tags=(tag, row))
        self._clickable(row, lambda e: self.on_dismiss(mark.id), hover=(bg, CARD_BG, ROW_HOVER))

        # Sözlüğe ekle (yalnızca sözlük kuralının işaretlerinde)
        if mark.can_add_to_dictionary:
            y += m["dismiss_h"]
            row = f"{tag}a"
            bg = c.create_rectangle(l + px(1), y, r - px(1), y + m["dismiss_h"], fill=CARD_BG, outline="",
                                    tags=(tag, row))
            cy = y + m["dismiss_h"] / 2
            c.create_text(x0, cy, text="", anchor="w", font=self.f_icon, fill=DISMISS_FG, tags=(tag, row))
            c.create_text(x0 + self.f_icon.measure("") + px(8), cy, text=ADD_WORD, anchor="w",
                          font=self.f_row, fill=DISMISS_FG, tags=(tag, row))
            self._clickable(row, lambda e: self.on_add_word(mark.id), hover=(bg, CARD_BG, ROW_HOVER))

    def _clickable(self, tag: str, handler, hover=None) -> None:
        c = self.canvas

        def enter(_e):
            c.configure(cursor="hand2")
            if hover:
                c.itemconfigure(hover[0], fill=hover[2])

        def leave(_e):
            c.configure(cursor="")
            if hover:
                c.itemconfigure(hover[0], fill=hover[1])

        c.tag_bind(tag, "<Button-1>", handler)
        c.tag_bind(tag, "<Enter>", enter)
        c.tag_bind(tag, "<Leave>", leave)
