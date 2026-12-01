"""Sözlük tabanlı "yanlış → doğru" değiştirme kuralı.

Veri dosyalarındaki (JSON/YAML/TXT) her girdi bir ``Entry`` olur. Üç tür girdi
desteklenir:

* **Tam kelime**: ``yanlız → yalnız``. Yalnızca kelimenin tamamı eşleşir.
* **Kök (stem)**: ``herkez* → herkes``. Kelime bu kökle başlıyorsa eşleşir ve
  ek korunur: ``herkeze → herkese``, ``Herkezin → Herkesin``.
* **İfade (birden çok kelime)**: ``hiç bir → hiçbir``. Kelimeler arasındaki
  boşluk/satır sonu sayısı önemsizdir.

Büyük/küçük harf duyarsızdır ve Türkçe kurallarına uyar (``İ/i``, ``I/ı``);
öneri, orijinal kelimenin harf düzenine uydurulur (``HERKEZ → HERKES``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Iterator, Sequence

from ..models import Issue, Severity
from ..turkish import LETTER, WORD_RE, match_case, tr_ci_pattern, tr_lower
from .base import Rule


#: Kökten sonra gelebilecek bir Türkçe ekin ilk harf(ler)i. Ek ya ünlüyle başlar
#: (herkez-e, şarz-ı) ya da ünsüzle başlayan yaygın eklerden biridir
#: (-lar/-lık, -da/-ta, -ca/-ça, -sı/-sız, -ki, -mı/-ma, -na, -ya).
_SUFFIX_START = re.compile(
    r"(?:[aeıioöuüâîû]|l[aeıiuü]|[dt][aeıiuü]|[cç][aeıiuü]|s[ıiuü]|k[iü]|m[aeıiuü]|n[aeıiuü]|y[aeıiuü])"
)


def split_suffix(stem: str, rest: str) -> tuple[bool, str]:
    """Kökten sonra kalan kısmı değerlendirir: ``(eşleşme_geçerli_mi, korunacak_ek)``.

    * Gerçek bir ek gibi başlıyorsa korunur:  ``yanlız`` + ``lık`` → ``yalnızlık``.
    * Kökün son harfinin tekrarıysa yazım hatasıdır, atılır: ``yanlızz`` → ``yalnız``.
    * Aksi hâlde kelime bu kökle ilgili sayılmaz (yanlış alarm vermemek için).
    """
    if not rest:
        return True, ""
    low = tr_lower(rest)
    if stem and set(low) == {stem[-1]}:
        return True, ""
    if _SUFFIX_START.match(low):
        return True, rest
    return False, ""


@dataclass(frozen=True)
class Entry:
    """Tek bir sözlük girdisi."""

    wrong: str
    corrections: tuple[str, ...]
    stem: bool = False
    note: str = ""
    severity: Severity | None = None

    def __post_init__(self) -> None:
        # Karşılaştırmalar için anahtarı küçük harf + tek boşluk biçimine getir.
        object.__setattr__(self, "wrong", " ".join(tr_lower(self.wrong).split()))
        if not self.wrong:
            raise ValueError("'wrong' alanı boş olamaz")
        if not self.corrections or not all(c.strip() for c in self.corrections):
            raise ValueError(f"{self.wrong!r} için en az bir düzeltme gerekli")
        if any(" ".join(tr_lower(c).split()) == self.wrong for c in self.corrections):
            raise ValueError(f"{self.wrong!r}: düzeltme yanlış biçimle aynı olamaz")

    @property
    def is_phrase(self) -> bool:
        """Tek bir harf dizisi değilse (boşluk, tire, kesme vb. içeriyorsa) regex ile aranır."""
        return WORD_RE.fullmatch(self.wrong) is None


class ReplacementRule(Rule):
    """Bir veri dosyasındaki tüm girdileri tek bir kural olarak uygular."""

    def __init__(
        self,
        rule_id: str,
        entries: Sequence[Entry],
        *,
        category: str = "yazım",
        description: str = "",
        severity: Severity = Severity.ERROR,
        enabled_by_default: bool = True,
        source: str = "",
    ) -> None:
        self.id = rule_id
        self.category = category
        self.description = description
        self.severity = severity
        self.enabled_by_default = enabled_by_default
        self.source = source
        self.entries = tuple(entries)

        self._exact: dict[str, Entry] = {}
        self._stems: list[Entry] = []
        self._phrases: list[tuple[re.Pattern[str], Entry]] = []

        for entry in self.entries:
            if entry.is_phrase:
                pattern = (
                    rf"(?<!{LETTER})"
                    + tr_ci_pattern(entry.wrong)
                    + (rf"(?P<suffix>{LETTER}*)" if entry.stem else "")
                    + rf"(?!{LETTER})"
                )
                self._phrases.append((re.compile(pattern), entry))
            elif entry.stem:
                self._stems.append(entry)
            else:
                self._exact[entry.wrong] = entry
        # En uzun kök önce denenir (ör. "hiçbirşey" "birşey"den önce).
        self._stems.sort(key=lambda e: len(e.wrong), reverse=True)

    def __len__(self) -> int:
        return len(self.entries)

    # ------------------------------------------------------------------ check
    def check(self, text: str) -> Iterator[Issue]:
        yield from self._check_words(text)
        yield from self._check_phrases(text)

    def _check_words(self, text: str) -> Iterable[Issue]:
        for match in WORD_RE.finditer(text):
            word = match.group()
            key = tr_lower(word)
            entry = self._exact.get(key)
            suffix = ""
            if entry is None:
                for candidate in self._stems:
                    if key.startswith(candidate.wrong):
                        ok, suffix = split_suffix(candidate.wrong, word[len(candidate.wrong):])
                        if ok:
                            entry = candidate
                            break
            if entry is not None:
                yield self._make_issue(match.start(), match.end(), word, entry, suffix)

    def _check_phrases(self, text: str) -> Iterable[Issue]:
        for pattern, entry in self._phrases:
            for match in pattern.finditer(text):
                matched = match.group()
                rest = match.group("suffix") if entry.stem else ""
                ok, suffix = split_suffix(entry.wrong, rest)
                if not ok:
                    continue
                yield self._make_issue(match.start(), match.end(), matched, entry, suffix)

    # ---------------------------------------------------------------- helpers
    def _make_issue(self, start: int, end: int, original: str, entry: Entry, suffix: str = "") -> Issue:
        replacements = tuple(match_case(original, c) + suffix for c in entry.corrections)
        suggestion = " ya da ".join(f'"{r}"' for r in replacements)
        message = f'"{original}" yerine {suggestion} yazılmalı.'
        if entry.note:
            message += f" ({entry.note})"
        return Issue(
            start=start,
            end=end,
            rule_id=self.id,
            message=message,
            original=original,
            replacements=replacements,
            severity=entry.severity or self.severity,
            category=self.category,
            extra={"note": entry.note} if entry.note else {},
        )
