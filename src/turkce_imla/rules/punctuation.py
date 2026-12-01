"""Kod tabanlı noktalama ve boşluk kuralları.

Her kural küçük ve bağımsızdır; yenisini eklemek için ``RegexRule`` örneği
oluşturup ``punctuation_rules()`` listesine eklemek yeterlidir.
"""

from __future__ import annotations

import re
from typing import Callable, Iterator, Union

from ..models import Issue, Severity
from ..turkish import LETTER, WORD_RE, tr_lower
from .base import Rule

Replacement = Union[str, Callable[["re.Match[str]"], str]]

_LOWER = "a-zçğıöşüâîû"
_UPPER = "A-ZÇĞİÖŞÜÂÎÛ"


class RegexRule(Rule):
    """Bir düzenli ifadenin her eşleşmesini sorun olarak raporlar."""

    def __init__(
        self,
        rule_id: str,
        pattern: str,
        message: str,
        replacement: Replacement,
        *,
        category: str,
        description: str = "",
        severity: Severity = Severity.ERROR,
        enabled_by_default: bool = True,
        flags: int = 0,
    ) -> None:
        self.id = rule_id
        self.category = category
        self.description = description or message
        self.severity = severity
        self.enabled_by_default = enabled_by_default
        self.message = message
        self.pattern = re.compile(pattern, flags)
        self._replacement = replacement

    def check(self, text: str) -> Iterator[Issue]:
        for m in self.pattern.finditer(text):
            if m.start() == m.end():
                continue
            rep = self._replacement(m) if callable(self._replacement) else self._replacement
            yield Issue(
                start=m.start(),
                end=m.end(),
                rule_id=self.id,
                message=self.message,
                original=m.group(),
                replacements=(rep,),
                severity=self.severity,
                category=self.category,
            )


class RepeatedWordRule(Rule):
    """"ve ve", "için için" gibi art arda tekrarlanan bağlaç/edatları bulur.

    Türkçede ikilemeler ("yavaş yavaş", "koşa koşa") doğal olduğu için yalnızca
    tekrarlanması neredeyse her zaman hata olan sözcüklere bakılır.
    """

    id = "TEKRARLANAN_KELIME"
    category = "tekrar"
    description = "Art arda tekrarlanan bağlaç/edat (ör. \"ve ve\")."
    severity = Severity.WARNING

    WORDS = frozenset(
        {"ve", "veya", "ile", "ama", "fakat", "ancak", "gibi", "ki", "çünkü", "olarak", "yani"}
    )

    def check(self, text: str) -> Iterator[Issue]:
        prev = None
        for m in WORD_RE.finditer(text):
            if prev is not None:
                gap = text[prev.end() : m.start()]
                word = tr_lower(m.group())
                if gap and gap.isspace() and word in self.WORDS and word == tr_lower(prev.group()):
                    yield Issue(
                        start=prev.end(),
                        end=m.end(),
                        rule_id=self.id,
                        message=f'"{m.group()}" kelimesi art arda tekrarlanmış.',
                        original=text[prev.end() : m.end()],
                        replacements=("",),
                        severity=self.severity,
                        category=self.category,
                    )
            prev = m


def punctuation_rules() -> list[Rule]:
    """Yerleşik noktalama/boşluk kurallarının yeni örneklerini döndürür."""
    return [
        RegexRule(
            "COKLU_BOSLUK",
            r"(?<=\S) {2,}(?=\S)",
            "Kelimeler arasında birden fazla boşluk var.",
            " ",
            category="boşluk",
            severity=Severity.WARNING,
        ),
        RegexRule(
            "NOKTALAMA_ONCESI_BOSLUK",
            # Virgül/noktalı virgülden önceki boşluk her zaman hatadır; nokta,
            # iki nokta, ünlem ve soru işareti için yalnızca ardından boşluk veya
            # metin sonu geliyorsa (":)" ya da ".net" gibi durumları atlamak için).
            r"(?<=[^\W_])[ \t]+(?=[,;]|[.:!?]+(?:\s|$))",
            "Noktalama işaretinden önce boşluk bırakılmaz.",
            "",
            category="noktalama",
        ),
        RegexRule(
            "NOKTALAMA_SONRASI_BOSLUK",
            # "elma,armut" / "Not:bu" → virgül/noktalı virgül/iki noktadan sonra harf.
            # "geldi.Sonra" → küçük harften sonraki nokta + büyük harf.
            # "3,5" gibi ondalık sayılara dokunulmaz.
            rf"[,;:](?={LETTER})|(?<=[{_LOWER}]{{2}})[.!?](?=[{_UPPER}])",
            "Noktalama işaretinden sonra boşluk bırakılmalı.",
            lambda m: m.group() + " ",
            category="noktalama",
        ),
        RegexRule(
            "TEKRARLI_NOKTALAMA",
            r"([,;])\1+",
            "Noktalama işareti gereksiz yere tekrarlanmış.",
            lambda m: m.group(1),
            category="noktalama",
        ),
        RegexRule(
            "SATIR_SONU_BOSLUK",
            r"[ \t]+(?=\r?\n|\Z)",
            "Satır sonunda gereksiz boşluk var.",
            "",
            category="boşluk",
            severity=Severity.INFO,
            # Markdown'da satır sonu iki boşluk anlamlı olabildiği için kapalı.
            enabled_by_default=False,
        ),
        RepeatedWordRule(),
    ]
