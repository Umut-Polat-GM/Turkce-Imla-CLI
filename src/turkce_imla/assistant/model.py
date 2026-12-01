"""Yazım asistanının platformdan bağımsız mantığı (testlerle sınanır).

* ``locate_issues``: Denetleyicinin bulduğu sorunları ham metindeki konumlara eşler.
* ``IgnoreList``: Kullanıcının ✕ ile reddettiği öneriler.
* ``layout_balloons``: Balonları çakışmadan, ekrana sığacak şekilde yerleştirir.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

from ..models import Issue, Severity
from ..turkish import tr_lower

Rect = tuple[float, float, float, float]  # (sol, üst, sağ, alt) — fiziksel ekran pikseli


@dataclass(frozen=True)
class Span:
    """Ham metindeki bir sorunun konumu (Python karakter ofsetleri)."""

    issue: Issue
    start: int
    end: int


def locate_issues(text: str, issues: Iterable[Issue]) -> list[Span]:
    """Sorunları ham metinde sırayla arayarak konumlandırır.

    ``Checker`` metni NFC'ye çevirdiği için ofsetler ham metinden kayabilir;
    sorunun orijinal metnini ham metinde sırayla aramak bu kaymaya dayanıklıdır.
    """
    spans: list[Span] = []
    cursor = 0
    for issue in sorted(issues, key=lambda i: i.start):
        if not issue.original:
            continue
        # Önce beklenen konumu dene (normalleştirme yoksa en hızlı ve kesin yol).
        if text.startswith(issue.original, issue.start) and issue.start >= cursor:
            pos = issue.start
        else:
            pos = text.find(issue.original, cursor)
        if pos < 0:
            continue
        spans.append(Span(issue, pos, pos + len(issue.original)))
        cursor = pos + len(issue.original)
    return spans


def utf16_offsets(text: str) -> list[int]:
    """Her Python karakter ofseti için UTF-16 kod birimi ofsetini döndürür.

    Windows metin kutuları UTF-16 ofsetleriyle çalışır; emoji gibi BMP dışı
    karakterler orada iki birim sayılır.
    """
    out = [0] * (len(text) + 1)
    n = 0
    for i, ch in enumerate(text):
        out[i] = n
        n += 2 if ord(ch) > 0xFFFF else 1
    out[len(text)] = n
    return out


def diff_segments(original: str, suggestion: str) -> list[tuple[str, bool]]:
    """Öneriyi ``(parça, değişti_mi)`` parçalarına böler; balonda değişen harfler vurgulanır.

    "yanlız → yalnız" gibi yer değiştirmelerde öneri ilk bakışta aynı görünür;
    farklı harfleri vurgulamak bunu önler. Uzunluklar eşitse harf harf
    karşılaştırılır (yer değiştiren iki harf de vurgulanır), değilse ``difflib``.
    """
    a, b = tr_lower(original), tr_lower(suggestion)
    flags: list[bool]
    if len(a) == len(b):
        flags = [x != y for x, y in zip(a, b)]
    else:
        import difflib

        flags = [True] * len(b)
        for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == "equal":
                flags[j1:j2] = [False] * (j2 - j1)
    segments: list[tuple[str, bool]] = []
    for ch, changed in zip(suggestion, flags):
        if segments and segments[-1][1] == changed:
            segments[-1] = (segments[-1][0] + ch, changed)
        else:
            segments.append((ch, changed))
    return segments


def is_word_issue(issue: Issue) -> bool:
    """Balonda gösterilmeye değer, harf içeren (yazım) sorunları."""
    return any(ch.isalpha() for ch in issue.original)


class IgnoreList:
    """✕ ile reddedilen öneriler. Anahtar: (pencere, kural, kelime).

    Kullanıcı bir öneriyi reddettiğinde aynı penceredeki aynı kelime oturum
    boyunca bir daha işaretlenmez; başka pencerelerde işaretlenmeye devam eder.
    """

    def __init__(self) -> None:
        self._keys: set[tuple[int, str, str]] = set()
        self._lock = threading.Lock()

    @staticmethod
    def key(window: int, issue: Issue) -> tuple[int, str, str]:
        return (window, issue.rule_id, " ".join(tr_lower(issue.original).split()))

    def add(self, window: int, issue: Issue) -> None:
        with self._lock:
            self._keys.add(self.key(window, issue))

    def __contains__(self, item: tuple[int, Issue]) -> bool:
        window, issue = item
        with self._lock:
            return self.key(window, issue) in self._keys

    def __len__(self) -> int:
        return len(self._keys)


# ----------------------------------------------------------------- görünüm
@dataclass
class Mark:
    """Ekranda gösterilecek bir sorun: alt çizgi dikdörtgenleri ve öneriler."""

    id: int
    rects: list[Rect]
    original: str
    suggestions: tuple[str, ...]
    message: str
    severity: Severity
    selected: bool = False  # kelime seçili ya da imleç kelimenin içinde (kart açılır)
    caret_distance: float = 0.0  # imlece uzaklık (sıralama için)
    show_balloon: bool = True
    category: str = ""
    note: str = ""
    rule_id: str = ""

    @property
    def can_add_to_dictionary(self) -> bool:
        return self.rule_id == "SOZLUK"


@dataclass
class Snapshot:
    window: int = 0
    marks: list[Mark] = field(default_factory=list)
    area: Rect | None = None  # yazı alanının ekrandaki dikdörtgeni (rozet için)

    def signature(self) -> tuple:
        return (
            self.window,
            tuple(round(v) for v in self.area) if self.area else None,
            tuple(
                (m.id, tuple(tuple(round(v) for v in r) for r in m.rects), m.suggestions, m.selected, m.show_balloon)
                for m in self.marks
            ),
        )


def _inside(point: tuple[float, float], rect: Rect, pad: float = 0) -> bool:
    x, y = point
    return rect[0] - pad <= x <= rect[2] + pad and rect[1] - pad <= y <= rect[3] + pad


class CardController:
    """Hangi kelimenin öneri kartının açık olacağına karar verir (aynı anda tek kart).

    Öncelik sırası:
    1. Kullanıcının seçtiği / imlecin içinde durduğu kelime (çift tıklama, tıklama).
    2. Sayaç rozetine tıklanarak açılan kelime.
    3. Farenin üzerinde ``dwell`` saniye beklediği kelime. Fare kelimeden ve
       karttan ayrıldıktan ``linger`` saniye sonra kart kapanır (karta
       ulaşabilmek için tolerans).
    """

    def __init__(self, dwell: float = 0.4, linger: float = 0.6) -> None:
        self.dwell = dwell
        self.linger = linger
        self.forced: int | None = None
        self._hover_candidate: int | None = None
        self._hover_since = 0.0
        self._hover_open: int | None = None
        self._left_since: float | None = None

    def cycle(self, marks: Sequence[Mark]) -> int | None:
        """Rozete tıklandığında: sıradaki kelimenin kartını aç."""
        ids = [m.id for m in sorted(marks, key=lambda m: (m.rects[0][1], m.rects[0][0]) if m.rects else (0, 0))]
        if not ids:
            self.forced = None
        elif self.forced in ids:
            self.forced = ids[(ids.index(self.forced) + 1) % len(ids)]
        else:
            self.forced = ids[0]
        self._hover_open = None
        return self.forced

    def close(self) -> None:
        self.forced = self._hover_open = self._hover_candidate = None

    def update(self, now: float, cursor: tuple[float, float] | None, marks: Sequence[Mark],
               card: Rect | None = None) -> int | None:
        ids = {m.id for m in marks}
        if self.forced not in ids:
            self.forced = None
        if self._hover_open not in ids:
            self._hover_open = None

        selected = next((m.id for m in marks if m.selected), None)
        if selected is not None:
            self.forced = None
            return selected

        under = None
        if cursor is not None:
            under = next((m.id for m in marks if any(_inside(cursor, r, 2) for r in m.rects)), None)

        if self._hover_open is not None:
            on_card = card is not None and cursor is not None and _inside(cursor, card, 4)
            if under == self._hover_open or on_card:
                self._left_since = None
            elif under is not None and under != self._hover_open:
                self._hover_open, self._left_since = None, None
            else:
                if self._left_since is None:
                    self._left_since = now
                if now - self._left_since >= self.linger:
                    self._hover_open, self._left_since = None, None

        if under is not None and under != self._hover_open:
            if under != self._hover_candidate:
                self._hover_candidate, self._hover_since = under, now
            elif now - self._hover_since >= self.dwell:
                self._hover_open, self._left_since = under, None
                self.forced = None
        elif under is None:
            self._hover_candidate = None

        return self.forced if self.forced is not None else self._hover_open


@dataclass(frozen=True)
class BalloonPlacement:
    mark_id: int
    left: float
    top: float
    width: float
    height: float
    above: bool  # balon kelimenin üstünde mi (değilse altında)

    @property
    def rect(self) -> Rect:
        return (self.left, self.top, self.left + self.width, self.top + self.height)


def _intersects(a: Rect, b: Rect, margin: float = 2) -> bool:
    return a[0] < b[2] + margin and b[0] < a[2] + margin and a[1] < b[3] + margin and b[1] < a[3] + margin


def layout_balloons(
    marks: Sequence[Mark],
    size_of: Callable[[Mark], tuple[float, float]],
    screen: Rect,
    *,
    gap: float = 6,
    max_balloons: int = 5,
) -> list[BalloonPlacement]:
    """Balonları yerleştirir.

    Öncelik: seçili kelime → imlece en yakın kelime. Başka bir balonla veya
    işaretli bir kelimeyle çakışan balon atlanır (kelimenin alt çizgisi kalır;
    kullanıcı kelimeye çift tıklayarak balonu açabilir). Seçili kelimenin balonu
    her durumda gösterilir.
    """
    candidates = sorted(
        (m for m in marks if m.rects and m.show_balloon),
        key=lambda m: (not m.selected, m.caret_distance),
    )
    word_rects = [r for m in marks for r in m.rects]
    placed: list[BalloonPlacement] = []
    for mark in candidates:
        if len(placed) >= max_balloons and not mark.selected:
            break
        width, height = size_of(mark)
        anchor = mark.rects[0]
        left = min(max(anchor[0] - 4, screen[0]), screen[2] - width)
        options = [(anchor[1] - gap - height, True), (anchor[3] + gap, False)]
        chosen = None
        for top, above in options:
            if top < screen[1] or top + height > screen[3]:
                continue
            box = (left, top, left + width, top + height)
            collides = any(_intersects(box, p.rect) for p in placed) or any(
                _intersects(box, r, margin=0) for r in word_rects
            )
            if not collides or mark.selected:
                chosen = BalloonPlacement(mark.id, left, top, width, height, above)
                break
        if chosen is None and mark.selected:
            top, above = options[0] if options[0][0] >= screen[1] else options[1]
            chosen = BalloonPlacement(mark.id, left, top, width, height, above)
        if chosen is not None:
            if mark.selected:  # seçili balonla çakışanları çıkar
                placed = [p for p in placed if not _intersects(chosen.rect, p.rect)]
            placed.append(chosen)
    return placed
