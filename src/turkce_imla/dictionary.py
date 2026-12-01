"""Türkçe sözlük: bir kelimenin geçerli olup olmadığını denetler ve öneri üretir.

Veri kaynağı: TDD hunspell-tr (https://github.com/tdd-ai/hunspell-tr, MPL-2.0).
Sözlük ~36 MB olduğu için pakete gömülmez; ``imla --install-dictionary`` ile
kullanıcı veri klasörüne indirilir (sabit sürüm + SHA-256 doğrulaması).

Neden Hunspell motoru kullanılmıyor?
    Bu sözlükteki tüm ek kuralları "köke şu eki ekle" biçimindedir (silme,
    koşul ya da birleşik kelime kuralı yoktur). Bu yüzden Hunspell'in
    davranışını birebir, bağımlılıksız ve çok daha hızlı biçimde uygulamak
    mümkündür: kelimenin her bölünme noktası için "kök sözlükte mi ve bu kök bu
    eki alabiliyor mu?" diye bakılır. Desteklenmeyen bir kural görülürse
    yükleme açık bir hatayla durur.
"""

from __future__ import annotations

import functools
import hashlib
import math
import os
import sys
import threading
import urllib.request
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Iterable

from .turkish import tr_lower

# ----------------------------------------------------------------- kaynak
SOURCE_REPO = "tdd-ai/hunspell-tr"
SOURCE_COMMIT = "7302eca5f3652fe7ae3d3ec06c44697c97342b4e"  # v1.1.1
SOURCE_FILES = {
    "tr_TR.aff": "a04a227b2ee45574000b876a1afa982e3436d49ebb97a7a796ddc5ec0cc8191b",
    "tr_TR.dic": "48e5352c5770956b24f355265aef7649b25bcb4d933c0b254ea8b419c241f4bd",
    "LICENSE": "3f3d9e0024b1921b067d6f7f88deb4a60cbe7a78e76c64e3f1d7fc3b779b9d04",
}
USER_WORDS_FILE = "kullanici-sozlugu.txt"

ALPHABET = "abcçdefgğhıijklmnoöprsştuüvyzâîû"
#: Türkçe karakter yerine ASCII yazıldığında karışan harfler (ve tersi).
ASCII_PAIRS = {"c": "ç", "ç": "c", "g": "ğ", "ğ": "g", "i": "ı", "ı": "i", "o": "ö", "ö": "o",
               "s": "ş", "ş": "s", "u": "ü", "ü": "u"}
#: Türkçe Q klavyede komşu tuşlar (yanlış tuşa basma hataları daha olası).
_ROWS = ["qwertyuıopğü", "asdfghjklşi", "zxcvbnmöç"]
KEY_NEIGHBORS: dict[str, set[str]] = {}
for _r, _row in enumerate(_ROWS):
    for _c, _ch in enumerate(_row):
        near = set()
        for dr in (-1, 0, 1):
            rr = _r + dr
            if 0 <= rr < len(_ROWS):
                for dc in (-1, 0, 1):
                    cc = _c + dc
                    if 0 <= cc < len(_ROWS[rr]) and (dr or dc):
                        near.add(_ROWS[rr][cc])
        KEY_NEIGHBORS[_ch] = near


#: Sonraki kelimeyle yanlışlıkla bitişik yazılan sık sözcükler (birsürü, herzaman, pekçok).
SPLIT_PREFIXES = frozenset({
    "bir", "her", "hiç", "ya", "en", "pek", "çok", "daha", "bu", "şu", "o", "ne", "az", "iki",
    "tek", "kaç", "ise", "ile", "gibi", "kadar", "için", "ama", "çünkü", "veya", "yine", "hem",
})


class DictionaryError(RuntimeError):
    pass


