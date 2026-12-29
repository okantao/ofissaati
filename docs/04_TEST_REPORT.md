# Test ve Kalite Güvencesi Raporu

> Son güncelleme: 29.12.2026

## Test Stratejisi
Hatanın en pahalı olduğu yerler önce test edilir: slot çakışması, randevu durum geçişleri, iş kuralları
ve rol yetkileri.

| Katman | Ne test edilir? | Nasıl? |
| --- | --- | --- |
| Birim (`tests/unit/`) | 25 durum çiftinin tamamı, iş kuralı sınırları, saf slot üretimi, `.ics` biçimi, panel hesapları, şifre ve token | Veritabanı yok, `now` parametreyle verilir |
| Entegrasyon (`tests/integration/`) | Her uç nokta için başarılı durum + en az bir hata; üç rolün sayfa erişimi; migration ileri/geri; veritabanı kısıtları | HTTP istemcisi + gerçek PostgreSQL |
| Eşzamanlılık (`test_booking_concurrency.py`) | Aynı slota iki paralel istek, aktif randevu sınırı, iptal sırasında randevu alma ve sıraya girme, takvim eşitlemesinin kilitleri | Ayrı bağlantılarla gerçek PostgreSQL |

- **SQLite kullanılmaz:** Çakışma kuralı PostgreSQL'in kısmi unique index'ine ve satır kilitlerine dayanır.
- **Saat sabittir:** Zamana bağlı testler `services/clock.py` yerine sabit bir `now` kullanır; sonuç
  testin çalıştığı güne veya saate bağlı değildir.
- **Testler birbirini etkilemez:** Her test kendi transaction'ında çalışır ve geri alınır. Eşzamanlılık
  testleri veriyi commit etmek zorundadır, sonunda tabloları temizler.

**Zorunlu senaryo:** `test_two_students_same_slot_one_wins`, aynı slota giden iki paralel isteğin birinin
`201`, diğerinin `409 SLOT_TAKEN` döndüğünü doğrular.

## Çalıştırma Komutları
```bash
ruff check . && ruff format --check .
pytest -q
pytest tests/unit -q        # veritabanı gerektirmez
```
Entegrasyon testleri `ofissaati_test` veritabanını ister (kurulum: `README.md` → Lint ve test). CI'da
`REQUIRE_DB=1` ayarlıdır; veritabanı yoksa testler atlanmaz, başarısız olur.

## Test Sonuçları
29.12.2026, Python 3.11, PostgreSQL 17 (yerel); CI aynı testleri PostgreSQL 16 ile çalıştırır.

| | Test sayısı | Geçen | Başarısız | Atlanan |
| --- | --- | --- | --- | --- |
| Birim | 99 | 99 | 0 | 0 |
| Entegrasyon | 129 | 129 | 0 | 0 |
| **Toplam** | **228** | **228** | **0** | **0** |

Ruff lint ve format kontrolü temizdir. CI koşuları: <https://github.com/okantao/ofissaati/actions>

### 29 Aralık hata taraması
Kod incelemesi ve stres denemesiyle bulunan hatalar. İlk dördü düzeltmeden önce başarısız olan bir testle
yeniden üretildi; hepsinin regresyon testi vardır.

| Hata | Etkisi | Düzeltme |
| --- | --- | --- |
| İptal edilmiş randevusu olan eski slot, görüşme süresi değişince aynı saate yeni slot açılmasını engelliyordu | Hocanın o saati randevuya kapalı kalıyordu | Yalnızca kullanımdaki slot yeni slotu engeller |
| Şablon eski hâline dönünce, dolu bir randevuyla çakışan eski slot yeniden açık sayılıyordu | Hocaya çakışan iki randevu verilebilirdi | Açık slot hesabı kullanımdaki slotlarla çakışanları dışlar |
| Metin alanında NUL karakteri `500` döndürüyordu (girişte de) | Geçersiz girdi sunucu hatası gibi görünüyordu | `422 VALIDATION_ERROR` |
| Yanlış HTTP yöntemi `INTERNAL_ERROR` kodu ve İngilizce mesaj döndürüyordu | Hata sözleşmesine aykırıydı | `405 METHOD_NOT_ALLOWED`, Türkçe mesaj |
| Takvim eşitlemesi, süren iptal ve randevu istekleriyle deadlock'a girebiliyordu | Yoğun kullanımda seyrek `500` | Eşitleme işlemdeki slotu beklemez, atlar (`SKIP LOCKED`) |

**Stres denemesi:** 8 iş parçacığı 25 saniye boyunca aynı hocanın takviminde şablon değiştirdi, randevu aldı,
iptal etti ve sıraya girdi. `main` kodunda 2 deadlock görüldü. Düzeltmeden sonra iki ayrı koşuda deadlock ve
çakışan aktif randevu görülmedi. Bu deneme tek seferliktir, CI'da çalışmaz.

### Canlı ortam kontrolü (29.12.2026, bu düzeltmeler yayına girmeden önce)
| Kontrol | Sonuç |
| --- | --- |
| `GET /health` | `200 {"status":"ok","db":"ok"}`; uykudan uyanırken 27,5 sn, sonrasında 1 sn'nin altında |
| `GET /login` ve statik dosyalar | `200`; CSS/JS içeriği `main` ile aynı |
| Girişsiz `/student`, `/academic/panel`, `/admin` | `401 NOT_AUTHENTICATED` |
| Hatalı şifre, olmayan sayfa | `401 INVALID_CREDENTIALS`, `404 NOT_FOUND` |

Düzeltmeler yayına girdikten sonra aynı gün tekrar bakıldı: `/health` `200`, NUL karakterli giriş `422`,
yanlış HTTP yöntemi `405 METHOD_NOT_ALLOWED` döndü.

Giriş gerektiren akışlar bu kontrolde canlıda denenmedi. Aynı kod yerelde çalıştırılıp Chrome'da elle
denendi: slot açma, dolu slot hatası, bekleme listesinden otomatik atama ve bildirim, iptal, onay, panel
grafiği ve sekreterin hesap açması beklendiği gibi çalıştı.

## Bilinen Kısıtlar
- **Tarayıcı testi yok:** HTMX etkileşimleri ve Chart.js grafikleri otomatik test edilmez, elle kontrol
  edilir. İleride Playwright ile giriş → randevu → iptal akışı eklenebilir.
- **Kapsam (coverage) ve yük ölçümü yok:** Ücretsiz Render servisinin kaç eşzamanlı kullanıcıyı
  kaldırdığı ölçülmedi.
- **Soğuk başlangıç:** Render servisi uykudayken ilk istek 30–60 sn sürebilir.
- **Sonucu işaretlenmeyen görüşme:** Akademisyen "geldi/gelmedi" işaretlemezse randevu aktif sayılmaya
  devam eder ve öğrencinin 2 randevuluk sınırından yer.
- **Panel:** Şablon değişince yerini yeni slotlara bırakan, yalnızca iptal edilmiş randevusu olan eski slot
  silinmez; günü geçince doluluk oranında boş slot olarak sayılır.
- **Bildirimler yalnızca uygulama içindedir;** e-posta gönderimi MVP dışında kaldı.
