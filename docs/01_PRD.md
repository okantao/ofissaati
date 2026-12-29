# Ürün Gereksinim Dokümanı (PRD) — OfisSaati

> Sürüm 1.0 · Aralık 2026 · Kural değişiklikleri önce bu dokümana işlenir
> (bkz. `CLAUDE.md` → Alan kuralları).

## Problem
Akademisyenlerin görüşme (ofis) saatleri bugün kapıya asılan kâğıtlar, e-posta trafiği ve
"uğrayın, bakarız" usulüyle yürüyor. Bunun sonuçları:

- **Belirsizlik:** Öğrenci, hocanın hangi saatte gerçekten müsait olduğunu bilmiyor; boşuna
  gelip kapıda bekliyor.
- **Çakışma:** Aynı saate birden fazla öğrenci geliyor ya da e-postayla iki kişiye aynı saat
  veriliyor.
- **Boşa giden saatler:** Randevu alıp gelmeyen öğrenciler slotu boşa harcıyor; iptal edilen
  saat başka bir öğrenciye geçmiyor.
- **Görünürlük yok:** Akademisyen ve bölüm sekreteri, görüşme yoğunluğunu ve gelmeme oranını
  ölçemiyor.

OfisSaati, akademisyenin haftalık müsaitliğini bir kez tanımlamasını, öğrencinin boş slotu
çakışmasız biçimde ayırtmasını ve iptal edilen slotların bekleme listesine otomatik
devredilmesini sağlar.

## Hedef Kitle
| Rol | Kod adı | Kim? | Temel ihtiyacı |
| --- | --- | --- | --- |
| Öğrenci | `student` | Lisans/lisansüstü öğrenciler | Hızlıca boş saat bulmak, randevu almak, gerekirse iptal etmek |
| Akademisyen | `academic` | Öğretim üyeleri ve görevlileri | Müsaitliğini bir kez tanımlamak, randevuları onaylamak, gelmeyenleri işaretlemek |
| Bölüm sekreteri | `admin` | Bölüm idari personeli | Kullanıcıları ve resmî tatilleri yönetmek, genel kullanımı izlemek |

Kullanım ortamı: masaüstü ve mobil tarayıcı (duyarlı arayüz). Saat dilimi `Europe/Istanbul`.

## Kullanıcı Hikayeleri

### Öğrenci
- **US-01** Bir öğrenci olarak e-posta ve şifremle giriş yapmak istiyorum; böylece randevularım
  yalnızca bana görünür.
  - *Kabul:* Hatalı giriş 401 döner ve Türkçe hata mesajı gösterilir; oturum HTTP-only cookie'de
    tutulur.
- **US-02** Bir öğrenci olarak akademisyen listesinden birini seçip önümüzdeki günlerin boş
  slotlarını görmek istiyorum; böylece uygun saati bulurum.
  - *Kabul:* Tatil ve hocanın izin günlerinde slot listelenmez; saatler İstanbul saatiyle gösterilir.
- **US-03** Bir öğrenci olarak boş bir slottan randevu almak istiyorum; böylece görüşme saatim
  kesinleşir.
  - *Kabul:* Başarılı istek 201 döner. Slot o anda başkası tarafından alındıysa 409 `SLOT_TAKEN`
    döner. Hoca otomatik onay kullanıyorsa randevu doğrudan `CONFIRMED`, değilse `PENDING` olur.
- **US-04** Bir öğrenci olarak aynı anda en fazla 2 aktif randevum olmasını istiyorum (sistem
  kuralı); böylece slotlar adil dağılır.
  - *Kabul:* 3. aktif randevu denemesi 422 `ACTIVE_LIMIT_REACHED` döner.
- **US-05** Bir öğrenci olarak randevumu iptal etmek istiyorum; böylece slot başkasına açılır.
  - *Kabul:* Randevuya 2 saatten az kaldıysa iptal 422 `CANCEL_DEADLINE_PASSED` ile reddedilir. Bu sınır
    öğrencinin iptali içindir, akademisyeni bağlamaz (US-10).
