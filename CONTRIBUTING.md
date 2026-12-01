# Katkı Rehberi

Katkılarınız için teşekkürler! Bu proje en çok **yeni ve doğru kurallardan** fayda görür.

## Geliştirme ortamı

```bash
git clone https://github.com/Umut-Polat-GM/Turkce-Imla-CLI.git
cd Turkce-Imla-CLI
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,yaml]"
pytest
```

## 1. Sözlüğe kelime eklemek (kod gerekmez)

Yerleşik kurallar `src/turkce_imla/data/` altındadır:

| Dosya | İçerik |
|---|---|
| `yazim.json` | Kelime yazım yanlışları (*herkez → herkes*) |
| `bitisik_ayri.json` | Bitişik/ayrı yazım (*birşey → bir şey*, *hiç bir → hiçbir*) |

Bir girdi şu şekildedir:

```json
{"wrong": "herkez", "correct": "herkes", "stem": true}
```

Kontrol listesi:

1. **Kaynak:** Doğru biçimin [TDK Yazım Kılavuzu](https://sozluk.gov.tr/)'na uygun olduğunu doğrulayın.
2. **`wrong` küçük harfle yazılır.** Büyük harfli biçimler otomatik olarak eşleşir.
3. **`stem: true` dikkatle kullanılmalı.** Kök eşleşmesinde kelimenin sonundaki ek olduğu gibi korunur. Bu yüzden yalnızca şu koşullarda kullanın:
   - Yanlış ve doğru biçimin **son ünlüsü aynıysa** (ünlü uyumu bozulmasın).
     *makina → makine* için `stem` **kullanılmaz**, çünkü *makinalar* kelimesi *makinelar* olurdu.
   - Kök, başka bir doğru kelimenin başı **değilse**.
     Örneğin *her kes* ifadesi kök olarak eklenirse *her kesim* yanlışlıkla *herkesim* olur.
4. **Belirsiz durumlar** (*yada* ayrıca bir isim; *bir çok güzel* doğru bir kullanım) için `"severity": "uyarı"` verin ve `note` ile açıklayın.
5. **Test ekleyin:** `tests/test_spelling.py` içindeki ilgili `parametrize` listesine hem yanlış→doğru örneğini hem de **yanlış alarm vermemesi gereken** doğru bir cümleyi ekleyin.

## 2. Kod tabanlı yeni kural eklemek

Sözlükle ifade edilemeyen kurallar (noktalama, bağlam gerektiren durumlar) için:

```python
# src/turkce_imla/rules/punctuation.py → punctuation_rules() listesine
RegexRule(
    "KURAL_KIMLIGI",              # BÜYÜK_HARF, ASCII; --disable ile kullanılır
    r"düzenli ifade",
    "Kullanıcıya gösterilecek Türkçe mesaj.",
    "yerine konacak metin",       # ya da lambda m: ...
    category="noktalama",
    severity=Severity.WARNING,
)
```

Daha karmaşık bir mantık gerekiyorsa `rules/base.py` içindeki `Rule` sınıfından türetin ve `check(text)` metodunda `Issue` üretin (bkz. `RepeatedWordRule`).

Kurallar:

- Kural metni **değiştirmez**, yalnızca `Issue` üretir.
- Türkçe büyük/küçük harf için **asla** `str.lower()`/`str.upper()` ya da `re.IGNORECASE` kullanmayın. Bunların yerine `turkish.py` içindeki `tr_lower`, `tr_upper`, `match_case` ve `tr_ci_pattern` fonksiyonlarını kullanın.
- Harf sınıfı için `[a-z]` yerine `LETTER` (`[^\W\d_]`) kullanın.
- Yanlış alarm, kaçırılan hatadan daha kötüdür. Emin değilseniz `severity=Severity.WARNING` verin.

## Kod stili

- Python 3.9+ uyumlu olmalıdır (`from __future__ import annotations` kullanın).
- Çekirdek kod dış bağımlılık içermemelidir. İsteğe bağlı bağımlılıklar `pyproject.toml` içindeki `optional-dependencies` altına eklenir ve fonksiyon içinde içe aktarılır.
- Kullanıcıya gösterilen mesajlar Türkçe yazılır. Kod tanımlayıcıları İngilizce olabilir.
- Dosyalar UTF-8 kodlamalı ve LF satır sonlu olmalıdır (`.gitattributes` bunu sağlar).

## Pull request süreci

1. Bir dal açın: `git checkout -b kural/yeni-yazim-hatalari`
2. Değişikliğinizi ve testlerini ekleyin. `pytest` komutunun tamamen geçtiğinden emin olun.
3. PR açıklamasında kuralın kaynağını (TDK maddesi vb.) belirtin.
4. CI, testleri Windows, Linux ve macOS'ta çalıştırır. Üç platformda da yeşil olmalıdır.

## Hata bildirimi

Yanlış alarm veya kaçırılan hata bildirirken lütfen şunları ekleyin:
- Örnek cümle,
- Beklenen ve gerçekleşen çıktı,
- `imla --version` çıktısı ve işletim sisteminiz.
