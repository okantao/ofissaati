# Yapay Zeka Kullanım ve Hata Günlüğü

## Kullanılan YZ Araçları
| Araç | Kullanım amacı |
| --- | --- |
| Claude Code | İskelet, doküman taslakları, kod ve test üretimi |

## Başarılı Prompt Örnekleri
**1. hafta — iskelet (Kişi 2, Claude Code):**
> "İki kişi olarak ofis saati projesini yapacağız, ben Kişi B'yi alacağım. Doğru iskeleti oluştur,
> birinci haftayı tamamla ve pushla." (+ ders notebook'u ve yol haritası PDF'i bağlam olarak verildi)

Sonuç: Zorunlu dizin yapısı, 01_PRD.md, CI (Ruff + pytest + PostgreSQL servisi), Dockerfile,
docker-compose, `/health`, ortak hata gövdesi, JSON istek logu ve Jinja2 + HTMX giriş sayfası;
her biri ayrı dalda, testleriyle birlikte. `CLAUDE.md` bağlamı sayesinde hata gövdesi, `config.py`
sabitleri ve test kuralları ilk denemede doğru üretildi.

## YZ Hataları ve İnsan Müdahalesi
| Tarih | Ne üretildi? | Nasıl fark edildi? | Nasıl düzeltildi? |
| --- | --- | --- | --- |
| 12.12.2026 | README'yi Python ile düzenlerken `.venv\Scripts\activate` metni normal string içinde yazıldı; `\a` kaçış dizisi zil karakterine (`\x07`) dönüştü ve komut bozuldu. | `SyntaxWarning: invalid escape sequence` uyarısı ve `cat -A` çıktısında `^G` görüldü. | Satır elle düzeltildi; sonraki düzenlemeler doğrudan dosya düzenleme aracıyla yapıldı. |
| 12.12.2026 | `base.html` için HTMX CDN `integrity` (SRI) değeri YZ tarafından ezberden yazıldı. Yanlış olsaydı tarayıcı HTMX'i sessizce engellerdi. | Ezberden üretilen hash'lere güvenilmemesi kuralı gereği kontrol edildi. | Dosya `curl` ile indirilip `openssl dgst -sha384` ile hash hesaplandı; değer eşleşti, URL açık dosya yoluna (`/dist/htmx.min.js`) çevrildi. |
