"""Kısayol akışı: sahte klavye/pano ile platformdan bağımsız testler."""

import pytest

from turkce_imla.hotkey import HotkeyError, Timing, fix_selection, parse_hotkey

FAST = Timing(release_timeout=0.2, copy_timeout=0.1, paste_settle=0, poll=0.001)


class FakeIO:
    """Bir uygulamayı taklit eder: seçili metin, pano ve gönderilen tuşlar."""

    def __init__(self, selection="", clipboard="eski pano", held_for=0):
        self.selection = selection
        self.clipboard = clipboard
        self.seq = 0
        self.held_for = held_for  # kaç sorgu boyunca tuşlar basılı kalsın
        self.document_paste = None
        self.events = []

    def keys_down(self, vks):
        if self.held_for:
            self.held_for -= 1
            return True
        return False

    def clipboard_sequence(self):
        return self.seq

    def get_text(self):
        return self.clipboard

    def set_text(self, text):
        self.clipboard = text
        self.seq += 1

    def send_copy(self):
        self.events.append("copy")
        if self.selection:  # seçim yoksa uygulamalar panoyu değiştirmez
            self.set_text(self.selection)

    def send_paste(self):
        self.events.append("paste")
        self.document_paste = self.clipboard


HK = parse_hotkey("ctrl+shift+y")


def test_fixes_selection_and_restores_clipboard(checker):
    io = FakeIO(selection="Herkez birşey biliyor.")
    assert fix_selection(checker, io, HK, FAST) == "düzeltildi"
    assert io.document_paste == "Herkes bir şey biliyor."
    assert io.clipboard == "eski pano"
    assert io.events == ["copy", "paste"]


def test_no_changes_means_no_paste(checker):
    io = FakeIO(selection="Her şey yolunda.")
    assert fix_selection(checker, io, HK, FAST) == "değişiklik-yok"
    assert "paste" not in io.events  # biçimlendirme bozulmasın diye yapıştırılmaz
    assert io.clipboard == "eski pano"


def test_nothing_selected(checker):
    io = FakeIO(selection="")
    assert fix_selection(checker, io, HK, FAST) == "seçim-yok"
    assert io.events == ["copy"]
    assert io.clipboard == "eski pano"


def test_waits_for_key_release(checker):
    io = FakeIO(selection="yanlız", held_for=5)
    assert fix_selection(checker, io, HK, FAST) == "düzeltildi"
    assert io.document_paste == "yalnız"


def test_gives_up_if_keys_stay_down(checker):
    io = FakeIO(selection="yanlız", held_for=10**9)
    assert fix_selection(checker, io, HK, FAST) == "tuşlar-bırakılmadı"
    assert io.events == []


def test_non_text_clipboard_is_left_alone(checker):
    io = FakeIO(selection="herkez", clipboard=None)  # ör. panoda resim vardı
    assert fix_selection(checker, io, HK, FAST) == "düzeltildi"
    assert io.document_paste == "herkes"


def test_preserves_word_paragraph_newline(checker):
    io = FakeIO(selection="orjinal klavuz\r\n")
    fix_selection(checker, io, HK, FAST)
    assert io.document_paste == "orijinal kılavuz\r\n"


@pytest.mark.parametrize(
    "spec, text, vk",
    [("ctrl+shift+y", "Ctrl+Shift+Y", 0x59), ("Ctrl + Alt + F9", "Ctrl+Alt+F9", 0x78), ("win+shift+1", "Shift+Win+1", 0x31)],
)
def test_parse_hotkey(spec, text, vk):
    hk = parse_hotkey(spec)
    assert str(hk) == text and hk.vk == vk


@pytest.mark.parametrize("spec", ["y", "ctrl+shift", "ctrl+a+b", "ctrl+ş", "ctrl+f30"])
def test_parse_hotkey_errors(spec):
    with pytest.raises(HotkeyError):
        parse_hotkey(spec)
