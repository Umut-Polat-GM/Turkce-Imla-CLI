"""Harici kural dosyalarının (JSON / YAML / TXT) yüklenmesi."""

import json

import pytest

from turkce_imla import build_checker
from turkce_imla.loader import RuleFileError, load_builtin_rules, load_rule_path


def test_builtin_rules_load():
    ids = {r.id for r in load_builtin_rules()}
    assert {"YAZIM", "BITISIK_AYRI"} <= ids


def test_json_rule_file(tmp_path):
    path = tmp_path / "ozel.json"
    path.write_text(
        json.dumps(
            {
                "id": "OZEL",
                "category": "kurum",
                "entries": [
                    {"wrong": "e-mail", "correct": "e-posta"},
                    {"wrong": "toplantıyı iptal etmek", "correct": "toplantıyı ertelemek", "severity": "uyarı"},
                    {"wrong": "sörvis*", "correct": "servis"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    c = build_checker([path], builtin=False)
    assert c.fix("Sörvisi çağır").text == "Servisi çağır"
    assert c.fix("E-mail adresi").text == "E-posta adresi"  # tire içeren girdi
    assert c.check("Toplantıyı iptal etmek")[0].severity.value == "uyarı"


def test_json_dict_shorthand(tmp_path):
    path = tmp_path / "kisa.json"
    path.write_text('{"entries": {"vs": "vb."}}', encoding="utf-8")
    (rule,) = load_rule_path(path)
    assert rule.id == "KISA"
    assert build_checker([path], builtin=False).fix("elma vs").text == "elma vb."


def test_txt_rule_file(tmp_path):
    path = tmp_path / "terimler.txt"
    path.write_text(
        "# Kurum içi terimler\n"
        "\n"
        "laptop => dizüstü bilgisayar   # yorum\n"
        "mouse* => fare\n"
        "pc => bilgisayar | kişisel bilgisayar\n",
        encoding="utf-8",
    )
    c = build_checker([path], builtin=False)
    assert c.fix("Laptop ve mouse aldım").text == "Dizüstü bilgisayar ve fare aldım"
    (issue,) = c.check("pc")
    assert issue.replacements == ("bilgisayar", "kişisel bilgisayar")


def test_txt_file_with_bom_and_crlf(tmp_path):
    path = tmp_path / "bom.txt"
    path.write_bytes("﻿çalısma => çalışma\r\n".encode("utf-8"))
    assert build_checker([path], builtin=False).fix("çalısma").text == "çalışma"


def test_rule_directory(tmp_path):
    (tmp_path / "a.txt").write_text("aaa => bbb\n", encoding="utf-8")
    (tmp_path / "b.json").write_text('{"entries": {"ccc": "ddd"}}', encoding="utf-8")
    (tmp_path / "notlar.md").write_text("yok sayılır", encoding="utf-8")
    assert len(load_rule_path(tmp_path)) == 2


def test_yaml_rule_file(tmp_path):
    pytest.importorskip("yaml")
    path = tmp_path / "ozel.yaml"
    path.write_text("id: YML\nentries:\n  - wrong: yalnış\n    correct: yanlış\n", encoding="utf-8")
    assert build_checker([path], builtin=False).fix("yalnış").text == "yanlış"


@pytest.mark.parametrize(
    "content, message",
    [
        ("{bozuk", "geçersiz JSON"),
        ('{"id": "X"}', "'entries' alanı eksik"),
        ('{"entries": [{"wrong": "a"}]}', "'correct'"),
        ('{"entries": [{"wrong": "a", "correct": "b", "yanlis_alan": 1}]}', "bilinmeyen alan"),
        ('{"entries": [{"wrong": "a", "correct": "b", "severity": "kritik"}]}', "geçersiz önem"),
        ('{"entries": {"Herkes": "herkes"}}', "aynı olamaz"),
    ],
)
def test_invalid_json_files(tmp_path, content, message):
    path = tmp_path / "hatali.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(RuleFileError, match=message):
        load_rule_path(path)


def test_invalid_txt_line(tmp_path):
    path = tmp_path / "hatali.txt"
    path.write_text("doğru satır => evet\nbu satır hatalı\n", encoding="utf-8")
    with pytest.raises(RuleFileError, match="satır 2"):
        load_rule_path(path)


def test_missing_file():
    with pytest.raises(RuleFileError, match="bulunamadı"):
        load_rule_path("olmayan-dosya.json")