def data_dir() -> Path:
    """Platforma uygun kullanıcı veri klasörü."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "turkce-imla"


def dictionary_dir() -> Path:
    override = os.environ.get("TURKCE_IMLA_SOZLUK")
    return Path(override) if override else data_dir() / "sozluk"


def is_installed(directory: Path | None = None) -> bool:
    d = directory or dictionary_dir()
    return (d / "tr_TR.aff").is_file() and (d / "tr_TR.dic").is_file()


def install(directory: Path | None = None, *, progress=None) -> Path:
    """Sözlüğü sabit sürümden indirir ve SHA-256 ile doğrular."""
    d = directory or dictionary_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, expected in SOURCE_FILES.items():
        target = d / name
        if target.is_file() and _sha256(target) == expected:
            continue
        url = f"https://raw.githubusercontent.com/{SOURCE_REPO}/{SOURCE_COMMIT}/{name}"
        if progress:
            progress(f"İndiriliyor: {name}")
        tmp = target.with_suffix(target.suffix + ".part")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "turkce-imla"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as fh:
                while chunk := resp.read(1 << 16):
                    fh.write(chunk)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise DictionaryError(f"{name} indirilemedi: {exc}") from exc
        actual = _sha256(tmp)
        if actual != expected:
            tmp.unlink(missing_ok=True)
            raise DictionaryError(f"{name} doğrulanamadı (SHA-256 uyuşmuyor); indirme bozuk ya da değiştirilmiş.")
        os.replace(tmp, target)
    (d / "KAYNAK.txt").write_text(
        f"TDD hunspell-tr — https://github.com/{SOURCE_REPO}\n"
        f"Sürüm (commit): {SOURCE_COMMIT}\nLisans: MPL-2.0 (LICENSE dosyasına bakın)\n",
        encoding="utf-8",
    )
    return d


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ sözlük
@dataclass(frozen=True)
class Suggestion:
    word: str
    cost: float


class TurkishDictionary:
    def __init__(self, aff_path: Path, dic_path: Path, user_words: Iterable[str] = ()) -> None:
        self._suffix_ids: dict[str, list[int]] = {}
        self._stems: dict[str, str] = {}
        self._parse_aff(aff_path)
        self._parse_dic(dic_path)
        self._max_suffix = max((len(s) for s in self._suffix_ids), default=0)
        self.user_words: set[str] = {tr_lower(w.strip()) for w in user_words if w.strip()}
        self._lock = threading.Lock()
        self._suffix_freq: dict[str, int] | None = None

    # -------------------------------------------------------------- yükleme
    def _parse_aff(self, path: Path) -> None:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if not parts or parts[0].startswith("#"):
                    continue
                head = parts[0]
                if head in ("SET", "LANG", "TRY"):
                    if head == "SET" and parts[1].upper() != "UTF-8":
                        raise DictionaryError(f"desteklenmeyen kodlama: {parts[1]}")
                    continue
                if head == "FLAG":
                    if parts[1] != "num":
                        raise DictionaryError(f"desteklenmeyen FLAG türü: {parts[1]}")
                    continue
                if head != "SFX":
                    raise DictionaryError(f"desteklenmeyen .aff kuralı: {head}")
                if len(parts) == 4:  # başlık: SFX bayrak birleşebilir sayı
                    continue
                flag, strip, add, cond = parts[1], parts[2], parts[3], parts[4] if len(parts) > 4 else "."
                if strip != "0" or cond != "." or "/" in add:
                    raise DictionaryError(f"desteklenmeyen ek kuralı: {line.strip()}")
                self._suffix_ids.setdefault(add, []).append(int(flag))

    def _parse_dic(self, path: Path) -> None:
        with open(path, encoding="utf-8") as fh:
            next(fh, None)  # ilk satır: kayıt sayısı
            for line in fh:
                line = line.rstrip("\n\r")
                if not line:
                    continue
                stem, _, flags = line.partition("/")
                # ",12,345," biçiminde saklanır: üyelik testi küme oluşturmadan alt dize aramasıdır.
                self._stems[stem] = f",{flags}," if flags else ""

    @classmethod
    def load(cls, directory: Path | None = None) -> "TurkishDictionary":
        d = directory or dictionary_dir()
        if not is_installed(d):
            raise DictionaryError("Türkçe sözlük kurulu değil. Kurmak için: imla --install-dictionary")
        user_file = d / USER_WORDS_FILE
        words = user_file.read_text(encoding="utf-8").splitlines() if user_file.is_file() else []
        return cls(d / "tr_TR.aff", d / "tr_TR.dic", words)

    def _takes(self, stem: str, suffix: str) -> bool:
        """Kök bu eki alabiliyor mu? (``stem`` sözlükte olmalı.)"""
        ids = self._suffix_ids.get(suffix)
        if not ids:
            return False
        raw = self._stems[stem]
        return bool(raw) and any(f",{i}," in raw for i in ids)

    # --------------------------------------------------------------- denetim
    def _known_lower(self, w: str) -> bool:
        if w in self._stems or w in self.user_words:
            return True
        n = len(w)
        for i in range(max(1, n - self._max_suffix), n):
            stem = w[:i]
            if stem in self._stems and self._takes(stem, w[i:]):
                return True
        return False

    def check(self, word: str) -> bool:
        """Kelime (her harf düzeninde) sözlükte geçerli mi?"""
        if not word:
            return True
        return self._known_lower(tr_lower(word))

    def add_user_word(self, word: str, directory: Path | None = None) -> None:
        w = tr_lower(word.strip())
        if not w:
            return
        with self._lock:
            self.user_words.add(w)
            path = (directory or dictionary_dir()) / USER_WORDS_FILE
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(w + "\n")

    # ---------------------------------------------------------------- öneri
    @functools.lru_cache(maxsize=4096)  # noqa: B019
    def suggest(self, word: str, limit: int = 3) -> tuple[str, ...]:
        """En olası doğru biçimleri döndürür (küçük harfle; harf düzeni çağırana kalır).

        Sıralama: düzenleme maliyeti (Türkçe karakter karışıklığı < yer değiştirme
        < komşu tuş < silme/ekleme) − ekin yaygınlığı. trspell-10 veri setinde
        doğru kelime %77 ilk sırada, %92 ilk 3'te, %95 ilk 5'te yer alır.
        """
        w = tr_lower(word)
        found: dict[str, float] = {}

        def consider(candidate: str, cost: float) -> None:
            if candidate != w and (candidate not in found or cost < found[candidate]):
                if self._known_lower(candidate):
                    found[candidate] = cost

        # 1) Türkçe karakter karışıklıkları (ı/i, ş/s, ğ/g, ç/c, ö/o, ü/u): en olası hata
        for cand, changes in _ascii_variants(w):
            consider(cand, 0.4 * changes)
        # 2) Tekrarlanan harf (yanlızz, geldiiii)
        collapsed = _collapse_repeats(w)
        if collapsed != w:
            consider(collapsed, 0.5)
        # 3) Tek düzenleme uzaklığı
        for cand, cost in _edits1(w):
            consider(cand, cost)
        # 4) Hiçbiri yoksa iki düzenleme (pahalı olduğundan sınırlı tabanlarla):
        #    Türkçe karakter düzeltmesi + 1 düzenleme, silme/yer değiştirme + 1 düzenleme.
        if not found and len(w) <= 16:
            bases = [(b, 0.4 * ch) for b, ch in _ascii_variants(w, include_self=False, max_positions=4)]
            bases += [(b, c) for b, c in _edits1(w, kinds=("delete", "transpose"))]
            for base, base_cost in bases:
                for cand, cost in _edits1(base):
                    consider(cand, base_cost + cost)
        # 5) İki kelimeye ayırma (birsürü → bir sürü): yalnızca daha iyi aday yoksa ve tek bir bölme.
        #    Sözlükte "yom", "birs" gibi gürültülü kısa girdiler olduğundan sol parça ya sık
        #    bitişik yazılan bir sözcük olmalı ya da iki parça da en az 4 harfli yalın kök olmalı.
        if not any(cost < 1.0 for cost in found.values()):
            for i in range(2, len(w) - 1):
                left, right = w[:i], w[i:]
                if not self._known_lower(right):
                    continue
                if left in SPLIT_PREFIXES or (len(left) >= 4 and len(right) >= 4
                                              and self._is_stem(left) and self._is_stem(right)):
                    found.setdefault(f"{left} {right}", 1.1)
                    break

        ranked = sorted(found.items(), key=lambda kv: (kv[1] - 0.05 * self._popularity(kv[0]), kv[0]))
        return tuple(word for word, _ in ranked[:limit])

    def _is_stem(self, w: str) -> bool:
        return w in self._stems or w in self.user_words

    def _popularity(self, word: str) -> float:
        """Sıklık verisi olmadığından, kelimenin ekinin kaç kökle kullanıldığını ölçü alır."""
        if " " in word:
            return 0.0
        if word in self._stems or word in self.user_words:
            return math.log1p(1000)  # yalın kök: yaygın kabul et
        freq = self._suffix_frequencies()
        best = 0.0
        for i in range(max(1, len(word) - self._max_suffix), len(word)):
            stem, suffix = word[:i], word[i:]
            if stem in self._stems and self._takes(stem, suffix):
                best = max(best, math.log1p(freq.get(suffix, 0)))
        return best

    def _suffix_frequencies(self) -> dict[str, int]:
        if self._suffix_freq is None:
            with self._lock:
                if self._suffix_freq is None:
                    from collections import Counter

                    use: Counter[str] = Counter()
                    for raw in self._stems.values():
                        if raw:
                            use.update(raw[1:-1].split(","))
                    by_flag = {i: suf for suf, ids in self._suffix_ids.items() for i in ids}
                    freq: Counter[str] = Counter()
                    for flag, count in use.items():
                        freq[by_flag.get(int(flag), "")] += count
                    self._suffix_freq = dict(freq)
        return self._suffix_freq


# ---------------------------------------------------------------- yardımcılar
def _ascii_variants(w: str, include_self: bool = False, max_positions: int = 8):
    positions = [i for i, ch in enumerate(w) if ch in ASCII_PAIRS][:max_positions]
    for mask in product((False, True), repeat=len(positions)):
        changes = sum(mask)
        if not changes and not include_self:
            continue
        chars = list(w)
        for flip, pos in zip(mask, positions):
            if flip:
                chars[pos] = ASCII_PAIRS[chars[pos]]
        yield "".join(chars), changes


def _collapse_repeats(w: str) -> str:
    out = []
    for ch in w:
        if len(out) >= 2 and out[-1] == ch and out[-2] == ch:
            continue
        out.append(ch)
    s = "".join(out)
    # Sondaki çift harfi de dene (yanlızz → yanlız)
    return s[:-1] if len(s) > 2 and s[-1] == s[-2] else s


#: Düzenleme maliyetleri. Harf atlama (kitp → kitap) ve yer değiştirme en sık
#: yazım hatalarıdır; komşu tuşa basmak, uzak bir harften daha olasıdır.
COST_INSERT = 0.85  # yazarken atlanan harfi geri ekle
COST_DELETE = 0.9
COST_DELETE_DOUBLE = 0.8  # çift basılmış harf (geldii)
COST_TRANSPOSE = 0.8
COST_REPLACE_NEAR = 0.85
COST_REPLACE = 1.0


def _edits1(w: str, kinds=("delete", "transpose", "replace", "insert")):
    n = len(w)
    if "delete" in kinds:
        for i in range(n):
            yield w[:i] + w[i + 1:], COST_DELETE_DOUBLE if (i and w[i] == w[i - 1]) else COST_DELETE
    if "transpose" in kinds:
        for i in range(n - 1):
            if w[i] != w[i + 1]:
                yield w[:i] + w[i + 1] + w[i] + w[i + 2:], COST_TRANSPOSE
    if "replace" in kinds:
        for i in range(n):
            near = KEY_NEIGHBORS.get(w[i], ())
            for ch in ALPHABET:
                if ch != w[i]:
                    yield w[:i] + ch + w[i + 1:], COST_REPLACE_NEAR if ch in near else COST_REPLACE
    if "insert" in kinds:
        for i in range(n + 1):
            for ch in ALPHABET:
                yield w[:i] + ch + w[i:], COST_INSERT


# -------------------------------------------------------- süreç genelinde tek örnek
_INSTANCE: TurkishDictionary | None = None
_INSTANCE_LOCK = threading.Lock()


def get_dictionary() -> TurkishDictionary | None:
    """Kuruluysa sözlüğü bir kez yükler ve paylaşır; kurulu değilse ``None``."""
    global _INSTANCE
    if _INSTANCE is None:
        with _INSTANCE_LOCK:
            if _INSTANCE is None and is_installed():
                _INSTANCE = TurkishDictionary.load()
    return _INSTANCE