- **US-06** Bir öğrenci olarak dolu bir slot için bekleme listesine girmek istiyorum; böylece
  slot boşalırsa otomatik olarak bana atanır.
  - *Kabul:* İptal anında slot, aynı transaction içinde sıradaki öğrenciye atanır ve bildirim
    oluşturulur. Atama da randevu alma kurallarına uyar: cezalı veya 2 aktif randevusu olan öğrenci
    atlanır, sıradaki kaydı durur. Atanan randevu, hocanın onay moduna göre `CONFIRMED` veya
    `PENDING` olur.
  - *Kabul:* Yalnızca dolu ve takvimde açık slotun sırasına girilir (boş slot 422, kapalı slot 404,
    ikinci kayıt 409 `DUPLICATE`, cezalı öğrenci 422 `STUDENT_BANNED`). Slot iptal anında izin veya
    tatil gününe denk geliyorsa ya da saati geçmişse kimseye atanmaz.
  - *Kabul:* Görüşmeye 2 saatten az kala boşalan slot otomatik atanmaz; öğrenci iptal edemeyeceği bir
    randevuyu habersizce almamalıdır. Slot boş kalır ve isteyen öğrenci kendisi alabilir.
- **US-07** Bir öğrenci olarak randevumu `.ics` dosyası olarak indirmek istiyorum; böylece kendi
  takvimime ekleyebilirim.
  - *Kabul:* Yalnızca öğrencinin kendi aktif randevusu indirilir; onay bekleyen randevu takvimde
    "kesinleşmemiş" (`TENTATIVE`) görünür.

### Akademisyen
- **US-08** Bir akademisyen olarak haftalık şablon tanımlamak istiyorum (gün, başlangıç–bitiş,
  slot süresi); böylece slotlar her hafta otomatik üretilir.
  - *Kabul:* Aynı gün içinde çakışan ikinci aralık 409 `TEMPLATE_OVERLAP` döner. Şablon, izin veya
    tatil değişince kullanılmamış gelecek slotlar yeniden düzenlenir; randevusu veya bekleyeni olan
    slot silinmez ve onunla çakışan yeni slot açılmaz. Yalnızca iptal edilmiş randevusu olan eski slot
    yeni slotları engellemez.
- **US-09** Bir akademisyen olarak izin günleri eklemek istiyorum; böylece o günlerde slot
  açılmaz.
- **US-10** Bir akademisyen olarak otomatik veya manuel onay seçmek, manuel modda bekleyen
  randevuları onaylamak istiyorum.
  - *Kabul:* Yalnızca saati gelmemiş randevu onaylanır. Akademisyen, onaylı randevuyu görüşme
    başlayana kadar iptal edebilir; onaysız kalan isteği saati geçse de iptal edebilir. Onay modunun
    değişmesi mevcut randevuları etkilemez.
- **US-11** Bir akademisyen olarak geçmiş randevuları "geldi" (`COMPLETED`) veya "gelmedi"
  (`NO_SHOW`) olarak işaretlemek istiyorum.
  - *Kabul:* 3 kez `NO_SHOW` alan öğrenci 7 gün boyunca randevu alamaz (422 `STUDENT_BANNED`).
    Ceza her 3. gelmemede yeniden verilir. Sonuç, görüşme saati başlamadan işaretlenemez.
- **US-12** Bir akademisyen olarak panelde doluluk oranı, yoğun saatler ve gelmeme oranını grafikle
  görmek istiyorum.
  - *Kabul:* Panel son 30 günü ve önümüzdeki 14 günü kapsar. Doluluk = iptal edilmemiş randevusu olan
    slot / tüm slotlar. Gelmeme oranı = `NO_SHOW` / (`COMPLETED` + `NO_SHOW`). Hesaplanacak veri yoksa
    oran yerine "—" gösterilir.

### Bölüm sekreteri
- **US-13** Bir bölüm sekreteri olarak resmî tatilleri tanımlamak istiyorum; böylece hiçbir hocanın
  takviminde tatil günü slot açılmaz.
- **US-14** Bir bölüm sekreteri olarak kullanıcı (öğrenci/akademisyen) hesabı oluşturmak istiyorum.

## MVP Kapsamı
MVP, 30 Aralık 2026 teslimine kadar canlıda çalışacak özelliklerdir.

