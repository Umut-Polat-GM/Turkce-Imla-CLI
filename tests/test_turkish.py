import re

import pytest

from turkce_imla.turkish import (
    is_all_upper,
    match_case,
    normalize,
    tr_capitalize,
    tr_ci_pattern,
    tr_lower,
    tr_upper,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("İSTANBUL", "istanbul"),
        ("IŞIK", "ışık"),
        ("ILIK İKLİM", "ılık iklim"),
        ("ÇĞÖŞÜ", "çğöşü"),
        ("Iğdır", "ığdır"),
    ],
)
def test_tr_lower(text, expected):
    assert tr_lower(text) == expected
    assert len(tr_lower(text)) == len(text)  # ofsetler bozulmamalı


@pytest.mark.parametrize(
    "text, expected",
    [("istanbul", "İSTANBUL"), ("ılık", "ILIK"), ("içişleri", "İÇİŞLERİ"), ("çğöşü", "ÇĞÖŞÜ")],
)
def test_tr_upper(text, expected):
    assert tr_upper(text) == expected


def test_python_default_is_wrong_for_turkish():
    # Bu test, neden özel fonksiyonlara ihtiyaç duyduğumuzu belgeler.
    assert "I".lower() == "i"
    assert len("İ".lower()) == 2


def test_tr_capitalize():
    assert tr_capitalize("istanbul") == "İstanbul"
    assert tr_capitalize("ılık") == "Ilık"
    assert tr_capitalize("") == ""


@pytest.mark.parametrize(
    "original, replacement, expected",
    [
        ("herkez", "herkes", "herkes"),
        ("Herkez", "herkes", "Herkes"),
        ("HERKEZ", "herkes", "HERKES"),
        ("İçin", "için", "İçin"),
        ("YANLIZ", "yalnız", "YALNIZ"),
        ("BİRŞEY", "bir şey", "BİR ŞEY"),
    ],
)
def test_match_case(original, replacement, expected):
    assert match_case(original, replacement) == expected


def test_is_all_upper():
    assert is_all_upper("İSTANBUL")
    assert not is_all_upper("İstanbul")
    assert not is_all_upper("A")  # tek harf: belirsiz


def test_tr_ci_pattern():
    pattern = re.compile(tr_ci_pattern("için ışık"))
    for s in ("için ışık", "İÇİN IŞIK", "İçin   Işık", "için\nışık"):
        assert pattern.fullmatch(s), s
    assert not pattern.fullmatch("ICIN ISIK")


def test_normalize_composes_dotted_i():
    decomposed = "İstanbul"
    assert normalize(decomposed) == "İstanbul"
