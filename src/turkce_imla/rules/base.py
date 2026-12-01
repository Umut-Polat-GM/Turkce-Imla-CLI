"""Tüm kuralların türediği soyut temel sınıf."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from ..models import Issue, Severity


class Rule(ABC):
    """Bir imla/yazım kuralı.

    Yeni bir kural yazmak için bu sınıftan türetip ``check`` metodunu
    uygulamak yeterlidir. ``check`` metni değiştirmez; yalnızca ``Issue``
    nesneleri üretir. Düzeltmelerin uygulanması ``Checker``'ın işidir.
    """

    #: Benzersiz kural kimliği (ör. ``"YAZIM"``). ``--disable`` ile kullanılır.
    id: str = ""
    #: Kural kategorisi (ör. ``"noktalama"``). ``--disable`` ile de kullanılabilir.
    category: str = ""
    #: İnsanlar için kısa açıklama (``--list-rules`` çıktısında görünür).
    description: str = ""
    #: Varsayılan önem derecesi.
    severity: Severity = Severity.ERROR
    #: ``False`` ise kural yalnızca ``--enable`` ile açılır.
    enabled_by_default: bool = True

    @abstractmethod
    def check(self, text: str) -> Iterable[Issue]:
        """Metindeki sorunları üretir (NFC normalleştirilmiş metin alır)."""

    def __repr__(self) -> str:  # pragma: no cover - hata ayıklama kolaylığı
        return f"<{type(self).__name__} id={self.id!r}>"