| # | Özellik | Hikaye | Öncelik |
| --- | --- | --- | --- |
| 1 | JWT (HTTP-only cookie) ile giriş/çıkış ve 3 rol | US-01, US-14 | Zorunlu |
| 2 | Haftalık müsaitlik şablonu + saf slot üretimi (tatil/izin atlama) | US-02, US-08, US-09, US-13 | Zorunlu |
| 3 | Randevu alma; DB seviyesinde çakışma engeli (kısmi unique index → 409) | US-03 | Zorunlu |
| 4 | Durum makinesi: `PENDING → CONFIRMED → COMPLETED \| NO_SHOW`, `PENDING \| CONFIRMED → CANCELLED` | US-03, US-10, US-11 | Zorunlu |
| 5 | İş kuralları: 2 aktif randevu, 2 saat iptal sınırı, 3 gelmeme → 7 gün ceza, otomatik/manuel onay | US-04, US-05, US-10, US-11 | Zorunlu |
| 6 | Bekleme listesi + iptalde otomatik atama | US-06 | Zorunlu |
| 7 | Hoca paneli (Chart.js) | US-12 | Zorunlu |
| 8 | `.ics` dışa aktarma | US-07 | Zorunlu |
| 9 | `GET /health` (DB kontrolü), yapılandırılmış istek logu | — | Zorunlu |
| 10 | E-posta bildirimleri (onay, iptal, yer açıldı) | US-06 | Vakit kalırsa |

**İş kuralı sabitleri** (`src/app/config.py`):

| Sabit | Değer | Anlamı |
| --- | --- | --- |
| `MAX_ACTIVE_APPOINTMENTS` | 2 | Öğrenci başına `PENDING` + `CONFIRMED` randevu üst sınırı |
| `CANCEL_DEADLINE_HOURS` | 2 | Randevuya bu kadar saatten az kala iptal edilemez |
| `NO_SHOW_LIMIT` | 3 | Bu sayıda gelmeme cezayı tetikler |
| `BAN_DAYS` | 7 | Ceza süresi (gün) |
| `SLOT_HORIZON_DAYS` | 14 | Bugün dahil kaç günün slotlarının açık tutulacağı |
| `STATS_PAST_DAYS` | 30 | Hoca panelinin geriye dönük kapsadığı gün sayısı |
| `SLOT_MINUTES_MIN` / `SLOT_MINUTES_MAX` | 5 / 120 | Bir görüşmenin süre sınırları (dakika) |

**Başarı ölçütleri**
- Aynı slota gelen iki paralel istekten tam olarak biri 201, diğeri 409 döner (otomatik test).
- Canlı URL ve `/health` başka bir cihazdan erişilebilir; CI her PR'da yeşil.
- Öğrenci, girişten randevu almaya kadar olan akışı 1 dakikadan kısa sürede tamamlar.

**Fonksiyonel olmayan gereksinimler**
- Tüm zamanlar veritabanında UTC (`timestamptz`), arayüzde `Europe/Istanbul`.
- Hata gövdesi tek biçimdedir: `{"error": {"code": "...", "message": "..."}}`; mesajlar Türkçedir.
- Şifreler bcrypt/argon2 ile saklanır; gizli anahtarlar yalnızca ortam değişkenlerindedir.
- Her endpoint rol kontrolü yapar; öğrenci yalnızca kendi randevularını görür.

## Kapsam Dışı
- Mobil uygulama (iOS/Android) — duyarlı web arayüzü yeterlidir.
- SMS bildirimi.
- Google Calendar / Outlook senkronizasyonu (yalnızca `.ics` dışa aktarma vardır).
- Video görüşme entegrasyonu (Zoom, Meet vb.).
- Ayrı bir SPA (React/Vue) — arayüz Jinja2 + HTMX ile sunucu tarafında üretilir.
- Üniversite SSO / LDAP entegrasyonu ve öğrenci bilgi sistemiyle veri senkronizasyonu.
- Çok dilli arayüz (yalnızca Türkçe).
- Ödeme, oda/mekân rezervasyonu, grup görüşmeleri.
