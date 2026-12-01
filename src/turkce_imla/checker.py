"""Kuralları çalıştıran, sonuçları birleştiren ve düzeltmeleri uygulayan çekirdek."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable, Sequence

from .models import Issue, Severity
from .rules.base import Rule
from .rules.punctuation import punctuation_rules
from .turkish import normalize, tr_lower

#: Kurallardan muaf tutulan bölgeler: kod blokları, satır içi kod, URL, e-posta.
PROTECTED_RE = re.compile(
    # Markdown kod bloğu: satır başındaki ``` ya da ~~~ ile açılır, aynı işaretle kapanır
    # (kapanmamışsa metnin sonuna kadar). Satır içindeki ``` bir bloğu açmaz.
    r"^[ \t]{0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n.*?(?:^[ \t]{0,3}(?P=fence)[ \t]*$|\Z)"
    # Satır içi kod: aynı sayıda ters tırnakla açılıp kapanır (`kod`, `` a`b ``, ```` ``` ````).
    r"|(?P<tick>`+)(?!`)[^\n]+?(?<!`)(?P=tick)(?!`)"
    r"|(?:https?|ftp)://\S+"
    r"|www\.\S+"
    r"|[\w.+-]+@[\w-]+\.[\w.-]+",
    re.DOTALL | re.MULTILINE,
)


@dataclass
class FixResult:
    text: str
    applied: list[Issue]
    passes: int

    @property
    def changed(self) -> bool:
        return bool(self.applied)


class Checker:
    """Bir kural kümesini metne uygular.

    >>> from turkce_imla import build_checker
    >>> build_checker().fix("Herkez geldi ,ama birşey demedi.").text
    'Herkes geldi, ama bir şey demedi.'
    """

    def __init__(self, rules: Sequence[Rule], *, min_severity: Severity = Severity.INFO) -> None:
        self.rules = list(rules)
        self.min_severity = min_severity

    # --------------------------------------------------------------- denetim
    def check(self, text: str) -> list[Issue]:
        """Metindeki sorunları satır/sütun bilgisiyle, sıralı döndürür.

        Çakışan sorunlardan yalnızca biri tutulur (önce başlayan; eşitse daha
        uzun olan), böylece rapor ile ``fix`` çıktısı her zaman tutarlıdır.
        """
        text = normalize(text)
        protected = [(m.start(), m.end()) for m in PROTECTED_RE.finditer(text)]
        candidates: list[Issue] = []
        for rule in self.rules:
            for issue in rule.check(text):
                if issue.severity.rank < self.min_severity.rank:
                    continue
                if _overlaps_any(issue, protected):
                    continue
                candidates.append(issue)
        selected = _remove_overlaps(candidates)
        return _annotate_positions(text, selected)

    # ------------------------------------------------------------- düzeltme
    def fix(self, text: str, *, max_passes: int = 5) -> FixResult:
        """Düzeltilebilir tüm sorunları uygular.

        Bir düzeltme yeni bir sorunu ortaya çıkarabileceği için (ör. önce boşluk
        silinir, sonra kelime eşleşir) metin değişmeyene kadar birkaç tur döner.
        """
        current = normalize(text)
        applied: list[Issue] = []
        passes = 0
        for passes in range(1, max_passes + 1):
            fixable = [i for i in self.check(current) if i.auto_fixable]
            if not fixable:
                break
            new_text = apply_fixes(current, fixable)
            if new_text == current:
                break
            applied.extend(fixable)
            current = new_text
        return FixResult(text=current, applied=applied, passes=passes)


def apply_fixes(text: str, issues: Iterable[Issue]) -> str:
    """Çakışmayan sorunların ilk önerisini uygular."""
    out: list[str] = []
    pos = 0
    for issue in sorted(issues, key=lambda i: (i.start, i.end)):
        if issue.start < pos or not issue.replacements:
            continue
        out.append(text[pos : issue.start])
        out.append(issue.replacements[0])
        pos = issue.end
    out.append(text[pos:])
    return "".join(out)


def build_checker(
    rule_paths: Iterable[str | Path] = (),
    *,
    builtin: bool = True,
    disable: Iterable[str] = (),
    enable: Iterable[str] = (),
    min_severity: Severity | str = Severity.INFO,
) -> Checker:
    """Yerleşik ve kullanıcı kurallarından bir ``Checker`` oluşturur.

    ``disable``/``enable`` öğeleri kural kimliği (``YAZIM``) ya da kategori
    (``noktalama``) olabilir; büyük/küçük harf duyarsızdır.
    """
    rules = all_rules(rule_paths, builtin=builtin)
    return Checker(select_rules(rules, disable=disable, enable=enable), min_severity=Severity.parse(min_severity))


def select_rules(rules: Iterable[Rule], *, disable: Iterable[str] = (), enable: Iterable[str] = ()) -> list[Rule]:
    """``--disable`` / ``--enable`` seçimlerine göre etkin kuralları döndürür."""
    disabled = {_key(x) for x in _split(disable)}
    enabled = {_key(x) for x in _split(enable)}

    def active(rule: Rule) -> bool:
        keys = {_key(rule.id), _key(rule.category)}
        if keys & disabled:
            return False
        return rule.enabled_by_default or bool(keys & enabled)

    return [r for r in rules if active(r)]


def all_rules(rule_paths: Iterable[str | Path] = (), *, builtin: bool = True) -> list[Rule]:
    """Etkin/devre dışı ayrımı yapmadan tüm kuralları döndürür (listeleme için)."""
    from .loader import load_builtin_rules, load_rule_path

    from .rules.dictionary_rule import DictionaryRule

    rules: list[Rule] = []
    if builtin:
        rules.extend(load_builtin_rules())
        rules.extend(punctuation_rules())
    for path in rule_paths:
        rules.extend(load_rule_path(path))
    if builtin:
        # En sonda: aynı kelimeyi yakalayan kesin kurallar (ör. herkez → herkes) öncelikli olsun.
        rules.append(DictionaryRule())
    return rules


# ----------------------------------------------------------------- yardımcılar
def _split(values: Iterable[str]) -> list[str]:
    return [part.strip() for v in values for part in str(v).split(",") if part.strip()]


def _key(value: str) -> str:
    return tr_lower(value).replace("-", "_")


def _overlaps_any(issue: Issue, spans: list[tuple[int, int]]) -> bool:
    return any(issue.start < end and start < issue.end for start, end in spans)


def _remove_overlaps(issues: list[Issue]) -> list[Issue]:
    ordered = sorted(issues, key=lambda i: (i.start, -(i.end - i.start), -i.severity.rank))
    result: list[Issue] = []
    last_end = -1
    for issue in ordered:
        if issue.start >= last_end:
            result.append(issue)
            last_end = issue.end
    return result


def _annotate_positions(text: str, issues: list[Issue]) -> list[Issue]:
    line_starts = [0] + [m.end() for m in re.finditer("\n", text)]
    out = []
    for issue in issues:
        line_idx = bisect.bisect_right(line_starts, issue.start) - 1
        out.append(replace(issue, line=line_idx + 1, column=issue.start - line_starts[line_idx] + 1))
    return out
