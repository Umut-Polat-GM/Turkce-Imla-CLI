"""Noktalama ve boşluk kuralları."""

import pytest

from turkce_imla import build_checker


@pytest.mark.parametrize(
    "wrong, right",
    [
        ("Ali  geldi.", "Ali geldi."),
        ("Ali geldi , Ayşe gitti.", "Ali geldi, Ayşe gitti."),
        ("Geldin mi ?", "Geldin mi?"),
        ("Ne güzel !", "Ne güzel!"),
        ("elma,armut", "elma, armut"),
        ("elma;armut", "elma; armut"),
        ("Not:yarın", "Not: yarın"),
        ("geldi.Sonra gitti.", "geldi. Sonra gitti."),
        ("elma,,armut", "elma, armut"),
        ("çay ve ve simit", "çay ve simit"),
        ("Ali geldi ,ama", "Ali geldi, ama"),
    ],
)
def test_punctuation_fixes(fix, wrong, right):
    assert fix(wrong) == right


@pytest.mark.parametrize(
    "text",
    [
        "Fiyatı 3,5 TL.",
        "Saat 10:30'da.",
        "Bekle...",
        "Ne güzel :)",
        "yavaş yavaş yürüdü",
        "    girintili satır",
        "Adresi https://ornek.com/a,b,c sayfası.",
        "E-posta: ali.veli@ornek.com.tr adresine yaz.",
        "Kod: `a,b  =  1` örneği.",
    ],
)
def test_no_false_positives(checker, text):
    assert checker.check(text) == [], [i.message for i in checker.check(text)]


def test_trailing_whitespace_disabled_by_default(checker):
    assert checker.check("satır   \nikinci") == []


def test_trailing_whitespace_can_be_enabled():
    c = build_checker(enable=["SATIR_SONU_BOSLUK"])
    assert c.fix("satır   \r\nikinci  ").text == "satır\r\nikinci"
