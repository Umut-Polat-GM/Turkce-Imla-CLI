# Türkçe İmla Düzenleyici

Türkçe yazarken yaptığınız **yazım yanlışlarını**, **bitişik/ayrı yazım hatalarını** ve **noktalama hatalarını** bulan ve düzelten, ücretsiz ve açık kaynaklı bir araç.

Yanlış yazdığınız kelimenin altı kırmızı çizgiyle çizilir. Kelimenin üzerine geldiğinizde doğru yazımı gösteren bir öneri kartı açılır ve tek tıkla düzeltirsiniz. Program internete metin göndermez; her şey bilgisayarınızda çalışır.

```text
Bugün turkce dersinde kitp okuduk ama herkez yanlız kaldı ,birşey olmadı.
          ~~~~~~          ~~~~             ~~~~~~ ~~~~~~      ~~~~~~
          türkçe          kitap            herkes yalnız  ,  bir şey
```

---

## İçindekiler

- [Ne işe yarar?](#ne-işe-yarar)
- [Gereksinimler](#gereksinimler)
- [Kurulum](#kurulum)
  - [Windows (adım adım)](#windows-adım-adım)
  - [macOS ve Linux](#macos-ve-linux)
  - [Kurulumu doğrulama](#kurulumu-doğrulama)
- [Kullanım](#kullanım)
  - [1. Yazım asistanı (yazarken altı çizili öneriler)](#1-yazım-asistanı-yazarken-altı-çizili-öneriler)
  - [2. Seçili metni tek tuşla düzeltme (Ctrl+Shift+Y)](#2-seçili-metni-tek-tuşla-düzeltme-ctrlshifty)
  - [3. Komut satırı](#3-komut-satırı)
  - [4. Pano ile kullanım](#4-pano-ile-kullanım)
  - [5. Kişisel sözlük ve kendi kurallarınız](#5-kişisel-sözlük-ve-kendi-kurallarınız)
- [Sık sorulan sorular ve sorun giderme](#sık-sorulan-sorular-ve-sorun-giderme)
- [Kaldırma](#kaldırma)
- [Gizlilik](#gizlilik)
- [Teknik ayrıntılar](#teknik-ayrıntılar)
- [Geliştirme ve katkı](#geliştirme-ve-katkı)
- [Yol haritası](#yol-haritası)
- [Lisans](#lisans)

---

## Ne işe yarar?

Türkçede bazı hatalar çok yaygındır: *herkez*, *yanlız*, *birşey*, *orjinal*, *klavuz*, *hiç bir*, *yada*… Klavyede Türkçe karakter yerine İngilizce karakter de yazabiliriz: *turkce*, *dusunuyorum*. Bu araç bu hataları üç şekilde yakalar:

| Ne yakalar? | Örnek | Nasıl? |
|---|---|---|
| **Sık yapılan yazım yanlışları** | *herkez → herkes*, *yanlız → yalnız*, *şarz → şarj*, *klavuzu → kılavuzu* | Yerleşik kural listesi (kesin düzeltme) |
| **Bitişik / ayrı yazım** | *birşey → bir şey*, *hiç bir → hiçbir*, *hergün → her gün*, *yada → ya da* | Yerleşik kural listesi |
| **Noktalama ve boşluk** | *geldi ,ama → geldi, ama*, *geldi.Sonra → geldi. Sonra*, *ve ve → ve* | Yerleşik kurallar |
| **Sözlükte olmayan her kelime** | *turkce → türkçe*, *kitp → kitap*, *merhba → merhaba* | 6 milyon kelime biçimi içeren Türkçe sözlük (isteğe bağlı) |

Programı üç şekilde kullanabilirsiniz:

1. **Yazım asistanı (Windows):** Arka planda çalışır. Not Defteri, Chrome ve benzeri uygulamalarda yazarken hataların altını çizer, öneri kartı gösterir. Görünümü Grammarly'ye benzer.
2. **Kısayol (Windows):** Herhangi bir uygulamada metni seçip **Ctrl+Shift+Y**'ye basarsınız, seçili metin düzeltilir.
3. **Komut satırı (Windows, macOS, Linux):** Dosyaları, metinleri ya da panodaki yazıyı denetler ve düzeltir.

---

## Gereksinimler

| | |
|---|---|
| İşletim sistemi | Windows 10/11 (tüm özellikler) · macOS ve Linux (komut satırı ve pano) |
| Python | 3.9 veya üstü |
| Disk | Program ~1 MB, Türkçe sözlük ~38 MB (isteğe bağlı) |
| Bellek | Yazım asistanı sözlükle birlikte ~110 MB |
| İnternet | Yalnızca kurulum ve sözlüğü indirmek için |

---

## Kurulum

### Windows (adım adım)

**1. Python'u kurun (kurulu değilse)**

[python.org/downloads](https://www.python.org/downloads/) adresinden Python'u indirip kurun. Kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu mutlaka işaretleyin.

Kurulu olup olmadığını anlamak için *Başlat* menüsünden **PowerShell**'i açıp şunu yazın:

```powershell
python --version
```

`Python 3.12.x` gibi bir çıktı görüyorsanız hazırsınız.

**2. Programı kurun**

PowerShell'de:

```powershell
pip install "turkce-imla[assistant] @ https://github.com/Umut-Polat-GM/Turkce-Imla-CLI/archive/refs/heads/main.zip"
```

Ya da projeyi bilgisayarınıza indirdiyseniz (ZIP veya `git clone`), proje klasörünün içinde:

```powershell
pip install ".[assistant]"
```

> `[assistant]` eki, yazım asistanının uygulamalardaki metni okuyabilmesi için gereken `comtypes` paketini de kurar.

**3. Türkçe sözlüğü kurun (önerilir)**

```powershell
imla --install-dictionary
```

Bu komut ~38 MB'lık Türkçe sözlüğü indirir ve dosyanın bozulmadığını doğrular. Sözlük olmadan da program çalışır, ama yalnızca yerleşik listedeki yaklaşık 75 yaygın hatayı yakalar.

**4. Yazım asistanını başlatın**

```powershell
imla --install-startup
```

Bu komutla:
- Yazım asistanı hemen arka planda çalışmaya başlar.
- Bilgisayar her açıldığında kendiliğinden başlar. Yönetici izni gerekmez.
- **Ctrl+Shift+Y** kısayolu etkinleşir.

Hepsi bu kadar. Şimdi Not Defteri'ni açıp `turkce` yazın ve boşluk bırakın: kelimenin altı kırmızı çizilecek.

### macOS ve Linux

Yazım asistanı ve kısayol şimdilik yalnızca Windows'ta çalışıyor. macOS ve Linux'ta komut satırı ve pano özellikleri kullanılabilir:

```bash
pip install "turkce-imla @ https://github.com/Umut-Polat-GM/Turkce-Imla-CLI/archive/refs/heads/main.zip"
imla --install-dictionary
```

Linux'ta pano özelliği için şu paketlerden biri gerekir: `wl-clipboard` (Wayland) ya da `xclip` / `xsel` (X11). Örneğin:

```bash
sudo apt install wl-clipboard   # veya: sudo apt install xclip
```

> **İpucu:** İzole kurulum için `pipx` kullanabilirsiniz: `pipx install "turkce-imla @ https://github.com/Umut-Polat-GM/Turkce-Imla-CLI/archive/refs/heads/main.zip"`

### Kurulumu doğrulama

```powershell
imla --version                                  # imla 0.1.0
imla --text "Herkez yanlız geldi."              # iki hata bulmalı
imla --list-rules                               # SOZLUK satırı "açık" olmalı (sözlük kuruluysa)
```

Windows'ta asistanın çalıştığını görmek için Görev Yöneticisi'nde **pythonw.exe** sürecini arayabilir ya da günlük dosyasına bakabilirsiniz: `%LOCALAPPDATA%\turkce-imla\imla.log`

---

## Kullanım

### 1. Yazım asistanı (yazarken altı çizili öneriler)

*Yalnızca Windows.* `imla --install-startup` ile kurulduysa her zaman arka planda çalışır; yapmanız gereken bir şey yoktur.

**Nasıl görünür?**

- Yanlış yazılmış kelimelerin altında **düz kırmızı bir çizgi** belirir. Olası ama kesin olmayan hatalarda çizgi **turuncudur** (örneğin *yada*, çünkü "yada" ayrıca bir isimdir).
- Yazı alanının sağ alt köşesinde **kırmızı bir rozet** kaç hata olduğunu gösterir.
- Yazmakta olduğunuz kelime, siz boşluk bırakana kadar işaretlenmez.

**Öneri kartı nasıl açılır?**

Aşağıdakilerden herhangi biri kartı açar (aynı anda tek kart açık olur):

- Fareyi altı çizili kelimenin **üzerinde yarım saniye kadar tutmak**
- Kelimeye **tıklamak** ya da **çift tıklamak**
- Sağ alttaki **rozete tıklamak**. Her tıklamada sıradaki hataya geçer.

**Kartta neler var?**

```text
┌───────────────────────────┐
│ Yazım hatası              │   ← hatanın türü
│ ┌───────────────────────┐ │
│ │ kitap                 │ │   ← öneri: tıklayınca kelime düzelir
│ └───────────────────────┘ │      (değişen harflerin altı çizilidir)
│ 🗑 Yoksay                 │   ← öneriyi reddet
│ ＋ Sözlüğe ekle           │   ← kelime doğru, bir daha işaretleme
└───────────────────────────┘
```

| Seçenek | Ne yapar? |
|---|---|
| **Öneri** | Kelimeyi önerilen biçimle değiştirir. Uygulamanın kendi **Geri Al (Ctrl+Z)** komutuyla geri alabilirsiniz. |
| **Yoksay** | Öneriyi reddeder. Bu kelime bu pencerede bir daha işaretlenmez (bilgisayar yeniden başlayana kadar). |
| **Sözlüğe ekle** | Kelimeyi kalıcı olarak kişisel sözlüğünüze ekler. Özel adlar ve terimler için kullanın. |

**Hangi uygulamalarda çalışır?**

| Durum | Uygulamalar |
|---|---|
| ✅ Test edildi | Not Defteri, klasik Windows metin kutuları, Google Chrome'daki yazı alanları |
| 🟡 Büyük olasılıkla çalışır | WordPad, Microsoft Edge ve erişilebilirlik desteği olan diğer uygulamalar |
| ⛔ Bilerek kapalı | **Word, Outlook, PowerPoint, OneNote, Excel** (kendi yazım denetimleri var), terminaller, kod editörleri (VS Code vb.), parola yöneticileri |

Bir uygulamada asistanı kapatmak ya da kapalı olan birini açmak için:

```powershell
imla --install-startup --exclude-app chrome.exe   # Chrome'da çalışmasın
imla --install-startup --include-app code.exe     # VS Code'da da çalışsın
```

**Asistanı durdurma ve başlatma**

```powershell
imla --stop             # şimdilik durdur (bilgisayar yeniden açılınca yine başlar)
imla --assistant        # elle başlat (bu pencere açık kaldığı sürece çalışır)
imla --install-startup  # arka planda başlat ve her açılışta başlasın
```

### 2. Seçili metni tek tuşla düzeltme (Ctrl+Shift+Y)

*Yalnızca Windows.* Yazım asistanıyla birlikte çalışır.

1. Herhangi bir uygulamada düzeltmek istediğiniz metni seçin. Tümünü seçmek için **Ctrl+A** kullanabilirsiniz.
2. **Ctrl+Shift+Y** tuşlarına basın.
3. Seçili metin, düzeltilmiş hâliyle değiştirilir. Panonuzdaki önceki içerik korunur.

Bu kısayol yalnızca **kesin kuralları** uygular: yazım listesi, bitişik/ayrı yazım ve noktalama. Sözlükten gelen öneriler otomatik uygulanmaz; onları kartta siz seçersiniz.

> **Not:** Metin düz metin olarak yapıştırılır. Seçimin içinde farklı biçimler varsa (bir kelime kalın, diğeri normal gibi) biçimlendirme tek tipe dönüşebilir. Düzeltilecek bir şey yoksa metne hiç dokunulmaz.

Farklı bir tuş kullanmak için: `imla --install-startup --hotkey ctrl+alt+f9`. Kısayolu kapatmak için: `imla --install-startup --no-hotkey`.

### 3. Komut satırı

Her işletim sisteminde çalışır.

**Denetleme: hataları listeler, metne dokunmaz**

```bash
imla belge.txt                         # dosyayı denetle
imla bolum1.md bolum2.md               # birden çok dosya
imla --text "Yanlız geldim."           # doğrudan metin
cat belge.txt | imla                   # başka bir komutun çıktısını denetle
```

Örnek çıktı:

```text
belge.txt:3:12: hata [YAZIM] "herkez" yerine "herkes" yazılmalı.
    Toplantıya herkez katıldı ama kimse birşey söylemedi.
               ^^^^^^
belge.txt:3:37: hata [BITISIK_AYRI] "birşey" yerine "bir şey" yazılmalı.
belge.txt:4:5: hata [SOZLUK] "kitp" sözlükte yok. Öneri: "kitap", "kiti", "kitl".
```

`3:12` ifadesi 3. satır, 12. karakter demektir.

**Düzeltme**

```bash
imla belge.txt --fix                   # düzeltilmiş metni ekrana yaz
imla belge.txt --fix -o temiz.txt      # düzeltilmiş metni yeni dosyaya yaz
imla belge.txt --in-place              # dosyanın kendisini düzelt
imla belge.txt --diff                  # neyin değişeceğini önceden gör
```

`--fix` ve `--in-place` yalnızca kesin kuralları uygular; sözlük önerileri yalnızca raporda gösterilir. Dosyanın kodlaması (UTF-8, BOM) ve satır sonları korunur.

**Diğer seçenekler**

```bash
imla --interactive                     # satır satır yaz, anında düzeltme gör (çıkmak için :q)
imla belge.txt --format json           # makine tarafından okunabilir çıktı
imla belge.txt --severity hata         # yalnızca kesin hataları göster (uyarıları gizle)
imla belge.txt --disable noktalama     # noktalama kurallarını kapat
imla --list-rules                      # tüm kurallar ve açık/kapalı durumları
imla --help                            # tüm seçenekler
```

Çıkış kodları: `0` sorun yok, `1` sorun bulundu, `2` kullanım hatası. Bu kodlar sayesinde araç otomasyonda ya da git hook'larında kullanılabilir.

### 4. Pano ile kullanım

Her işletim sisteminde çalışır.

```bash
imla --clipboard        # panodaki metni düzelt ve panoya geri koy
imla --watch            # panoyu izle: kopyaladığınız her metin otomatik düzeltilir (Ctrl+C ile çık)
```

Kullanım örneği: Metni kopyalayın (Ctrl+C), `imla --clipboard` çalıştırın, sonra yapıştırın (Ctrl+V).

> **İpucu (macOS/Linux):** `imla --clipboard` komutunu sistem ayarlarından bir klavye kısayoluna atarsanız, Windows'taki Ctrl+Shift+Y'ye benzer bir kullanım elde edersiniz.

### 5. Kişisel sözlük ve kendi kurallarınız

**Kelimeyi kişisel sözlüğe eklemek**

Sözlükte olmayan doğru bir kelime (özel ad, terim, marka) işaretleniyorsa:

```bash
imla --add-word Zemberek
```

Ya da yazım asistanının kartındaki **Sözlüğe ekle** satırına tıklayın. Kişisel sözlük düz bir metin dosyasıdır; elle de düzenleyebilirsiniz:
- Windows: `%LOCALAPPDATA%\turkce-imla\sozluk\kullanici-sozlugu.txt`
- macOS: `~/Library/Application Support/turkce-imla/sozluk/kullanici-sozlugu.txt`
- Linux: `~/.local/share/turkce-imla/sozluk/kullanici-sozlugu.txt`

**Kendi düzeltme kurallarınızı eklemek**

Bir metin dosyası oluşturun, örneğin `kurallarim.txt`:

```text
# yorum satırı
meeting => toplantı
e-mail => e-posta
pc => bilgisayar | kişisel bilgisayar     # '|' birden çok öneri (ilki --fix'te kullanılır)
sörvis* => servis                         # '*' ekleri korur: sörvisi → servisi
```

Ve kullanın:

```bash
imla belge.txt --rules kurallarim.txt
imla --install-startup --rules kurallarim.txt    # yazım asistanı da kullansın
```

JSON ve YAML biçimleri de desteklenir; örnekler için [Teknik ayrıntılar](#kural-dosyası-biçimleri) bölümüne bakın.

---

## Sık sorulan sorular ve sorun giderme

**Bilgisayarı açtım ama alt çizgiler çıkmıyor.**
1. Görev Yöneticisi → *Ayrıntılar* sekmesinde **pythonw.exe** var mı bakın.
2. Yoksa PowerShell'de `imla --install-startup` komutunu tekrar çalıştırın.
3. Varsa günlük dosyasına bakın: `%LOCALAPPDATA%\turkce-imla\imla.log`. Hata satırları orada görünür.
4. Yazdığınız uygulama [hariç tutulanlar](#1-yazım-asistanı-yazarken-altı-çizili-öneriler) listesinde olabilir (ör. Word).

**Word'de neden çalışmıyor?**
Word, Outlook ve diğer Office uygulamalarının kendi yazım denetimi olduğu için bilerek kapalıdır. Türkçe denetim için Word'de *Gözden Geçir → Dil* menüsünden Türkçeyi seçin. İsterseniz yine de açabilirsiniz: `imla --install-startup --include-app winword.exe`. Ancak Word'de asistanın çalışması test edilmedi.

**Grammarly ile birlikte kullanabilir miyim?**
Evet, ama tarayıcıda iki programın alt çizgileri aynı kelimede üst üste binebilir. Rahatsız olursanız asistanı tarayıcıda kapatın: `imla --install-startup --exclude-app chrome.exe`. Bu durumda Ctrl+Shift+Y kısayolu tarayıcıda çalışmaya devam eder.

**Doğru yazdığım bir kelimeyi hatalı gösteriyor.**
Sözlük her kelimeyi içermeyebilir (ör. yeni terimler). Kartta **Sözlüğe ekle**'ye tıklayın ya da `imla --add-word kelime` yazın.

**Yönetici olarak açılmış bir pencerede çalışmıyor.**
Bu Windows'un bir güvenlik kuralıdır: normal yetkiyle çalışan programlar, yönetici yetkisiyle açılmış pencerelere erişemez.

**Ctrl+Shift+Y başka bir programın kısayoluyla çakışıyor.**
Kısayolu değiştirin: `imla --install-startup --hotkey ctrl+alt+f9`.

**PowerShell'de `echo "..." | imla` yazınca Türkçe karakterler `?` oluyor.**
Bu, Windows PowerShell 5.1'in eski bir davranışı. Önce şunu çalıştırın:
```powershell
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
```
Dosya yolu vermek (`imla belge.txt`) ya da `--text` kullanmak bu sorundan etkilenmez.

**`imla` komutu bulunamıyor.**
Python kurulurken "Add python.exe to PATH" seçilmemiş olabilir. Komutu `python -m turkce_imla` şeklinde de çalıştırabilirsiniz.

---

## Kaldırma

Programı beğenmediyseniz aşağıdaki adımlarla iz bırakmadan kaldırabilirsiniz. **Adımları bu sırayla uygulayın**, çünkü 1. adım `imla` komutuna ihtiyaç duyar.

### Windows

PowerShell'i açın ve sırayla çalıştırın:

**1. Yazım asistanını durdurun ve otomatik başlatmayı kaldırın**

```powershell
imla --uninstall-startup
```

Çıktıda "Oturum açılışında başlatma kaldırıldı" yazmalı.

**2. Programı kaldırın**

```powershell
pip uninstall -y turkce-imla
```

İsterseniz asistan için kurulan yardımcı paketi de kaldırın. Başka bir program kullanmıyorsa güvenle kaldırılabilir:

```powershell
pip uninstall -y comtypes
```

**3. Sözlüğü, kişisel sözlüğü ve günlük dosyasını silin**

```powershell
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\turkce-imla"
```

**Kontrol:** Görev Yöneticisi'nde **pythonw.exe** kalmamalı ve `imla` komutu artık "bulunamadı" demeli.

<details>
<summary><b>1. adımı yapmadan programı kaldırdıysanız (elle temizlik)</b></summary>

`imla` komutu artık çalışmadığı için şunları elle yapın:

```powershell
# Otomatik başlatma kaydını sil
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v TurkceImlaAsistan /f

# Çalışan asistanı durdur (yalnızca bu programa ait pythonw süreçleri)
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
  Where-Object { $_.CommandLine -like '*turkce_imla*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

# Veri klasörünü sil
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\turkce-imla"
```

Ya da bilgisayarı yeniden başlatın; kayıt silindiyse asistan bir daha başlamaz.
</details>

### macOS

```bash
pip uninstall -y turkce-imla
rm -rf ~/Library/Application\ Support/turkce-imla
```

### Linux

```bash
pip uninstall -y turkce-imla
rm -rf ~/.local/share/turkce-imla
```

> `pipx` ile kurduysanız `pip uninstall` yerine `pipx uninstall turkce-imla` kullanın.

### Program bilgisayarda neleri değiştirir?

Kaldırırken neyi temizlediğinizi bilmeniz için programın bilgisayara yazdığı her şeyin listesi:

| Ne? | Nerede? | Ne zaman oluşur? |
|---|---|---|
| Program dosyaları | Python'un paket klasörü (`pip uninstall` siler) | Kurulumda |
| Otomatik başlatma kaydı | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` → `TurkceImlaAsistan` | `--install-startup` ile |
| Türkçe sözlük + lisansı | `%LOCALAPPDATA%\turkce-imla\sozluk\` | `--install-dictionary` ile |
| Kişisel sözlük | `%LOCALAPPDATA%\turkce-imla\sozluk\kullanici-sozlugu.txt` | İlk "Sözlüğe ekle"de |
| Günlük dosyası | `%LOCALAPPDATA%\turkce-imla\imla.log` | Asistan/kısayol çalışınca |
| Çalışma bilgisi | `%LOCALAPPDATA%\turkce-imla\asistan.pid` | Asistan çalışırken |

Bunların dışında program hiçbir sistem ayarını değiştirmez ve yönetici izni istemez.

---

## Gizlilik

- **Metinleriniz bilgisayarınızdan çıkmaz.** Tüm denetim yerelde yapılır; hiçbir sunucuya metin gönderilmez.
- **İnternet yalnızca bir kez kullanılır:** `--install-dictionary` komutu, sözlüğü GitHub'dan indirmek için.
- **Parola alanları okunmaz.** Yazım asistanı parola kutularını ve salt okunur alanları atlar. Parola yöneticilerinde de varsayılan olarak kapalıdır.
- **Günlük dosyası** yalnızca uyguladığınız düzeltmeleri kaydeder (ör. "'kitp' → 'kitap'"); yazdığınız metnin tamamını kaydetmez.

---

## Teknik ayrıntılar

### Türkçe sözlük

- **Kaynak:** [TDD hunspell-tr](https://github.com/tdd-ai/hunspell-tr) (sabit sürüm `7302eca`, lisans **MPL-2.0**).
- **Kurulum:** Sözlük pakete gömülmez; `imla --install-dictionary` ile indirilir ve SHA-256 ile doğrulanır.
- **Motor:** Sözlükteki tüm ek kuralları "köke şu eki ekle" biçiminde olduğu için denetim, Hunspell'le birebir aynı sonucu veren saf Python koduyla yapılır. Ek bağımlılık ya da derleme gerekmez. Sözlük ~0,2 saniyede yüklenir.

Sözlüğün kendi değerlendirme veri setinde (trspell-10, 9.489 örnek) ölçülen başarı:

| Ölçüt | Sonuç |
|---|---|
| Yanlış kelimeyi tespit (F1) | %98,6 (Hunspell ile aynı) |
| Doğru kelime ilk öneride | %84,5 |
| Doğru kelime ilk 3 öneride | %95,5 |
| Öneri süresi (ortanca) | ~2 ms |

**Öneri sıralaması:** Önce Türkçe karakter karışıklıkları denenir (ı/i, ş/s, ğ/g, ç/c, ö/o, ü/u). Ardından tek harflik düzenlemeler denenir: atlanan harf, yer değiştiren harfler ve Türkçe Q klavyede komşu tuşlar. Hiç sonuç çıkmazsa iki düzenleme denenir. Eşit adaylar arasında, ekin sözlükte kaç kökle kullanıldığı yaygınlık ölçüsü olarak kullanılır.

Yanlış alarmı azaltmak için şunlar denetlenmez:
- Cümle ortasında büyük harfle başlayan kelimeler (özel ad)
- Kısaltmalar (TDK, *vb.*, *bkz.*)
- *macOS* gibi içinde büyük harf olan teknik adlar
- Kesme işaretli özel adlar (*Ankara'ya*)
- q, w, x içeren yabancı kelimeler
- Kod blokları, URL'ler ve e-posta adresleri

### Türkçe büyük/küçük harf

Python'un `lower()` ve `upper()` fonksiyonları Türkçede yanlış sonuç verir: `"I".lower()` → `"i"` olur, oysa doğrusu `"ı"`. Bu araç dönüşümleri sistemin dil ayarından bağımsız, açık bir eşleme tablosuyla yapar (`I↔ı`, `İ↔i`). Öneriler orijinal kelimenin harf düzenine uyar: *HERKEZ → HERKES*, *Birşey → Bir şey*.

### Kural dosyası biçimleri

**TXT**

```text
yanlış => doğru
kök* => doğru           # ekleri koru
a => b | c              # birden çok öneri
```

**JSON**

```json
{
  "id": "KURUM",
  "category": "kurum",
  "description": "Kurum içi yazım tercihleri",
  "severity": "uyarı",
  "entries": [
    {"wrong": "e-mail", "correct": "e-posta", "stem": true},
    {"wrong": "feedback", "correct": ["geri bildirim", "dönüt"], "note": "Yazım rehberi m.4"}
  ]
}
```

Kısa biçim de kabul edilir: `{"entries": {"meeting": "toplantı"}}`.

**YAML** (`pip install "turkce-imla[yaml]"` gerekir)

```yaml
id: KURUM
severity: uyarı
entries:
  - wrong: deadline
    correct: son teslim tarihi
```

Alanların anlamı:

| Alan | Açıklama |
|---|---|
| `wrong` | Yanlış biçim (zorunlu) |
| `correct` | Doğru biçim; metin ya da liste (zorunlu) |
| `stem` | Kök eşleşmesi; ekler korunur |
| `severity` | `hata`, `uyarı` ya da `bilgi` |
| `note` | Mesaja eklenen açıklama |

> **Dikkat:** `stem` (`*`) yalnızca yanlış ve doğru biçimin son ünlüsü aynıysa kullanılmalı. Aksi hâlde *laptop\* => dizüstü bilgisayar* gibi bir kural, *laptopu* kelimesini *dizüstü bilgisayaru* yapar.

### Kütüphane olarak kullanım

```python
from turkce_imla import build_checker

checker = build_checker()            # build_checker(["kurallarim.json"], disable=["noktalama"])
for issue in checker.check("Herkez yanlız geldi."):
    print(issue.line, issue.column, issue.rule_id, issue.message, issue.replacements)

print(checker.fix("birşey olmaz").text)   # "bir şey olmaz"
```

### Proje yapısı

```text
turkce-imla-cli/
├── src/turkce_imla/
│   ├── turkish.py            # Türkçe büyük/küçük harf, Unicode normalleştirme
│   ├── models.py             # Issue (sorun) ve Severity (önem) veri modelleri
│   ├── checker.py            # Kuralları çalıştırır, çakışmaları çözer, düzeltmeleri uygular
│   ├── dictionary.py         # Türkçe sözlük: denetim, öneri, indirme
│   ├── loader.py             # JSON/YAML/TXT kural dosyası okuyucu
│   ├── rules/
│   │   ├── replacement.py    # Yanlış→doğru listesi (kelime, kök, ifade)
│   │   ├── punctuation.py    # Noktalama, boşluk, tekrar kuralları
│   │   └── dictionary_rule.py# Sözlükte olmayan kelimeler (SOZLUK)
│   ├── data/                 # Yerleşik kural listeleri (JSON)
│   ├── assistant/            # Yazım asistanı (Windows)
│   │   ├── model.py          #   kart/balon mantığı (platformdan bağımsız, test edilir)
│   │   ├── win32.py          #   metin kutularını okuma (Win32 + UI Automation)
│   │   ├── overlay.py        #   şeffaf ekran katmanı: alt çizgi, kart, rozet
│   │   └── app.py            #   tarama döngüsü ve komutlar
│   ├── hotkey.py             # Ctrl+Shift+Y kısayolu
│   ├── startup.py            # Windows açılışında otomatik başlatma
│   ├── clipboard.py          # Platformdan bağımsız pano erişimi
│   ├── io_utils.py           # UTF-8/BOM/CRLF güvenli dosya işlemleri
│   ├── report.py             # Renkli metin ve JSON rapor
│   └── cli.py                # Komut satırı arayüzü
├── tests/                    # pytest testleri
├── examples/                 # Örnek metin ve kural dosyaları
└── .github/workflows/ci.yml  # Windows + Linux + macOS otomatik testleri
```

**Yazım asistanı nasıl çalışır?**

- **Tarama:** Arka plandaki bir iş parçacığı ~0,3 saniyede bir odaktaki yazı alanını okur. Klasik Windows metin kutularında Win32 mesajları, tarayıcı ve modern uygulamalarda UI Automation kullanılır.
- **Konum hesabı:** Görünen metin denetlenir ve hatalı kelimelerin ekrandaki konumları hesaplanır.
- **Çizim:** Tüm ekranı kaplayan, şeffaf ve tıklamaları arkaya geçiren bir katman alt çizgileri ve kartı çizer. Karta tıklamak, yazdığınız uygulamanın odağını çalmaz.
- **Düzeltme:** Klasik metin kutularında düzeltme `EM_REPLACESEL` ile yapılır, böylece uygulamanın Geri Al geçmişine girer.

---

## Geliştirme ve katkı

```bash
git clone https://github.com/Umut-Polat-GM/Turkce-Imla-CLI.git
cd Turkce-Imla-CLI
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev,yaml,assistant]"
pytest
```

Testler gerçek sözlüğü indirmez; `tests/data/mini_sozluk` altındaki küçük bir test sözlüğü kullanılır. Yeni yazım kuralı eklemek, hata bildirmek ve kod katkısı için [CONTRIBUTING.md](CONTRIBUTING.md) dosyasına bakın.

---

## Yol haritası

- [x] Sık yapılan yazım ve bitişik/ayrı yazım hataları
- [x] Noktalama ve boşluk kuralları
- [x] Windows yazım asistanı (alt çizgi, öneri kartı, sayaç rozeti)
- [x] Türkçe sözlükle bilinmeyen kelime tespiti ve öneri
- [ ] Sistem tepsisi simgesi (duraklat / devam et / çıkış)
- [ ] Kalıcı "her zaman yoksay" listesi
- [ ] macOS ve Linux için yazım asistanı
- [ ] Bağlaç olan *de/da* ve *ki*'nin ayrı yazılması (bağlam gerektirir)
- [ ] Soru eki *mi*'nin ayrı yazılması (*geldimi → geldi mi*)
- [ ] Özel adlara gelen eklerin kesme işaretiyle ayrılması (*Ankaraya → Ankara'ya*)
- [ ] Öneri sıralamasını kelime sıklığı verisiyle iyileştirmek
- [ ] Yapılandırma dosyası, VS Code eklentisi
- [ ] PyPI yayını ve tek dosyalık kurulum paketi

---

## Lisans

- **Program kodu:** [MIT](LICENSE). Ücretsizdir; kullanabilir, değiştirebilir ve dağıtabilirsiniz.
- **Türkçe sözlük:** İsteğe bağlı olarak ayrıca indirilen [TDD hunspell-tr](https://github.com/tdd-ai/hunspell-tr) sözlüğü **MPL-2.0** lisanslıdır. Lisans metni, sözlükle birlikte sözlük klasörüne indirilir.
