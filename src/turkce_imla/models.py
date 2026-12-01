"""Temel veri modelleri: önem derecesi ve tespit edilen sorun (Issue)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum


class Severity(str, Enum):
    """Bir sorunun önem derecesi."""

    INFO = "bilgi"
    WARNING = "uyarı"
    ERROR = "hata"

    @property
    def rank(self) -> int:
        return _RANK[self]

    @classmethod
    def parse(cls, value: "str | Severity | None", default: "Severity | None" = None) -> "Severity":
        """``"error"``, ``"hata"``, ``"warning"``, ``"uyarı"`` vb. değerleri çözer."""
        if value is None:
            if default is None:
                raise ValueError("önem derecesi belirtilmedi")
            return default
        if isinstance(value, Severity):
            return value
        key = str(value).strip().lower()
        try:
            return _ALIASES[key]
        except KeyError:
            raise ValueError(
                f"geçersiz önem derecesi: {value!r} "
                "(geçerli: hata/error, uyarı/warning, bilgi/info)"
            ) from None


_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.ERROR: 2}
_ALIASES = {
    "error": Severity.ERROR,
    "hata": Severity.ERROR,
    "warning": Severity.WARNING,
    "warn": Severity.WARNING,
    "uyarı": Severity.WARNING,
    "uyari": Severity.WARNING,
    "info": Severity.INFO,
    "bilgi": Severity.INFO,
}


@dataclass(frozen=True)
class Issue:
    """Metinde tespit edilen tek bir sorun.

    ``start``/``end`` metin içindeki karakter (code point) ofsetleridir;
    ``line``/``column`` 1 tabanlıdır ve ``Checker`` tarafından doldurulur.
    """

    start: int
    end: int
    rule_id: str
    message: str
    original: str
    replacements: tuple[str, ...] = ()
    severity: Severity = Severity.ERROR
    category: str = ""
    line: int = 0
    column: int = 0
    extra: dict = field(default_factory=dict, compare=False, hash=False)
    #: ``False`` ise öneri yalnızca kullanıcıya sunulur; ``--fix`` / kısayol uygulamaz
    #: (ör. sözlükten gelen, kesin olmayan öneriler).
    auto_fix: bool = True

    @property
    def fixable(self) -> bool:
        return bool(self.replacements)

    @property
    def auto_fixable(self) -> bool:
        return self.fixable and self.auto_fix

    def to_dict(self) -> dict:
        data = asdict(self)
        data["severity"] = self.severity.value
        data["replacements"] = list(self.replacements)
        if not data["extra"]:
            del data["extra"]
        return data
