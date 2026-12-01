"""Checker: konum hesaplama, çakışma çözümü, filtreleme, düzeltme."""

from turkce_imla import Severity, build_checker
from turkce_imla.checker import apply_fixes


def test_line_and_column(checker):
    text = "Birinci satır.\nİkinci satırda herkez var."
    (issue,) = checker.check(text)
    assert (issue.line, issue.column) == (2, 16)
    assert issue.original == "herkez"
    assert text[issue.start : issue.end] == "herkez"


def test_line_and_column_with_crlf(checker):
    text = "Birinci satır.\r\nİkinci satırda herkez var.\r\n"
    (issue,) = checker.check(text)
    assert (issue.line, issue.column) == (2, 16)


def test_fix_preserves_crlf(fix):
    assert fix("herkez\r\nyanlız\r\n") == "herkes\r\nyalnız\r\n"


def test_fix_is_idempotent(checker):
    text = "Herkez geldi ,ama birşey demedi.Sonra hiç  bir şey olmadı."
    once = checker.fix(text).text
    assert once == "Herkes geldi, ama bir şey demedi. Sonra hiçbir şey olmadı."
    assert checker.fix(once).text == once
    assert checker.check(once) == []


def test_overlapping_issues_are_resolved(checker):
    # "hiç  bir" hem ifade kuralına hem çoklu boşluk kuralına takılır; tek sorun raporlanmalı.
    issues = checker.check("hiç  bir")
    assert [i.rule_id for i in issues] == ["BITISIK_AYRI"]


def test_issues_are_sorted(checker):
    issues = checker.check("yanlız  herkez , birşey")
    starts = [i.start for i in issues]
    assert starts == sorted(starts)


def test_disable_by_id_and_category():
    assert build_checker(disable=["YAZIM"]).check("herkez") == []
    assert build_checker(disable=["noktalama"]).check("a ,b") == []
    assert build_checker(disable=["yazım,noktalama"]).check("herkez ,b") == []


def test_min_severity_filters_warnings():
    c = build_checker(min_severity=Severity.ERROR)
    assert c.check("yada") == []
    assert c.check("herkez") != []


def test_no_builtin_gives_empty_checker():
    assert build_checker(builtin=False).check("herkez yanlız") == []


def test_unicode_normalization(checker):
    # "I" + birleşik nokta (U+0307) = "İ"; normalleştirmeden sonra eşleşmeli.
    assert checker.fix("HERKEZ İSTER").text == "HERKES İSTER"


def test_apply_fixes_skips_overlaps():
    from turkce_imla.models import Issue

    a = Issue(0, 3, "A", "", "abc", ("X",))
    b = Issue(1, 2, "B", "", "b", ("Y",))
    assert apply_fixes("abcdef", [a, b]) == "Xdef"


def test_issue_to_dict(checker):
    (issue,) = checker.check("herkez")
    data = issue.to_dict()
    assert data["rule_id"] == "YAZIM"
    assert data["severity"] == "hata"
    assert data["replacements"] == ["herkes"]


def test_markdown_fenced_code_is_protected(checker):
    text = "Metin herkez.\n\n```bash\nherkez yanlız\n```\n\nSonra yanlız.\n"
    assert [i.original for i in checker.check(text)] == ["herkez", "yanlız"]
    assert checker.check(text)[1].line == 7


def test_inline_triple_backticks_do_not_open_a_block(checker):
    # README'deki "```` ``` ````" ifadesi kod bloklarının eşleşmesini kaydırıyordu.
    text = "Bloklar (```` ``` ````) korunur.\n\n```\nherkez\n```\nherkez\n"
    issues = checker.check(text)
    assert [(i.original, i.line) for i in issues] == [("herkez", 6)]


def test_unclosed_fence_protects_until_end(checker):
    assert checker.check("```\nherkez yanlız") == []
