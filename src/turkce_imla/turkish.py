"""Türkçeye özgü, locale'den bağımsız metin yardımcıları.

Python'un ``str.lower()`` / ``str.upper()`` metotları Unicode varsayılanlarını
kullanır ve Türkçe için yanlış sonuç verir:

    >>> "I".lower()        # Türkçede "ı" olmalı
    'i'
    >>> "İ".lower()        # "i" + birleşik nokta (U+0307), iki karakter!
    'i̇'
    >>> "i".upper()        # Türkçede "İ" olmalı
    'I'

Bu modüldeki fonksiyonlar sistem locale'ine hiç dokunmaz; dönüşümleri açık bir
eşleme tablosuyla yapar. Bu yüzden Windows, Linux ve macOS'ta aynı sonucu verir.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "LETTER",
    "WORD_RE",
    "normalize",
    "tr_lower",
    "tr_upper",
    "tr_capitalize",
    "is_all_upper",
    "match_case",
    "tr_ci_pattern",
]

#: Tek bir harf (rakam ve alt çizgi hariç Unicode "kelime" karakteri).
LETTER = r"[^\W\d_]"

#: Metindeki kelimeleri (yalnızca harf dizilerini) yakalar.
WORD_RE = re.compile(LETTER + "+")

_LOWER_MAP = str.maketrans({"I": "ı", "İ": "i"})
_UPPER_MAP = str.maketrans({"i": "İ", "ı": "I"})


def normalize(text: str) -> str:
    """Metni NFC biçimine getirir.

    Örneğin ``"I" + U+0307`` (ayrık yazılmış İ) tek karakterlik ``"İ"`` olur;
    böylece kurallar her kaynaktan gelen metinde aynı şekilde çalışır.
    """
    return unicodedata.normalize("NFC", text)


def tr_lower(text: str) -> str:
    """Türkçe kurallarına göre küçük harfe çevirir (``I→ı``, ``İ→i``).

    Uzunluğu korur: dönüşüm sonucu her karakter yine tek karakterdir (Türkçe
    alfabe için). Bu, ofset hesaplarının güvenli kalmasını sağlar.
    """
    return text.translate(_LOWER_MAP).lower()


def tr_upper(text: str) -> str:
    """Türkçe kurallarına göre büyük harfe çevirir (``i→İ``, ``ı→I``)."""
    return text.translate(_UPPER_MAP).upper()


def tr_capitalize(text: str) -> str:
    """Yalnızca ilk karakteri Türkçe kurallarına göre büyütür; gerisine dokunmaz."""
    if not text:
        return text
    return tr_upper(text[0]) + text[1:]


def is_all_upper(text: str) -> bool:
    """Metindeki tüm harfler büyükse ve en az iki harf varsa ``True`` döner."""
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < 2:
        return False
    return all(tr_upper(ch) == ch and tr_lower(ch) != ch for ch in letters)


def match_case(original: str, replacement: str) -> str:
    """``replacement``'ı ``original``'ın büyük/küçük harf düzenine uydurur.

    * ``HERKEZ``  → ``HERKES``  (tamamı büyük)
    * ``Herkez``  → ``Herkes``  (ilk harf büyük)
    * ``herkez``  → ``herkes``  (olduğu gibi)
    """
    if is_all_upper(original):
        return tr_upper(replacement)
    first = next((ch for ch in original if ch.isalpha()), "")
    if first and tr_upper(first) == first and tr_lower(first) != first:
        return tr_capitalize(replacement)
    return replacement


def tr_ci_pattern(text: str) -> str:
    """Türkçe büyük/küçük harf duyarsız bir regex parçası üretir.

    ``re.IGNORECASE`` Türkçe ``i/İ`` ve ``ı/I`` eşleşmelerini yanlış yapar.
    Bunun yerine her harfi açıkça bir karakter sınıfına çeviririz::

        "için" → "[iİ][çÇ][iİ][nN]"
        "ışık" → "[ıI][şŞ][ıI][kK]"

    Boşluklar ``\\s+`` olur; böylece "hiç  bir" veya satır sonuyla bölünmüş
    ifadeler de yakalanır.
    """
    parts: list[str] = []
    for ch in text:
        if ch.isspace():
            if not parts or parts[-1] != r"\s+":
                parts.append(r"\s+")
            continue
        if ch.isalpha():
            variants = sorted(
                v for v in {ch, tr_lower(ch), tr_upper(ch)} if len(v) == 1
            )
            if len(variants) > 1:
                parts.append("[" + "".join(re.escape(v) for v in variants) + "]")
                continue
        parts.append(re.escape(ch))
    return "".join(parts)
