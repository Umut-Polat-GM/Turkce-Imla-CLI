"""Kural dosyalarını (JSON / YAML / TXT) okuyup ``ReplacementRule`` üretir.

JSON / YAML biçimi::

    {
      "id": "YAZIM",                     # zorunlu değil; yoksa dosya adından türetilir
      "category": "yazım",
      "description": "Sık yapılan yazım yanlışları",
      "severity": "hata",                # hata | uyarı | bilgi (ya da error/warning/info)
      "enabled": true,
      "entries": [
        {"wrong": "herkez", "correct": "herkes", "stem": true},
        {"wrong": "yada", "correct": "ya da", "severity": "uyarı", "note": "..."},
        {"wrong": "hiç bir", "correct": ["hiçbir"]}
      ]
    }

``entries`` kısaca bir sözlük de olabilir: ``{"herkez": "herkes"}``.

TXT biçimi (her satır bir girdi; ``#`` sonrası yorum)::

    herkez* => herkes        # '*' : kök eşleşmesi, ekler korunur
    hiç bir => hiçbir
    yada => ya da | ya da    # '|' : birden çok öneri
"""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path
from typing import Any, Iterable

from .io_utils import decode_bytes
from .models import Severity
from .rules.replacement import Entry, ReplacementRule

SUPPORTED_SUFFIXES = (".json", ".yaml", ".yml", ".txt")


class RuleFileError(Exception):
    """Kural dosyası okunamadığında veya geçersiz olduğunda fırlatılır."""


# ---------------------------------------------------------------- public API
def builtin_rule_files() -> list[tuple[str, bytes]]:
    """Paketle gelen veri dosyalarını ``(ad, içerik)`` olarak döndürür."""
    data_dir = resources.files("turkce_imla") / "data"
    files = [
        item
        for item in data_dir.iterdir()
        if item.is_file() and item.name.lower().endswith(SUPPORTED_SUFFIXES)
    ]
    return [(f.name, f.read_bytes()) for f in sorted(files, key=lambda f: f.name)]


def load_builtin_rules() -> list[ReplacementRule]:
    return [parse_rule_bytes(name, data, source=f"<yerleşik>/{name}") for name, data in builtin_rule_files()]


def load_rule_path(path: str | Path) -> list[ReplacementRule]:
    """Bir dosyayı veya bir klasördeki tüm desteklenen dosyaları yükler."""
    p = Path(path)
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in SUPPORTED_SUFFIXES)
        return [rule for f in files for rule in load_rule_path(f)]
    if not p.exists():
        raise RuleFileError(f"{p}: dosya bulunamadı")
    if p.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise RuleFileError(f"{p}: desteklenmeyen uzantı (desteklenenler: {', '.join(SUPPORTED_SUFFIXES)})")
    try:
        data = p.read_bytes()
    except OSError as exc:
        raise RuleFileError(f"{p}: okunamadı ({exc})") from exc
    return [parse_rule_bytes(p.name, data, source=str(p))]


def parse_rule_bytes(name: str, data: bytes, *, source: str = "") -> ReplacementRule:
    source = source or name
    text, _ = decode_bytes(data)
    suffix = Path(name).suffix.lower()
    default_id = _default_id(name)
    try:
        if suffix == ".json":
            try:
                spec = json.loads(text)
            except json.JSONDecodeError as exc:
                raise RuleFileError(f"geçersiz JSON: {exc}") from exc
            return _rule_from_spec(spec, default_id, source)
        if suffix in (".yaml", ".yml"):
            return _rule_from_spec(_load_yaml(text), default_id, source)
        if suffix == ".txt":
            return _rule_from_txt(text, default_id, source)
        raise RuleFileError("desteklenmeyen dosya türü")
    except RuleFileError as exc:
        if str(exc).startswith(source):
            raise
        raise RuleFileError(f"{source}: {exc}") from exc


# ----------------------------------------------------------------- internals
def _default_id(name: str) -> str:
    stem = Path(name).stem
    return re.sub(r"[^0-9A-Za-z]+", "_", stem).strip("_").upper() or "OZEL"


