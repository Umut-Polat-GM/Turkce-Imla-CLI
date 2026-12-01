"""Yazım asistanının platformdan bağımsız mantığı."""

from turkce_imla.assistant.model import (
    IgnoreList,
    Mark,
    Snapshot,
    is_word_issue,
    layout_balloons,
    locate_issues,
    utf16_offsets,
)
from turkce_imla.models import Severity


def test_locate_issues_matches_checker_offsets(checker):
    text = "Bugün herkez geldi ama yanlız kaldım."
    spans = locate_issues(text, checker.check(text))
    assert [text[s.start : s.end] for s in spans] == ["herkez", "yanlız"]


def test_locate_issues_survives_normalization(checker):
    # Ayrık yazılmış İ (I + U+0307): Checker NFC'ye çevirdiği için ofsetler kayar.
    text = "İstanbul'da herkez var"
    spans = locate_issues(text, checker.check(text))
    assert [text[s.start : s.end] for s in spans] == ["herkez"]


def test_locate_repeated_words(checker):
    text = "herkez ve herkez"
    spans = locate_issues(text, checker.check(text))
    assert [(s.start, s.end) for s in spans] == [(0, 6), (10, 16)]


def test_utf16_offsets():
    assert utf16_offsets("aç😀b") == [0, 1, 2, 4, 5]


def test_word_issue_filter(checker):
    issues = checker.check("herkez ,geldi")
    assert [is_word_issue(i) for i in issues] == [True, False, False]


def test_ignore_list_is_per_window(checker):
    (issue,) = checker.check("herkez")
    (upper,) = checker.check("HERKEZ")
    ignore = IgnoreList()
    ignore.add(1, issue)
    assert (1, issue) in ignore
    assert (1, upper) in ignore  # büyük/küçük harf duyarsız
    assert (2, issue) not in ignore  # başka pencerede işaretlenmeye devam eder


def mark(i, x, y, selected=False, dist=0.0):
    return Mark(i, [(x, y, x + 50, y + 20)], "herkez", ("herkes",), "", Severity.ERROR,
                selected=selected, caret_distance=dist)


SIZE = lambda m: (80, 24)  # noqa: E731
SCREEN = (0, 0, 1000, 800)


def test_balloon_above_word():
    (p,) = layout_balloons([mark(1, 100, 300)], SIZE, SCREEN)
    assert p.above and p.top + p.height <= 300


def test_balloon_below_when_no_room_above():
    (p,) = layout_balloons([mark(1, 100, 5)], SIZE, SCREEN)
    assert not p.above and p.top >= 25


def test_balloon_clamped_to_screen():
    (p,) = layout_balloons([mark(1, 980, 300)], SIZE, SCREEN)
    assert p.left + p.width <= 1000


def _no_overlap(placed):
    rects = [p.rect for p in placed]
    return all(
        not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
        for i, a in enumerate(rects) for b in rects[i + 1 :]
    )


def test_overlapping_balloons_priority_goes_above():
    marks = [mark(1, 100, 300, dist=5), mark(2, 120, 300, dist=1)]
    placed = layout_balloons(marks, SIZE, SCREEN)
    assert placed[0].mark_id == 2 and placed[0].above  # imlece yakın olan üstte
    assert _no_overlap(placed)


def test_crowded_balloons_are_skipped():
    # Aynı satırda yan yana üç kelime: üstte ve altta yalnızca ikisine yer var.
    marks = [mark(1, 100, 300, dist=0), mark(2, 110, 300, dist=1), mark(3, 120, 300, dist=2)]
    placed = layout_balloons(marks, SIZE, SCREEN)
    assert [p.mark_id for p in placed] == [1, 2]
    assert _no_overlap(placed)


def test_selected_word_always_gets_balloon():
    marks = [mark(1, 100, 300, dist=0), mark(2, 120, 300, dist=9, selected=True)]
    placed = layout_balloons(marks, SIZE, SCREEN)
    assert placed[0].mark_id == 2 and placed[0].above
    assert _no_overlap(placed)


