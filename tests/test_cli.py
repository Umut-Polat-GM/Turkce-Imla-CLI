"""Komut satırı arayüzü uçtan uca testleri."""

import io
import json
import subprocess
import sys

import pytest

from turkce_imla.cli import main


class FakeStdin(io.TextIOWrapper):
    def isatty(self):
        return False


def set_stdin(monkeypatch, text: str):
    monkeypatch.setattr(sys, "stdin", FakeStdin(io.BytesIO(text.encode("utf-8")), encoding="utf-8"))


def test_check_text_reports_issues(capsys):
    code = main(["--text", "Herkez yanlız geldi.", "--no-color"])
    out = capsys.readouterr().out
    assert code == 1
    assert '<metin>:1:1: hata [YAZIM] "Herkez" yerine "Herkes" yazılmalı.' in out
    assert "<metin>:1:8:" in out
    assert "2 sorun bulundu" in out


def test_clean_text_exits_zero(capsys):
    assert main(["--text", "Her şey yolunda.", "--no-color"]) == 0
    assert "Sorun bulunamadı" in capsys.readouterr().out


def test_fix_text_to_stdout(capsysbinary):
    assert main(["--text", "birşey olmaz", "--fix"]) == 0
    assert capsysbinary.readouterr().out.decode("utf-8") == "bir şey olmaz"


def test_stdin_input(monkeypatch, capsysbinary):
    set_stdin(monkeypatch, "hiç bir zaman\n")
    assert main(["--fix"]) == 0
    assert capsysbinary.readouterr().out.decode("utf-8") == "hiçbir zaman\n"


def test_stdin_dash(monkeypatch, capsys):
    set_stdin(monkeypatch, "herkez")
    assert main(["-", "--no-color"]) == 1
    assert "<stdin>:1:1:" in capsys.readouterr().out


def test_json_output(capsys):
    main(["--text", "satır bir\nherkez", "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data[0]["line"] == 2 and data[0]["column"] == 1
    assert data[0]["replacements"] == ["herkes"]
    assert data[0]["source"] == "<metin>"


def test_file_check_and_output(tmp_path, capsys):
    src = tmp_path / "girdi.txt"
    dst = tmp_path / "çıktı.txt"
    src.write_text("Orjinal klavuzu okudum.\n", encoding="utf-8")
    assert main([str(src), "--no-color"]) == 1
    assert f"{src}:1:1:" in capsys.readouterr().out
    assert main([str(src), "-o", str(dst)]) == 0
    assert dst.read_text(encoding="utf-8") == "Orijinal kılavuzu okudum.\n"
    assert src.read_text(encoding="utf-8") == "Orjinal klavuzu okudum.\n"  # girdi değişmemeli


def test_in_place_preserves_bom_and_crlf(tmp_path):
    path = tmp_path / "belge.txt"
    path.write_bytes(b"\xef\xbb\xbf" + "herkez\r\nyanlız\r\n".encode("utf-8"))
    assert main(["--in-place", "-q", "--file", str(path)]) == 0
    assert path.read_bytes() == b"\xef\xbb\xbf" + "herkes\r\nyalnız\r\n".encode("utf-8")


def test_cp1254_file_is_read(tmp_path, capsys):
    path = tmp_path / "eski.txt"
    path.write_bytes("herkez şarzı".encode("cp1254"))
    assert main([str(path), "--no-color", "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert [d["original"] for d in data] == ["herkez", "şarzı"]


def test_diff_mode(tmp_path, capsysbinary):
    path = tmp_path / "a.txt"
    path.write_text("birşey\n", encoding="utf-8")
    assert main([str(path), "--diff"]) == 0
    out = capsysbinary.readouterr().out.decode("utf-8")
    assert "-birşey" in out and "+bir şey" in out
    assert path.read_text(encoding="utf-8") == "birşey\n"


def test_custom_rules_and_disable(tmp_path, capsysbinary):
    rules = tmp_path / "ozel.txt"
    rules.write_text("laptop => dizüstü bilgisayar\n", encoding="utf-8")
    main(["--rules", str(rules), "--disable", "YAZIM", "--text", "herkez laptop", "--fix"])
    assert capsysbinary.readouterr().out.decode("utf-8") == "herkez dizüstü bilgisayar"


def test_bad_rule_file(tmp_path, capsys):
    rules = tmp_path / "bozuk.json"
    rules.write_text("{", encoding="utf-8")
    assert main(["--rules", str(rules), "--text", "x"]) == 2
    assert "kural dosyası hatası" in capsys.readouterr().err


def test_missing_input_file(capsys):
    assert main(["olmayan-dosya.txt"]) == 2


def test_output_with_multiple_sources_is_error(tmp_path):
    with pytest.raises(SystemExit) as exc:
        main(["--text", "a", "--text", "b", "-o", str(tmp_path / "x")])
    assert exc.value.code == 2


def test_list_rules(capsys):
    assert main(["--list-rules", "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "YAZIM" in out and "açık" in out
    assert "SATIR_SONU_BOSLUK" in out and "kapalı" in out


def test_interactive_mode(monkeypatch, capsys):
    lines = iter(["herkez geldi", "sorun yok", ":q"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(lines))
    assert main(["--interactive", "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "→ herkes geldi" in out
    assert "Sorun yok" in out


def test_clipboard_mode(monkeypatch, capsys):
    store = {"text": "Herkez birşey biliyor."}
    monkeypatch.setattr("turkce_imla.clipboard.get_text", lambda: store["text"])
    monkeypatch.setattr("turkce_imla.clipboard.set_text", lambda t: store.update(text=t))
    assert main(["--clipboard", "--no-color"]) == 0
    assert store["text"] == "Herkes bir şey biliyor."
    assert "2 düzeltme" in capsys.readouterr().err


def test_module_entry_point_utf8():
    """Gerçek bir alt süreçte UTF-8 çıktısının bozulmadığını doğrular."""
    proc = subprocess.run(
        [sys.executable, "-m", "turkce_imla", "--fix", "--text", "IŞIK herkeze yanlız"],
        capture_output=True,
        env={**__import__("os").environ, "PYTHONPATH": "src"},
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert proc.stdout.decode("utf-8") == "IŞIK herkese yalnız"