def _load_yaml(text: str) -> Any:
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        raise RuleFileError(
            "YAML desteği için PyYAML gerekli: pip install \"turkce-imla[yaml]\""
        ) from None
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RuleFileError(f"geçersiz YAML: {exc}") from exc


def _parse_severity(value: Any, where: str) -> Severity | None:
    if value is None:
        return None
    try:
        return Severity.parse(value)
    except ValueError as exc:
        raise RuleFileError(f"{where}: {exc}") from None


def _as_corrections(value: Any, where: str) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
        raise RuleFileError(f"{where}: 'correct' boş olmayan bir metin ya da metin listesi olmalı")
    return tuple(v.strip() for v in value)


def _make_entry(wrong: Any, correct: Any, *, stem: bool = False, note: str = "", severity: Any = None, where: str) -> Entry:
    if not isinstance(wrong, str) or not wrong.strip():
        raise RuleFileError(f"{where}: 'wrong' boş olmayan bir metin olmalı")
    wrong = wrong.strip()
    if wrong.endswith("*"):  # TXT/JSON'da "herkez*" kısayolu
        wrong, stem = wrong[:-1].rstrip(), True
    try:
        return Entry(
            wrong=wrong,
            corrections=_as_corrections(correct, where),
            stem=bool(stem),
            note=str(note or ""),
            severity=_parse_severity(severity, where),
        )
    except ValueError as exc:
        raise RuleFileError(f"{where}: {exc}") from None


def _rule_from_spec(spec: Any, default_id: str, source: str) -> ReplacementRule:
    if isinstance(spec, list):
        spec = {"entries": spec}
    if not isinstance(spec, dict):
        raise RuleFileError("kök öğe bir nesne (sözlük) olmalı")
    raw_entries = spec.get("entries")
    if raw_entries is None:
        raise RuleFileError("'entries' alanı eksik")

    entries: list[Entry] = []
    if isinstance(raw_entries, dict):
        for i, (wrong, correct) in enumerate(raw_entries.items(), 1):
            entries.append(_make_entry(wrong, correct, where=f"girdi {i} ({wrong!r})"))
    elif isinstance(raw_entries, list):
        for i, item in enumerate(raw_entries, 1):
            if not isinstance(item, dict):
                raise RuleFileError(f"girdi {i}: nesne olmalı")
            unknown = set(item) - {"wrong", "correct", "stem", "note", "severity"}
            if unknown:
                raise RuleFileError(f"girdi {i}: bilinmeyen alan(lar): {', '.join(sorted(unknown))}")
            entries.append(
                _make_entry(
                    item.get("wrong"),
                    item.get("correct"),
                    stem=item.get("stem", False),
                    note=item.get("note", ""),
                    severity=item.get("severity"),
                    where=f"girdi {i} ({item.get('wrong')!r})",
                )
            )
    else:
        raise RuleFileError("'entries' bir liste ya da sözlük olmalı")

    return ReplacementRule(
        str(spec.get("id") or default_id),
        entries,
        category=str(spec.get("category") or "özel"),
        description=str(spec.get("description") or ""),
        severity=_parse_severity(spec.get("severity"), "dosya") or Severity.ERROR,
        enabled_by_default=bool(spec.get("enabled", True)),
        source=source,
    )


def _rule_from_txt(text: str, default_id: str, source: str) -> ReplacementRule:
    entries: list[Entry] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=>" not in line:
            raise RuleFileError(f"satır {lineno}: 'yanlış => doğru' biçiminde olmalı")
        wrong, correct = (part.strip() for part in line.split("=>", 1))
        corrections = [c.strip() for c in correct.split("|") if c.strip()]
        entries.append(_make_entry(wrong, corrections, where=f"satır {lineno}"))
    return ReplacementRule(
        default_id,
        entries,
        category="özel",
        description=f"{Path(source).name} dosyasından özel kurallar",
        source=source,
    )


def iter_entries(rules: Iterable[ReplacementRule]) -> Iterable[Entry]:
    for rule in rules:
        yield from rule.entries
