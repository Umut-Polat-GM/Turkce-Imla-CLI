"""Sözlük motoru ve SOZLUK kuralı (küçük test sözlüğüyle)."""

import hashlib
import io
from pathlib import Path

import pytest

from turkce_imla import Checker, build_checker
from turkce_imla import dictionary as D
from turkce_imla.rules.dictionary_rule import DictionaryRule

MINI = Path(__file__).parent / "data" / "mini_sozluk"


@pytest.fixture
def sozluk():
    return D.TurkishDictionary(MINI / "tr_TR.aff", MINI / "tr_TR.dic")


@pytest.fixture
def denetci(sozluk):
    return Checker([DictionaryRule(sozluk)])


@pytest.mark.parametrize(
    "word, ok",
    [
        ("ev", True), ("evler", True), ("evde", True), ("evdi", False),  # ev "di" ekini almaz
        ("geldi", True), ("geliyor", True), ("gelde", False),
        ("kitaplar", True), ("kitapler", False),
        ("Türkçe", True), ("TÜRKÇE", True), ("türkce", False),
        ("yalnızım", True), ("yanlız", False),
    ],
)
def test_lookup(sozluk, word, ok):
    assert sozluk.check(word) is ok


@pytest.mark.parametrize(
    "wrong, expected",
    [
        ("turkce", "türkçe"),  # Türkçe karakter karışıklığı
        ("gelid", "geldi"),  # yer değiştirme
        ("kitp", "kitap"),  # eksik harf
        ("evlerr", "evler"),  # fazla harf
        ("yanlız", "yalnız"),  # yer değiştirme
        ("birsürü", "bir sürü"),  # iki kelimeye ayırma
    ],
)
def test_suggest_top(sozluk, wrong, expected):
    assert sozluk.suggest(wrong)[0] == expected


def test_unsupported_affix_rule_is_rejected(tmp_path):
    (tmp_path / "tr_TR.aff").write_text("SET UTF-8\nFLAG num\nSFX 1 N 1\nSFX 1 a lar [^b]\n", encoding="utf-8")
    (tmp_path / "tr_TR.dic").write_text("1\nev/1\n", encoding="utf-8")
    with pytest.raises(D.DictionaryError, match="desteklenmeyen"):
        D.TurkishDictionary(tmp_path / "tr_TR.aff", tmp_path / "tr_TR.dic")


def test_rule_flags_unknown_words_with_suggestions(denetci):
    (issue,) = denetci.check("bir şey gelid")
    assert issue.rule_id == "SOZLUK" and issue.original == "gelid"
    assert issue.replacements[0] == "geldi"
    assert issue.auto_fix is False


def test_rule_suggestions_follow_case(denetci):
    (issue,) = denetci.check("Turkce")
    assert issue.replacements[0] == "Türkçe"


def test_fix_never_applies_dictionary_suggestions(denetci):
    assert denetci.fix("bir şey gelid").text == "bir şey gelid"


@pytest.mark.parametrize(
    "text",
    [
        "bugün Ahmet geldi",  # cümle ortasında özel ad
        "Ahmet'e kitaplar",  # kesme işaretli özel ad ve eki
        "TDK çok güzel",  # kısaltma
        "bir macOS bir PyInstaller",  # içinde büyük harf olan teknik adlar
        "web bir wifi",  # yabancı kelime (w)
        "ev a ev",  # tek harf
        "covid-19 ev",  # teknik ifade
    ],
)
def test_rule_skips_likely_false_positives(denetci, text):
    assert denetci.check(text) == []


def test_capitalized_word_at_sentence_start_is_checked(denetci):
    assert [i.original for i in denetci.check("Kitp güzel. Gelid")] == ["Kitp", "Gelid"]


def test_user_words(tmp_path, sozluk):
    for name in ("tr_TR.aff", "tr_TR.dic"):
        (tmp_path / name).write_bytes((MINI / name).read_bytes())
    sozluk.add_user_word("Zemberek", tmp_path)
    assert sozluk.check("zemberek")
    reloaded = D.TurkishDictionary.load(tmp_path)
    assert reloaded.check("Zemberek")
    assert (tmp_path / D.USER_WORDS_FILE).read_text(encoding="utf-8") == "zemberek\n"


def test_rule_is_inactive_without_dictionary():
    # conftest sözlüğü olmayan bir klasör ayarlar: kural sessizce hiçbir şey yapmaz.
    assert build_checker().check("tamamen uydurma kelimeler") == []


def test_precise_rule_wins_over_dictionary(sozluk):
    from turkce_imla.checker import all_rules

    rules = [r for r in all_rules() if r.id != "SOZLUK"] + [DictionaryRule(sozluk)]
    (issue,) = Checker(rules).check("herkez")
    assert issue.rule_id == "YAZIM" and issue.auto_fix is True


def test_install_downloads_and_verifies(tmp_path, monkeypatch):
    payloads = {name: (MINI / name).read_bytes() for name in ("tr_TR.aff", "tr_TR.dic", "LICENSE")}
    monkeypatch.setattr(D, "SOURCE_FILES", {n: hashlib.sha256(b).hexdigest() for n, b in payloads.items()})

    def fake_urlopen(req, timeout=0):
        name = req.full_url.rsplit("/", 1)[-1]
        return io.BytesIO(payloads[name])

    monkeypatch.setattr(D.urllib.request, "urlopen", fake_urlopen)
    target = D.install(tmp_path / "sozluk")
    assert D.is_installed(target)
    assert D.TurkishDictionary.load(target).check("evler")


def test_install_rejects_tampered_download(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "SOURCE_FILES", {"tr_TR.aff": "0" * 64})
    monkeypatch.setattr(D.urllib.request, "urlopen", lambda req, timeout=0: io.BytesIO(b"kotu icerik"))
    with pytest.raises(D.DictionaryError, match="doğrulanamadı"):
        D.install(tmp_path)
    assert not (tmp_path / "tr_TR.aff").exists()


def test_abbreviations_with_dot_are_accepted(denetci):
    assert denetci.check("kitaplar vb. bkz. ev") == []
