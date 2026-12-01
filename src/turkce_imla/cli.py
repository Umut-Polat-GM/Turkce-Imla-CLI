"""Komut satırı arayüzü (``imla`` komutu)."""

from __future__ import annotations

import argparse
import difflib
import sys
import time
from typing import Sequence

from . import __version__
from .checker import Checker, all_rules, build_checker, select_rules
from .hotkey import DEFAULT_HOTKEY, HotkeyError, parse_hotkey
from .io_utils import TextSource, read_stdin, read_text_file, setup_stdio, write_stdout, write_text_file
from .loader import RuleFileError
from .models import Severity
from .report import Colors, color_supported, format_issue, format_summary, issues_to_json
from .rules.replacement import ReplacementRule

EXIT_OK, EXIT_ISSUES, EXIT_USAGE = 0, 1, 2

EPILOG = """\
örnekler:
  imla belge.txt                      belgedeki sorunları raporla
  imla --text "Herkez yanlız geldi."  verilen metni denetle
  echo "birşey olmaz" | imla --fix    stdin'den oku, düzeltilmiş metni yaz
  imla belge.txt --fix -o temiz.txt   düzeltilmiş metni dosyaya yaz
  imla *.md --fix --in-place          dosyaları yerinde düzelt
  imla belge.txt --diff               değişiklikleri diff olarak göster
  imla --clipboard                    panodaki metni düzelt ve panoya geri yaz
  imla --watch                        panoyu izle, kopyalanan her metni düzelt
  imla --interactive                  satır satır etkileşimli mod
  imla --rules kurallarim.txt belge.txt   ek kural dosyası kullan

çıkış kodları: 0 = sorun yok / düzeltildi, 1 = sorun bulundu, 2 = kullanım hatası
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="imla",
        description="Türkçe İmla Düzenleyici — Türkçe metinlerde yazım, bitişik/ayrı yazım "
        "ve noktalama hatalarını bulur ve düzeltir.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("files", nargs="*", metavar="DOSYA", help="denetlenecek dosya(lar); '-' stdin demektir")

    g = p.add_argument_group("girdi")
    g.add_argument("-t", "--text", action="append", default=[], metavar="METİN", help="doğrudan metin denetle")
    g.add_argument("-f", "--file", action="append", default=[], metavar="DOSYA", help="dosya denetle (tekrarlanabilir)")
    g.add_argument("--encoding", metavar="KODLAMA", help="girdi kodlaması (varsayılan: UTF-8, otomatik yedekli)")

    m = p.add_argument_group("mod")
    m.add_argument("--fix", action="store_true", help="düzeltilmiş metni yazdır")
    m.add_argument("-o", "--output", metavar="DOSYA", help="düzeltilmiş metni bu dosyaya yaz (--fix ima eder)")
    m.add_argument("-i", "--in-place", action="store_true", help="dosyaları yerinde düzelt (--fix ima eder)")
    m.add_argument("--diff", action="store_true", help="düzeltmeleri birleşik diff olarak göster")
    m.add_argument("-c", "--clipboard", action="store_true", help="panodaki metni düzeltip panoya geri yaz")
    m.add_argument("-w", "--watch", action="store_true", help="panoyu izle ve kopyalanan metni otomatik düzelt")
    m.add_argument("--interval", type=float, default=1.0, metavar="SN", help="--watch yoklama aralığı (varsayılan: 1)")
    m.add_argument("-I", "--interactive", action="store_true", help="etkileşimli mod (satır satır)")

    a = p.add_argument_group("yazım asistanı (Windows)")
    a.add_argument("-a", "--assistant", action="store_true",
                   help="arka planda çalış: yanlış kelimelerin altını çiz, üstünde öneri balonu göster")
    a.add_argument("--no-hotkey", action="store_true", help="asistan modunda kısayolu dinleme")
    a.add_argument("--exclude-app", action="append", default=[], metavar="EXE",
                   help="asistanın çalışmayacağı uygulama (ör. chrome.exe)")
    a.add_argument("--include-app", action="append", default=[], metavar="EXE",
                   help="varsayılan olarak hariç tutulan bir uygulamayı dahil et (ör. code.exe)")
    a.add_argument("--stop", action="store_true", help="çalışan yazım asistanını durdur")

    k = p.add_argument_group("kısayol (Windows)")
    k.add_argument(
        "--hotkey",
        nargs="?",
        const=DEFAULT_HOTKEY,
        metavar="TUŞ",
        help=f"genel kısayolu dinle: herhangi bir uygulamada seçili metni düzeltir (varsayılan: {DEFAULT_HOTKEY})",
    )
    k.add_argument("--install-startup", action="store_true", help="kısayol modunu oturum açılışında başlat ve hemen çalıştır")
    k.add_argument("--uninstall-startup", action="store_true", help="oturum açılışında başlatmayı kaldır")

    r = p.add_argument_group("kurallar")
    r.add_argument("-r", "--rules", action="append", default=[], metavar="YOL", help="ek kural dosyası/klasörü (JSON/YAML/TXT)")
    r.add_argument("--no-builtin", action="store_true", help="yerleşik kuralları yükleme")
    r.add_argument("--disable", action="append", default=[], metavar="KURAL", help="kural kimliği/kategorisi kapat (virgülle ayrılabilir)")
    r.add_argument("--enable", action="append", default=[], metavar="KURAL", help="varsayılan olarak kapalı kuralı aç")
    r.add_argument("--severity", default="bilgi", metavar="DÜZEY", help="en düşük önem düzeyi: bilgi, uyarı, hata (varsayılan: bilgi)")
    r.add_argument("--list-rules", action="store_true", help="kuralları listele ve çık")

    s = p.add_argument_group("sözlük")
    s.add_argument("--install-dictionary", action="store_true",
                   help="Türkçe sözlüğü indir ve kur (~38 MB, TDD hunspell-tr, MPL-2.0)")
    s.add_argument("--add-word", action="append", default=[], metavar="KELİME",
                   help="kelimeyi kişisel sözlüğe ekle (artık hata sayılmaz)")

    o = p.add_argument_group("çıktı")
    o.add_argument("--format", choices=("text", "json"), default="text", help="rapor biçimi (varsayılan: text)")
    o.add_argument("--no-context", action="store_true", help="raporda satır önizlemesini gösterme")
    o.add_argument("--no-color", action="store_true", help="renkleri kapat (NO_COLOR ortam değişkeni de desteklenir)")
    o.add_argument("-q", "--quiet", action="store_true", help="yalnızca gerekli çıktıyı ver")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    return p


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


# ------------------------------------------------------------------------ main
def main(argv: Sequence[str] | None = None) -> int:
    setup_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    colors = Colors(color_supported(sys.stdout, force_off=args.no_color))
    err_colors = Colors(color_supported(sys.stderr, force_off=args.no_color))

    try:
        min_sev = Severity.parse(args.severity)
    except ValueError as exc:
        parser.error(str(exc))

    if args.install_dictionary:
        return _install_dictionary()
    if args.add_word:
        return _add_words(args.add_word)

    try:
        if args.list_rules:
            return _list_rules(args, colors)
        checker = build_checker(
            args.rules,
            builtin=not args.no_builtin,
            disable=args.disable,
            enable=args.enable,
            min_severity=min_sev,
        )
    except RuleFileError as exc:
        eprint(f"imla: kural dosyası hatası: {exc}")
        return EXIT_USAGE

    if args.stop:
        return _stop_assistant()
    if args.install_startup or args.uninstall_startup:
        return _manage_startup(args)
    if args.assistant:
        return _run_assistant(checker, args)
    if args.hotkey:
        return _run_hotkey(checker, args.hotkey)
    if args.watch:
        return _run_watch(checker, args, err_colors)
    if args.clipboard:
        return _run_clipboard(checker, args, err_colors)
    if args.interactive:
        return _run_interactive(checker, colors)

    try:
        sources = _collect_sources(args)
    except OSError as exc:
        eprint(f"imla: {exc.filename or ''}: {exc.strerror or exc}")
        return EXIT_USAGE
    except (UnicodeDecodeError, LookupError) as exc:
        eprint(f"imla: kodlama hatası: {exc}")
        return EXIT_USAGE
    if not sources:
        parser.print_help(sys.stderr)
        return EXIT_USAGE

    if args.output and len(sources) > 1:
        parser.error("--output yalnızca tek bir girdiyle kullanılabilir (çoklu dosya için --in-place)")
    if args.in_place and any(s.path is None for s in sources):
        parser.error("--in-place yalnızca dosyalarla kullanılabilir")

    if args.fix or args.output or args.in_place or args.diff:
        return _run_fix(checker, sources, args, err_colors)
    return _run_check(checker, sources, args, colors)


# ----------------------------------------------------------------- yardımcılar
def _collect_sources(args: argparse.Namespace) -> list[TextSource]:
    sources: list[TextSource] = []
    for path in [*args.files, *args.file]:
        if path == "-":
            sources.append(read_stdin(args.encoding))
        else:
            sources.append(read_text_file(path, args.encoding))
    for i, text in enumerate(args.text, 1):
        sources.append(TextSource(name="<metin>" if len(args.text) == 1 else f"<metin{i}>", text=text))
    if not sources and sys.stdin is not None and not sys.stdin.isatty():
        sources.append(read_stdin(args.encoding))
    return sources


def _run_check(checker: Checker, sources: list[TextSource], args, colors: Colors) -> int:
    results = [(src.name, src.text, checker.check(src.text)) for src in sources]
    all_issues = [i for _, _, issues in results for i in issues]

    if args.format == "json":
        print(issues_to_json((name, issues) for name, _, issues in results))
    else:
        from .turkish import normalize

        for name, text, issues in results:
            norm = normalize(text)
            for issue in issues:
                print(format_issue(issue, name, norm, colors, context=not args.no_context))
        if not args.quiet:
            if all_issues:
                print()
            print(format_summary(all_issues, colors, files=len(sources)))
    return EXIT_ISSUES if all_issues else EXIT_OK


def _run_fix(checker: Checker, sources: list[TextSource], args, colors: Colors) -> int:
    total = 0
    for src in sources:
        result = checker.fix(src.text)
        total += len(result.applied)
        if args.diff:
            diff = difflib.unified_diff(
                src.text.splitlines(keepends=True),
                result.text.splitlines(keepends=True),
                fromfile=f"{src.name} (orijinal)",
                tofile=f"{src.name} (düzeltilmiş)",
            )
            write_stdout("".join(line if line.endswith("\n") else line + "\n" for line in diff))
        if args.in_place:
            if result.changed:
                write_text_file(src.path, result.text, encoding=_out_encoding(src), bom=src.bom)
            if not args.quiet:
                eprint(f"{src.name}: {len(result.applied)} düzeltme uygulandı.")
        elif args.output:
            write_text_file(args.output, result.text, bom=src.bom)
            if not args.quiet:
                eprint(f"{args.output}: {len(result.applied)} düzeltme uygulandı.")
        elif not args.diff:
            write_stdout(result.text)
    if not args.quiet and (args.diff or args.in_place) and len(sources) > 1:
        eprint(f"Toplam {total} düzeltme.")
    return EXIT_OK


def _out_encoding(src: TextSource) -> str:
    return src.encoding or "utf-8"


def _install_dictionary() -> int:
    from .dictionary import DictionaryError, SOURCE_COMMIT, SOURCE_REPO, TurkishDictionary, install

    print(f"Türkçe sözlük indiriliyor: github.com/{SOURCE_REPO} (sürüm {SOURCE_COMMIT[:7]}, lisans MPL-2.0)")
    try:
        directory = install(progress=lambda msg: print(f"  {msg}"))
        TurkishDictionary.load(directory)  # bozuk ya da desteklenmeyen dosyaları hemen yakala
    except DictionaryError as exc:
        eprint(f"imla: {exc}")
        return EXIT_USAGE
    print(f"Kuruldu: {directory}")
    print("Artık sözlükte olmayan kelimeler de işaretlenecek (kural: SOZLUK).")
    print("Yazım asistanı çalışıyorsa yeniden başlatın: imla --stop && imla --assistant")
    return EXIT_OK


def _add_words(words: list[str]) -> int:
    from .dictionary import DictionaryError, TurkishDictionary

    try:
        d = TurkishDictionary.load()
    except DictionaryError as exc:
        eprint(f"imla: {exc}")
        return EXIT_USAGE
    for word in words:
        d.add_user_word(word)
        print(f"Kişisel sözlüğe eklendi: {word}")
    return EXIT_OK


def _list_rules(args, colors: Colors) -> int:
    rules = all_rules(args.rules, builtin=not args.no_builtin)
    active = {id(r) for r in select_rules(rules, disable=args.disable, enable=args.enable)}
    for rule in rules:
        state = colors.green("açık  ") if id(rule) in active else colors.dim("kapalı")
        extra = f" — {len(rule)} girdi" if isinstance(rule, ReplacementRule) else ""
        if rule.id == "SOZLUK":
            from .dictionary import is_installed

            if not is_installed():
                state = colors.dim("kurulu değil")
                extra = " — kurmak için: imla --install-dictionary"
        print(f"{state} {colors.bold(rule.id):<28} {colors.dim(rule.category):<16} {rule.description}{extra}")
    return EXIT_OK


def _run_clipboard(checker: Checker, args, colors: Colors) -> int:
    from .clipboard import ClipboardError, get_text, set_text

    try:
        text = get_text()
    except ClipboardError as exc:
        eprint(f"imla: pano okunamadı: {exc}")
        return EXIT_USAGE
    if not text:
        eprint("Pano boş ya da metin içermiyor.")
        return EXIT_OK
    result = checker.fix(text)
    if result.changed:
        try:
            set_text(result.text)
        except ClipboardError as exc:
            eprint(f"imla: panoya yazılamadı: {exc}")
            return EXIT_USAGE
    if not args.quiet:
        eprint(colors.green(f"{len(result.applied)} düzeltme uygulandı; düzeltilmiş metin panoda.") if result.changed else "Düzeltilecek bir şey bulunamadı.")
    return EXIT_OK


def _run_watch(checker: Checker, args, colors: Colors) -> int:
    from .clipboard import ClipboardError, get_text, set_text

    eprint(f"Pano izleniyor (her {args.interval:g} sn). Kopyaladığınız metinler otomatik düzeltilecek. Çıkmak için Ctrl+C.")
    last_seen: str | None = None
    try:
        last_seen = get_text()  # izleme başlamadan önceki içeriğe dokunma
        while True:
            time.sleep(max(0.2, args.interval))
            try:
                current = get_text()
            except ClipboardError as exc:
                eprint(f"imla: pano okunamadı: {exc}")
                continue
            if not current or current == last_seen:
                continue
            last_seen = current
            result = checker.fix(current)
            if result.changed:
                set_text(result.text)
                last_seen = result.text
                stamp = time.strftime("%H:%M:%S")
                eprint(colors.green(f"[{stamp}] {len(result.applied)} düzeltme uygulandı."))
                if not args.quiet:
                    for issue in result.applied:
                        eprint(f"    {issue.message}")
    except KeyboardInterrupt:
        eprint("\nİzleme durduruldu.")
    except ClipboardError as exc:
        eprint(f"imla: pano hatası: {exc}")
        return EXIT_USAGE
    return EXIT_OK


def _setup_hotkey_logging() -> str:
    import logging
    from logging.handlers import RotatingFileHandler

    from .startup import log_path

    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [RotatingFileHandler(path, maxBytes=256_000, backupCount=1, encoding="utf-8")]
    if sys.stderr is not None:  # pythonw.exe altında stderr yoktur
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S", handlers=handlers, force=True)
    logging.getLogger("comtypes").setLevel(logging.WARNING)
    return str(path)


def _run_hotkey(checker: Checker, spec: str) -> int:
    import logging

    from .hotkey import run_hotkey_loop

    try:
        hotkey = parse_hotkey(spec)
    except HotkeyError as exc:
        eprint(f"imla: {exc}")
        return EXIT_USAGE
    log_file = _setup_hotkey_logging()
    logging.getLogger("turkce_imla.hotkey").info("Günlük dosyası: %s — çıkmak için Ctrl+C.", log_file)
    try:
        run_hotkey_loop(checker, hotkey)
    except HotkeyError as exc:
        logging.getLogger("turkce_imla.hotkey").error("imla: %s", exc)
        return EXIT_USAGE
    except KeyboardInterrupt:
        eprint("\nKısayol modu durduruldu.")
    return EXIT_OK


def _excluded_apps(args) -> set[str]:
    from .assistant.app import DEFAULT_EXCLUDED

    def norm(name: str) -> str:
        name = name.strip().lower()
        return name if name.endswith(".exe") else name + ".exe"

    include = {norm(x) for v in args.include_app for x in v.split(",") if x.strip()}
    exclude = {norm(x) for v in args.exclude_app for x in v.split(",") if x.strip()}
    return (set(DEFAULT_EXCLUDED) - include) | exclude


def _run_assistant(checker: Checker, args) -> int:
    import logging

    from .assistant.app import Assistant, AssistantError

    hotkey = None
    if not args.no_hotkey:
        try:
            hotkey = parse_hotkey(args.hotkey or DEFAULT_HOTKEY)
        except HotkeyError as exc:
            eprint(f"imla: {exc}")
            return EXIT_USAGE
    log_file = _setup_hotkey_logging()
    logging.getLogger("turkce_imla").info("Günlük dosyası: %s", log_file)
    try:
        Assistant(checker, excluded=_excluded_apps(args), hotkey=hotkey).run()
    except AssistantError as exc:
        logging.getLogger("turkce_imla").error("imla: %s", exc)
        return EXIT_USAGE
    except KeyboardInterrupt:
        pass
    return EXIT_OK


def _stop_assistant() -> int:
    if sys.platform != "win32":
        eprint("imla: yazım asistanı yalnızca Windows'ta çalışır.")
        return EXIT_USAGE
    from .assistant.app import stop_running

    if stop_running():
        print("Yazım asistanı durduruldu. Tekrar başlatmak için: imla --assistant")
    else:
        print("Çalışan bir yazım asistanı bulunamadı.")
    return EXIT_OK


def _startup_args(args) -> list[str]:
    """Otomatik başlatma komutuna aktarılacak ayarlar."""
    out = ["--assistant"]
    if args.hotkey:
        out += ["--hotkey", args.hotkey]
    if args.no_hotkey:
        out.append("--no-hotkey")
    for flag, values in (("--exclude-app", args.exclude_app), ("--include-app", args.include_app),
                         ("--disable", args.disable), ("--enable", args.enable)):
        for v in values:
            out += [flag, v]
    for path in args.rules:
        out += ["--rules", str(__import__("pathlib").Path(path).resolve())]
    if args.severity != "bilgi":
        out += ["--severity", args.severity]
    return out


def _manage_startup(args) -> int:
    if sys.platform != "win32":
        eprint("imla: otomatik başlatma şimdilik yalnızca Windows'ta destekleniyor.")
        return EXIT_USAGE
    from .startup import (
        StartupError,
        in_virtualenv,
        install_startup,
        launch_background,
        log_path,
        uninstall_startup,
    )

    try:
        if args.uninstall_startup:
            removed = uninstall_startup()
            print("Oturum açılışında başlatma kaldırıldı." if removed else "Zaten kayıtlı değildi.")
            from .assistant.app import stop_running

            if stop_running():
                print("Çalışan yazım asistanı durduruldu.")
            return EXIT_OK
        hotkey = None if args.no_hotkey else parse_hotkey(args.hotkey or DEFAULT_HOTKEY)
        if in_virtualenv():
            eprint("Uyarı: sanal ortamdan kuruluyor; bu ortam silinirse otomatik başlatma çalışmaz.")
        from .assistant.app import stop_running

        stop_running()  # eski kopya varsa yenisiyle değiştir
        extra = _startup_args(args)
        command = install_startup(extra)
        launch_background(extra)
    except (StartupError, HotkeyError, OSError) as exc:
        eprint(f"imla: {exc}")
        return EXIT_USAGE
    print("Kuruldu: yazım asistanı oturum açılışında otomatik başlayacak ve şu anda arka planda çalışıyor.")
    print(f"  Komut: {command}")
    print(f"  Günlük: {log_path()}")
    print("  Yazdığınız yanlış kelimelerin altı çizilir; balondaki öneriye tıklayınca düzeltilir, ✕ öneriyi reddeder.")
    if hotkey:
        print(f"  Seçili metnin tamamını düzeltmek için: {hotkey}")
    print("  Durdurmak için: imla --stop    Kaldırmak için: imla --uninstall-startup")
    return EXIT_OK


def _run_interactive(checker: Checker, colors: Colors) -> int:
    eof_key = "Ctrl+Z, Enter" if sys.platform == "win32" else "Ctrl+D"
    print(f"Türkçe İmla Düzenleyici {__version__} — etkileşimli mod. Çıkmak için :q ya da {eof_key}.")
    while True:
        try:
            line = input(colors.bold("imla> "))
        except (EOFError, KeyboardInterrupt):
            print()
            return EXIT_OK
        if line.strip() in (":q", ":quit", ":çık"):
            return EXIT_OK
        if not line.strip():
            continue
        issues = checker.check(line)
        if not issues:
            print(colors.green("  ✓ Sorun yok."))
            continue
        for issue in issues:
            print(f"  {issue.column}: {colors.severity(issue.severity)} {colors.dim('[' + issue.rule_id + ']')} {issue.message}")
        print(f"  {colors.green('→')} {checker.fix(line).text}")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
