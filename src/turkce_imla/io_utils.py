"""Platformdan bağımsız, UTF-8 öncelikli giriş/çıkış yardımcıları.

Temel ilkeler:

* Dosyalar **bayt olarak** okunur ve açıkça çözülür; böylece işletim sisteminin
  varsayılan kodlaması (Windows'ta cp1254/cp1252) devreye girmez.
* Satır sonları (``\\n`` / ``\\r\\n``) ve UTF-8 BOM olduğu gibi korunur.
* UTF-8 çözülemezse sırasıyla sistem kodlaması ve ``cp1254`` (Türkçe Windows)
  denenir; eski dosyalar da okunabilir.
"""

from __future__ import annotations

import codecs
import locale
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

_FALLBACK_ENCODINGS = ("cp1254", "iso-8859-9")


@dataclass
class TextSource:
    """Okunmuş bir metin kaynağı."""

    name: str
    text: str
    path: Path | None = None
    encoding: str = "utf-8"
    bom: bool = False


def setup_stdio() -> None:
    """stdout/stderr'i UTF-8'e ayarlar; Windows'ta ANSI renklerini açar."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):  # pragma: no cover - nadir durumlar
                pass
    if os.name == "nt":
        _enable_windows_ansi()


def _enable_windows_ansi() -> None:  # pragma: no cover - yalnızca Windows
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        for handle_id in (-11, -12):  # STD_OUTPUT_HANDLE, STD_ERROR_HANDLE
            handle = kernel32.GetStdHandle(handle_id)
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # VT processing
    except Exception:
        pass


def decode_bytes(data: bytes, encoding: str | None = None) -> tuple[str, bool]:
    """Baytları metne çevirir. ``(metin, bom_var_mı)`` döndürür."""
    bom = data.startswith(codecs.BOM_UTF8)
    if encoding:
        enc = "utf-8-sig" if encoding.lower().replace("_", "-") in ("utf-8", "utf8") else encoding
        return data.decode(enc), bom
    try:
        return data.decode("utf-8-sig"), bom
    except UnicodeDecodeError:
        pass
    candidates = [locale.getpreferredencoding(False), *_FALLBACK_ENCODINGS]
    for enc in candidates:
        if not enc or enc.lower().replace("-", "") in ("utf8",):
            continue
        try:
            return data.decode(enc), False
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace"), False


def read_text_file(path: str | Path, encoding: str | None = None) -> TextSource:
    p = Path(path)
    data = p.read_bytes()
    text, bom = decode_bytes(data, encoding)
    return TextSource(name=str(path), text=text, path=p, encoding=encoding or "utf-8", bom=bom)


def read_stdin(encoding: str | None = None) -> TextSource:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is not None:
        text, bom = decode_bytes(buffer.read(), encoding)
    else:  # pragma: no cover - stdin bir metin nesnesiyle değiştirilmişse
        text, bom = sys.stdin.read(), False
    return TextSource(name="<stdin>", text=text, bom=bom)


def write_text_file(path: str | Path, text: str, encoding: str = "utf-8", bom: bool = False) -> None:
    """Metni atomik olarak yazar (önce geçici dosya, sonra yeniden adlandırma)."""
    p = Path(path)
    data = text.encode(encoding)
    if bom and encoding.lower().replace("-", "") == "utf8":
        data = codecs.BOM_UTF8 + data
    directory = p.parent if str(p.parent) else Path(".")
    fd, tmp = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        if p.exists():
            try:
                os.chmod(tmp, p.stat().st_mode)
            except OSError:  # pragma: no cover
                pass
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_stdout(text: str) -> None:
    """Metni satır sonlarına dokunmadan UTF-8 olarak stdout'a yazar."""
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        sys.stdout.flush()
        buffer.write(text.encode("utf-8"))
        buffer.flush()
    else:
        sys.stdout.write(text)
