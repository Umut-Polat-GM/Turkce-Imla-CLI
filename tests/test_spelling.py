"""Yazım (YAZIM) ve bitişik/ayrı yazım (BITISIK_AYRI) kuralları."""

import pytest


@pytest.mark.parametrize(
    "wrong, right",
    [
        ("herkez", "herkes"),
        ("yanlız", "yalnız"),
        ("yalnış", "yanlış"),
        ("şarz", "şarj"),
        ("orjinal", "orijinal"),
        ("klavuz", "kılavuz"),
        ("malesef", "maalesef"),
        ("yanlızca", "yalnızca"),
        ("antreman", "antrenman"),
    ],
)
def test_common_misspellings(fix, wrong, right):
    assert fix(wrong) == right


@pytest.mark.parametrize(
    "wrong, right",
    [
        ("herkeze", "herkese"),
        ("herkezin", "herkesin"),
        ("şarzı", "şarjı"),
        ("klavuzu", "kılavuzu"),
        ("orjinalliği", "orijinalliği"),
        ("yalnışlık", "yanlışlık"),
    ],
)
def test_stem_entries_keep_suffix(fix, wrong, right):
    assert fix(wrong) == right


@pytest.mark.parametrize(
    "wrong, right",
    [("Herkez", "Herkes"), ("HERKEZ", "HERKES"), ("Yanlız", "Yalnız"), ("YANLIZ", "YALNIZ"), ("İnsan herkez", "İnsan herkes")],
)
def test_case_is_preserved(fix, wrong, right):
    assert fix(wrong) == right


@pytest.mark.parametrize(
    "wrong, right",
    [
        ("birşey", "bir şey"),
        ("Birşey", "Bir şey"),
        ("birşeyler", "bir şeyler"),
        ("herşey", "her şey"),
        ("hiçbirşey", "hiçbir şey"),
        ("hergün", "her gün"),
        ("hiç bir şey", "hiçbir şey"),
        ("Hiç bir zaman", "Hiçbir zaman"),
        ("hiç biri", "hiçbiri"),
        ("bir kaç", "birkaç"),
        ("her hangi bir", "herhangi bir"),
        ("yada", "ya da"),
        ("tabi ki", "tabii ki"),
        ("pekçok", "pek çok"),
    ],
)
def test_compound_rules(fix, wrong, right):
    assert fix(wrong) == right


@pytest.mark.parametrize(
    "correct",
    [
        "herkes",
        "yalnız",
        "yanlış",
        "bir şey",
        "hiçbir şey",
        "her gün",
        "ya da",
        "her kesimden insan",
        "hiç birlikte olmadık",
        "bir kaçış yolu",
        "kılavuz",
        "orijinal",
    ],
)
def test_correct_text_has_no_issues(checker, correct):
    assert checker.check(correct) == []


def test_phrase_across_line_break(fix):
    assert fix("hiç\nbir şey") == "hiçbir şey"


def test_word_inside_other_word_is_not_matched(checker):
    # "yada" kuralı "Ayada" gibi kelimelerin içinde tetiklenmemeli.
    assert checker.check("Ayada yürüdü.") == []


def test_ambiguous_entries_are_warnings(checker):
    (issue,) = checker.check("yada")
    assert issue.severity.value == "uyarı"
    assert "ayrı bir isimdir" in issue.message


# --- Kök eşleşmesinde ek doğrulama (hata: "yanlızz" → "yalnızz" öneriliyordu) ---
@pytest.mark.parametrize(
    "wrong, right",
    [
        ("yanlızz", "yalnız"),
        ("YANLIZZZ", "YALNIZ"),
        ("herkezz", "herkes"),
        ("şarzzz", "şarj"),
        ("birşeyy", "bir şey"),
    ],
)
def test_repeated_last_letter_typo_gives_clean_suggestion(checker, wrong, right):
    (issue,) = checker.check(wrong)
    assert issue.replacements == (right,)


@pytest.mark.parametrize("word", ["yanlızq", "herkezxyz", "şarzpt"])
def test_stem_with_non_suffix_tail_is_not_matched(checker, word):
    # Kökten sonra gelen kısım Türkçe bir ek değilse yanlış öneri üretme.
    assert all(i.original != word for i in checker.check(word))


def test_every_stem_entry_handles_doubled_last_letter():
    from turkce_imla.loader import load_builtin_rules

    checker_ = __import__("turkce_imla").build_checker()
    for rule in load_builtin_rules():
        for entry in rule.entries:
            if not entry.stem or entry.is_phrase:
                continue
            typo = entry.wrong + entry.wrong[-1]
            issues = [i for i in checker_.check(typo) if i.rule_id == rule.id]
            assert issues and issues[0].replacements[0] == entry.corrections[0], typo


def test_suggestion_never_equals_original(checker):
    from turkce_imla.loader import load_builtin_rules
    from turkce_imla.turkish import tr_lower

    for rule in load_builtin_rules():
        for entry in rule.entries:
            for variant in (entry.wrong, entry.wrong + entry.wrong[-1]):
                for issue in checker.check(variant):
                    assert all(tr_lower(r) != tr_lower(issue.original) for r in issue.replacements), variant


def test_note_is_carried_in_issue_extra(checker):
    (issue,) = checker.check("yada")
    assert "ayrı bir isimdir" in issue.extra["note"]
