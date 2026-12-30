# Yapay Zeka Kullanım ve Hata Günlüğü

## Kullanılan YZ Araçları
| Araç | Kullanım amacı |
| --- | --- |
| Claude Code | İskelet, doküman taslakları, kod ve test üretimi |
| OpenAI Codex | Demo videosu ve teslim paketinin hazırlanması |

## Başarılı Prompt Örnekleri
**1. hafta — iskelet (Claude Code, 12.12.2026):**
> "İki kişi olarak ofis saati projesini yapacağız, ben Kişi B'yi alacağım. Doğru iskeleti oluştur,
> birinci haftayı tamamla ve pushla." (+ ders notebook'u ve yol haritası PDF'i bağlam olarak verildi)

Sonuç: Zorunlu dizin yapısı, 01_PRD.md, CI (Ruff + pytest + PostgreSQL servisi), Dockerfile,
docker-compose, `/health`, ortak hata gövdesi, JSON istek logu ve Jinja2 + HTMX giriş sayfası;
testleriyle birlikte. Bu çalışma ilk depoda yapıldı; proje 23.12.2026'da tek kişilik plana
geçilince mevcut kod bu yeni depoya taşındı. `CLAUDE.md` bağlamı sayesinde hata gövdesi, `config.py`
sabitleri ve test kuralları ilk denemede doğru üretildi.

**2. gün — veri modeli (Claude Code, 24.12.2026):**
> "bugünü yap ve pushla"

Sonuç: README'deki günlük plan bağlam olarak yettiği için kısa prompt yeterli oldu. SQLAlchemy
modelleri, ilk Alembic migration'ı, şema testleri ve mimari doküman (ERD, durum diyagramı, ADR'ler)
üretildi; migration geçici bir PostgreSQL 17 kümesinde ileri/geri çalıştırılarak denendi.

**3. gün — giriş ve roller (Claude Code, 25.12.2026):**
> "bugünün işini tamamla ve pushla"

Sonuç: JWT cookie ile giriş/çıkış, rol kontrolü, sekreterin hesap oluşturma sayfası ve ilk sekreter
hesabını açan komut üretildi. Üç rolün üç sayfaya erişimi (9 kombinasyon) testle doğrulandı.

**4. gün — müsaitlik ve slot üretimi (Claude Code, 26.12.2026):**
> "bugünün işini ve pushu yap"

Sonuç: Saf slot üretim fonksiyonu, haftalık şablon/izin/tatil yönetimi ve akademisyen ekranı üretildi.
Testlere ek olarak uygulama geçici bir PostgreSQL ile çalıştırıldı; aynı güne gönderilen 6 paralel
çakışan şablondan yalnızca birinin kabul edildiği (1×201, 5×409) görüldü.

**5. gün — randevu ve iş kuralları (Claude Code, 27.12.2026):**
> "bugünün işini hallet pushla"

Sonuç: Durum makinesi, iş kuralları, öğrenci ve akademisyen onay ekranları üretildi. 25 durum çiftinin
tamamı birim testle, aynı slota iki paralel istek (201/409) ve aynı öğrencinin üç paralel isteği
(sınır aşılmıyor) gerçek PostgreSQL üzerinde entegrasyon testiyle doğrulandı.

**6. gün — bekleme listesi, `.ics` ve panel (Claude Code, 28.12.2026):**
> "bugünün işini tamamla ve pushla"

Sonuç: İptalde sıradaki öğrenciye otomatik atama ve bildirim, `.ics` indirme ve Chart.js paneli üretildi.
İptal ile aynı anda gelen randevu ve sıraya girme istekleri gerçek PostgreSQL üzerinde paralel testle
denendi. Panel ve öğrenci sayfası demo verisiyle açılıp ekran görüntüsünden kontrol edildi. Chart.js
`integrity` değeri iki ayrı CDN'den indirilen dosyadan hesaplandı.

**7. gün — hata taraması ve test raporu (Claude Code, 29.12.2026):**
> "bugünün işini yap ve pushla"

Sonuç: Kod baştan okunarak hata adayları çıkarıldı, her aday önce başarısız olan bir testle yeniden üretildi,
sonra düzeltildi. Paralel stres denemesi testlerin görmediği bir deadlock'u ortaya çıkardı. Beş hata
düzeltildi, test raporu gerçek sonuçlarla yazıldı (bkz. `04_TEST_REPORT.md`).

## YZ Hataları ve İnsan Müdahalesi
| Tarih | Ne üretildi? | Nasıl fark edildi? | Nasıl düzeltildi? |
| --- | --- | --- | --- |
| 12.12.2026 | README'yi Python ile düzenlerken `.venv\Scripts\activate` metni normal string içinde yazıldı; `\a` kaçış dizisi zil karakterine (`\x07`) dönüştü ve komut bozuldu. | `SyntaxWarning: invalid escape sequence` uyarısı ve `cat -A` çıktısında `^G` görüldü. | Satır elle düzeltildi; sonraki düzenlemeler doğrudan dosya düzenleme aracıyla yapıldı. |
| 12.12.2026 | `base.html` için HTMX CDN `integrity` (SRI) değeri YZ tarafından ezberden yazıldı. Yanlış olsaydı tarayıcı HTMX'i sessizce engellerdi. | Ezberden üretilen hash'lere güvenilmemesi kuralı gereği kontrol edildi. | Dosya `curl` ile indirilip `openssl dgst -sha384` ile hash hesaplandı; değer eşleşti, URL açık dosya yoluna (`/dist/htmx.min.js`) çevrildi. |
| 28.12.2026 | İptalde atama kodu bekleme kaydını kilitlemeden okuyordu; tam o sırada sıradan çıkan öğrenciye yine de randevu atanabilirdi. | Commit öncesinde Claude Code'un kendi kodunu incelemesinde görüldü; bu yarışı deneyen bir test yoktu. | Kayıtlar `FOR UPDATE` ile okunacak şekilde düzeltildi. |
| 26.12.2026 | YZ'nin yazdığı takvim eşitlemesi, her sayfa açılışında hocanın tüm gelecek slotlarını kilitliyordu; süren iptal ve randevu istekleriyle deadlock oluşabiliyordu. | 29.12.2026'da Claude Code'un paralel stres denemesinde görüldü; `main` kodunda da tekrarlandığı doğrulandı. | İlk düzeltme (yalnızca kapanan slotları kilitlemek) yetmedi, deneme yine deadlock verdi. PostgreSQL logundaki kilit zinciri okunup `SKIP LOCKED` kullanıldı; sonraki iki koşu temiz geçti. |
| 26.12.2026 | Aynı kod, yalnızca iptal edilmiş randevusu olan eski slotu dolu gibi görüp yerine yeni slot açmıyordu. Şablon geri alınınca da dolu bir randevuyla çakışan slotu açık sayıyordu. | 29.12.2026'da kod incelemesinde fark edildi, iki testle yeniden üretildi. | Açık slot hesabı tek fonksiyonda (`_open_times`) toplandı; liste, randevu alma ve eşitleme aynı kuralı kullanıyor. |
