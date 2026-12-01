"""Sözlükte olmayan kelimeleri bulan kural (``SOZLUK``).

Yanlış alarmı azaltmak için şunlar denetlenmez:
* Cümle ortasında büyük harfle başlayan kelimeler (büyük olasılıkla özel ad).
* Tamamı büyük harfli kelimeler (kısaltma: TDK, NATO).
* Kesme işaretine bitişik parçalar (``Ankara'ya`` → ne "Ankara" ne "ya").
* Türkçede bulunmayan q, w, x harflerini içeren kelimeler (yabancı sözcük).
* Tek harfli kelimeler.

Öneriler kartta sunulur ama ``--fix`` / kısayol tarafından **otomatik
uygulanmaz** (``auto_fix=False``): ilk öneri her zaman doğru olmayabilir.
"""

from __future__ import annotations

import re
from typing import Iterator

from ..models import Issue, Severity
from ..turkish import WORD_RE, is_all_upper, match_case, tr_lower
from .base import Rule

_APOSTROPHES = "'’"
_FOREIGN = set("qwx")
#: Sonunda nokta olduğunda geçerli sayılan yaygın kısaltmalar (vb., bkz., örn.).
ABBREVIATIONS = frozenset({
    "vb", "vs", "bkz", "örn", "vd", "sn", "dr", "prof", "doç", "yrd", "av", "st", "cad", "sok",
    "mah", "tel", "krş", "yy", "bk", "age", "agm", "çev", "haz", "ed", "der", "yay", "ör", "mad",
})
_SENTENCE_START = re.compile(r"(?:^|[.!?…:]\s+|\n\s*|[\"“«(]\s*)$")


class DictionaryRule(Rule):
    id = "SOZLUK"
    category = "yazım"
    description = "Türkçe sözlükte bulunmayan kelimeler (TDD hunspell-tr sözlüğü)."
    severity = Severity.ERROR

    def __init__(self, dictionary=None) -> None:
        self._dictionary = dictionary  # None → ilk kullanımda yüklenir

    @property
    def dictionary(self):
        if self._dictionary is None:
            from ..dictionary import get_dictionary

            self._dictionary = get_dictionary() or False
        return self._dictionary or None

    def check(self, text: str) -> Iterator[Issue]:
        d = self.dictionary
        if d is None:
            return
        for m in WORD_RE.finditer(text):
            word = m.group()
            start, end = m.start(), m.end()
            if len(word) < 2 or _FOREIGN & set(tr_lower(word)):
                continue
            if (start > 0 and text[start - 1] in _APOSTROPHES) or (end < len(text) and text[end] in _APOSTROPHES):
                continue
            if is_all_upper(word) or any(ch.isupper() for ch in word[1:]):
                continue  # kısaltma (TDK) ya da teknik ad (macOS, PyInstaller)
            if word[0].isupper() and not _SENTENCE_START.search(text[max(0, start - 6) : start]) and start != 0:
                continue
            if end < len(text) and (text[end].isdigit() or text[end] in "_-") or (start and text[start - 1] in "_-"):
                continue  # kod/teknik ifade ya da tireli birleşik yapı parçası
            if end < len(text) and text[end] == "." and tr_lower(word) in ABBREVIATIONS:
                continue
            if d.check(word):
                continue
            suggestions = tuple(match_case(word, s) for s in d.suggest(word))
            if suggestions:
                message = f'"{word}" sözlükte yok. Öneri: ' + ", ".join(f'"{s}"' for s in suggestions) + "."
            else:
                message = f'"{word}" sözlükte yok ve öneri bulunamadı.'
            yield Issue(
                start=start,
                end=end,
                rule_id=self.id,
                message=message,
                original=word,
                replacements=suggestions,
                severity=self.severity,
                category=self.category,
                auto_fix=False,
            )
