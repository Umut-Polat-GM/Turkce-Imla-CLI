"""Türkçe İmla Düzenleyici — kural tabanlı Türkçe yazım ve noktalama denetleyicisi.

Kütüphane olarak kullanım::

    from turkce_imla import build_checker

    checker = build_checker()
    for issue in checker.check("Herkez yanlız geldi."):
        print(issue.line, issue.column, issue.message)

    print(checker.fix("birşey olmaz").text)   # "bir şey olmaz"
"""

from .checker import Checker, FixResult, apply_fixes, build_checker
from .models import Issue, Severity

__version__ = "0.1.0"

__all__ = ["Checker", "FixResult", "Issue", "Severity", "apply_fixes", "build_checker", "__version__"]
