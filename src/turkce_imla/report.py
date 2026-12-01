"""Sorunları insan okunur (renkli) metin veya JSON olarak biçimlendirir."""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from typing import Iterable, Sequence

from .models import Issue, Severity

_SEVERITY_COLOR = {Severity.ERROR: "31", Severity.WARNING: "33", Severity.INFO: "36"}
_MAX_CONTEXT = 100


class Colors:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def wrap(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def bold(self, text: str) -> str:
        return self.wrap(text, "1")

    def dim(self, text: str) -> str:
        return self.wrap(text, "2")

    def green(self, text: str) -> str:
        return self.wrap(text, "32")

    def severity(self, sev: Severity, text: str | None = None) -> str:
        return self.wrap(text if text is not None else sev.value, _SEVERITY_COLOR[sev])


def color_supported(stream=None, force_off: bool = False) -> bool:
    stream = stream or sys.stdout
    if force_off or os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()


def format_issue(issue: Issue, source: str, text: str, colors: Colors, *, context: bool = True) -> str:
    loc = colors.bold(f"{source}:{issue.line}:{issue.column}:")
    head = f"{loc} {colors.severity(issue.severity)} {colors.dim('[' + issue.rule_id + ']')} {issue.message}"
    if not context:
        return head
    return head + "\n" + _context(issue, text, colors)


def _context(issue: Issue, text: str, colors: Colors) -> str:
    line_start = issue.start - (issue.column - 1)
    line_end = text.find("\n", line_start)
    line = text[line_start : line_end if line_end != -1 else len(text)].rstrip("\r")
    col = issue.column - 1
    width = max(1, min(issue.end - issue.start, len(line) - col))

    # Çok uzun satırlarda yalnızca sorunun çevresini göster.
    offset, prefix, suffix = 0, "", ""
    if len(line) > _MAX_CONTEXT:
        offset = max(0, col - _MAX_CONTEXT // 2)
        end = min(len(line), offset + _MAX_CONTEXT)
        prefix = "…" if offset > 0 else ""
        suffix = "…" if end < len(line) else ""
        line = line[offset:end]
        width = min(width, len(line) - (col - offset))
    pad = "".join("\t" if ch == "\t" else " " for ch in line[: col - offset])
    marker = colors.severity(issue.severity, "^" * max(1, width))
    return f"    {prefix}{line}{suffix}\n    {' ' * len(prefix)}{pad}{marker}"


def format_summary(issues: Sequence[Issue], colors: Colors, files: int = 1) -> str:
    if not issues:
        return colors.green("Sorun bulunamadı.")
    counts = Counter(i.severity for i in issues)
    parts = [
        colors.severity(sev, f"{counts[sev]} {sev.value}")
        for sev in (Severity.ERROR, Severity.WARNING, Severity.INFO)
        if counts[sev]
    ]
    where = f" ({files} kaynakta)" if files > 1 else ""
    fixable = sum(1 for i in issues if i.auto_fixable)
    suggested = sum(1 for i in issues if i.fixable and not i.auto_fix)
    text = f"{len(issues)} sorun bulundu{where}: {', '.join(parts)}. {fixable} tanesi --fix ile otomatik düzeltilebilir."
    if suggested:
        text += f" {suggested} tanesi için sözlük önerisi var (otomatik uygulanmaz)."
    return text


def issues_to_json(results: Iterable[tuple[str, Sequence[Issue]]]) -> str:
    payload = [
        {"source": source, **issue.to_dict()}
        for source, issues in results
        for issue in issues
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)