def test_balloon_does_not_cover_other_marked_words():
    # 2. kelime, 1. kelimenin balonunun gideceği yerde (bir üst satır).
    marks = [mark(1, 100, 300), mark(2, 100, 272)]
    placed = {p.mark_id: p for p in layout_balloons(marks, SIZE, SCREEN)}
    assert placed[1].above is False  # üst satırdaki kelimeyi örtmemek için alta yerleşir


def test_max_balloons():
    marks = [mark(i, 100 * i, 300) for i in range(1, 9)]
    assert len(layout_balloons(marks, SIZE, SCREEN, max_balloons=3)) == 3


def test_snapshot_signature_changes_with_selection():
    a = Snapshot(1, [mark(1, 0, 0)])
    b = Snapshot(1, [mark(1, 0, 0, selected=True)])
    assert a.signature() != b.signature()


def test_diff_segments_highlights_swapped_letters():
    from turkce_imla.assistant.model import diff_segments

    assert diff_segments("yanlız", "yalnız") == [("ya", False), ("ln", True), ("ız", False)]
    assert diff_segments("Herkez", "Herkes") == [("Herke", False), ("s", True)]
    assert diff_segments("klavuz", "kılavuz") == [("k", False), ("ı", True), ("lavuz", False)]
    assert diff_segments("birşey", "bir şey") == [("bir", False), (" ", True), ("şey", False)]


# --- Öneri kartı: hangi kelimenin kartı açık? (Grammarly tarzı etkileşim) ---
from turkce_imla.assistant.model import CardController  # noqa: E402


def two_marks(selected_id=None):
    return [mark(1, 100, 300, selected=selected_id == 1), mark(2, 400, 300, selected=selected_id == 2)]


ON_1 = (120, 310)  # 1. kelimenin üstü
ON_2 = (420, 310)
NOWHERE = (900, 700)


def test_no_card_by_default():
    cc = CardController()
    assert cc.update(0.0, NOWHERE, two_marks()) is None


def test_selection_or_click_opens_card_immediately():
    cc = CardController()
    assert cc.update(0.0, NOWHERE, two_marks(selected_id=2)) == 2


def test_hover_opens_after_dwell_and_closes_after_linger():
    cc = CardController(dwell=0.4, linger=0.6)
    marks = two_marks()
    assert cc.update(0.0, ON_1, marks) is None
    assert cc.update(0.2, ON_1, marks) is None
    assert cc.update(0.5, ON_1, marks) == 1  # bekleme süresi doldu
    assert cc.update(0.6, NOWHERE, marks) == 1  # karta ulaşmak için tolerans
    assert cc.update(1.3, NOWHERE, marks) is None


def test_card_stays_open_while_cursor_on_card():
    cc = CardController(dwell=0.1, linger=0.3)
    marks = two_marks()
    cc.update(0.0, ON_1, marks)
    assert cc.update(0.2, ON_1, marks) == 1
    card = (100, 240, 260, 290)
    assert cc.update(1.0, (150, 260), marks, card) == 1
    assert cc.update(2.0, (150, 260), marks, card) == 1


def test_hover_switches_to_other_word():
    cc = CardController(dwell=0.1)
    marks = two_marks()
    cc.update(0.0, ON_1, marks)
    assert cc.update(0.2, ON_1, marks) == 1
    cc.update(0.3, ON_2, marks)
    assert cc.update(0.5, ON_2, marks) == 2


def test_badge_cycles_through_marks_in_reading_order():
    cc = CardController()
    marks = two_marks()
    assert cc.cycle(marks) == 1
    assert cc.update(0.0, NOWHERE, marks) == 1
    assert cc.cycle(marks) == 2
    assert cc.cycle(marks) == 1


def test_card_closes_when_mark_disappears():
    cc = CardController()
    cc.cycle(two_marks())
    assert cc.update(0.0, NOWHERE, [mark(2, 400, 300)]) is None


def test_selection_beats_badge():
    cc = CardController()
    cc.cycle(two_marks())
    assert cc.update(0.0, NOWHERE, two_marks(selected_id=2)) == 2
