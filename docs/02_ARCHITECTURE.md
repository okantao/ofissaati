# Sistem Mimarisi ve Tasarım — OfisSaati

## Sistem Mimarisi
```mermaid
graph LR
    Browser[Tarayıcı<br/>HTML + HTMX] -->|HTTPS| MW[İstek logu<br/>observability.py]
    subgraph Render[Render - Docker container]
        MW --> R[routers/<br/>doğrulama, rol kontrolü]
        R --> S[services/<br/>iş kuralları]
        R --> T[templates/<br/>Jinja2]
        S --> M[models/<br/>SQLAlchemy]
    end
    M --> DB[(PostgreSQL<br/>Neon)]
    GH[GitHub main] -.->|push ile otomatik yayın| Render
```

- **`routers/`** isteği doğrular, servisi çağırır, yanıtı döner; iş kuralı içermez.
- **`services/`** iş kurallarını ve durum geçişlerini tutar; hataları `AppError` olarak fırlatır.
- **`models/`** tabloları ve veritabanı kısıtlarını tanımlar. Şema yalnızca `migrations/` altındaki
  Alembic migration'larıyla değişir; container her açılışta `alembic upgrade head` çalıştırır.

### Randevu durum diyagramı
```mermaid
stateDiagram-v2
    [*] --> PENDING: manuel onay
    [*] --> CONFIRMED: otomatik onay (auto_confirm)
    PENDING --> CONFIRMED: akademisyen onaylar
    PENDING --> CANCELLED: iptal
    CONFIRMED --> CANCELLED: iptal
    CONFIRMED --> COMPLETED: geldi
    CONFIRMED --> NO_SHOW: gelmedi
    COMPLETED --> [*]
    NO_SHOW --> [*]
    CANCELLED --> [*]
```

Diyagramda olmayan her geçiş `InvalidTransition` hatasıdır (422 `INVALID_TRANSITION`). Durum yalnızca
`services/appointments.py` içindeki `transition` fonksiyonuyla değişir.

**Randevu alırken eşzamanlılık:** Slot çakışmasını kısmi unique index engeller. Öğrenci satırı
kilitlenir, böylece aynı öğrencinin paralel istekleri 2 aktif randevu sınırını aşamaz. Slot satırına
alınan paylaşımlı kilit, takvim eşitlemesinin slotu o sırada silmesini önler. Eşitleme bu kilidi beklemez
(`SKIP LOCKED`): işlemdeki slotu kullanımda sayıp korur, gerekiyorsa sonraki eşitlemede kaldırır. Böylece
sayfa açılışları süren randevu ve iptallerle deadlock'a girmez.

**İptal ve bekleme listesi:** İptal, sıradaki uygun öğrenciye atama ve bildirim tek transaction'dadır.
Slot satırının kilidi, sıraya girme ile iptali sıraya koyar; böylece kimse boşalmış bir slotu beklemez.
Sıradaki öğrencilerin satırları iptal yazılmadan önce ve id sırasıyla kilitlenir; bu, paralel randevu
istekleri ve iptallerle karşılıklı beklemeyi (deadlock) önler ve 2 aktif randevu sınırını korur.

## Veritabanı Şeması (ERD)
```mermaid
erDiagram
    users ||--o| academic_profiles : "ayarları"
    users ||--o{ availability_templates : "akademisyen tanımlar"
    users ||--o{ time_offs : "akademisyen izni"
    users ||--o{ slots : "akademisyenin"
    users ||--o{ appointments : "öğrenci alır"
    users ||--o{ waitlist_entries : "öğrenci bekler"
    users ||--o{ notifications : "alır"
    slots ||--o{ appointments : "en fazla 1 aktif"
    slots ||--o{ waitlist_entries : "sırası"
    appointments |o--o{ notifications : "hakkında"

    users {
        int id PK
        varchar email UK "küçük harf"
        varchar password_hash
        varchar full_name
        varchar role "student, academic, admin"
        timestamptz banned_until "null: ceza yok"
        timestamptz created_at
    }
    academic_profiles {
        int user_id PK, FK
        boolean auto_confirm
    }
    availability_templates {
        int id PK
        int academic_id FK
        int weekday "0 = Pazartesi"
        time start_time "İstanbul saati"
        time end_time
        int slot_minutes
    }
    time_offs {
        int id PK
        int academic_id FK
        date day
    }
    holidays {
        int id PK
        date day UK
        varchar name
    }
    slots {
        int id PK
        int academic_id FK
        timestamptz starts_at
        timestamptz ends_at
    }
    appointments {
        int id PK
        int slot_id FK
        int student_id FK
        varchar status
        timestamptz created_at
    }
    waitlist_entries {
        int id PK "sıra"
        int slot_id FK
        int student_id FK
        timestamptz created_at
    }
    notifications {
        int id PK
        int user_id FK
        int appointment_id FK "null olabilir"
        varchar message
        timestamptz read_at
        timestamptz created_at
    }
```

**Veritabanında zorlanan kurallar**

| Kısıt | Ne sağlar? |
| --- | --- |
| `uq_appointments_active_slot` — `UNIQUE (slot_id) WHERE status IN ('PENDING','CONFIRMED')` | Bir slotta en fazla bir aktif randevu; iptal edilen randevu slotu yeniden açar |
| `uq_slots_academic_id_starts_at` | Şablondan tekrar üretim aynı slotu ikinci kez eklemez |
| `uq_waitlist_entries_slot_id_student_id` | Öğrenci aynı slotun sırasına bir kez girer |
| `uq_time_offs_academic_id_day`, `uq_holidays_day` | Aynı gün iki kez izin/tatil girilmez |
| `ck_users_email_lowercase` + `uq_users_email` | Aynı e-posta farklı harf büyüklüğüyle ikinci kez kaydedilmez |
| `ck_*_time_order`, `weekday_range`, `slot_minutes_positive` | Anlamsız zaman aralıkları reddedilir |

- Zaman noktaları `timestamptz` (UTC) tutulur. Şablondaki `start_time`/`end_time` haftalık tekrar
  eden duvar saatidir (`Europe/Istanbul`), UTC'ye slot üretilirken çevrilir.
- Kullanıcının rolü (ör. randevuyu alanın öğrenci olması) yabancı anahtarla değil servis katmanında
  denetlenir.

## API Özeti
| Yöntem | Yol | Rol | Açıklama |
| --- | --- | --- | --- |
| GET | `/health` | herkes | `SELECT 1` ile DB kontrolü; 200 `{"status":"ok","db":"ok"}` veya 503 |
| GET | `/` | herkes | Girişliyse rolün sayfasına, değilse `/login`'e 303 yönlendirir |
| GET | `/login` | herkes | Giriş sayfası; girişliyse `/` adresine 303 |
| POST | `/auth/login` | herkes | Form: `email`, `password`; 204 + cookie + `HX-Redirect`, hatada 401 `INVALID_CREDENTIALS` |
| POST | `/auth/logout` | herkes | Cookie'yi siler; 204 + `HX-Redirect: /login` |
| GET | `/student` | student | Okunmamış bildirimler, öğrencinin kendi randevuları, bekleme listesi ve akademisyen seçimi |
| GET | `/student/slots?academic_id=` | student | Akademisyenin boş ve dolu slotları (dolu olanın sırasına girilir); ufka giren günlerin slotlarını açar, akademisyen yoksa 404 |
| POST | `/student/appointments` | student | Form: `slot_id`; 201 + randevu listesi, dolu slot 409 `SLOT_TAKEN`, kapalı slot 404, kural ihlali 422 `ACTIVE_LIMIT_REACHED` / `STUDENT_BANNED` |
| POST | `/student/appointments/{id}/cancel` | student | 200 + randevu listesi; 422 `CANCEL_DEADLINE_PASSED` / `INVALID_TRANSITION`, başkasının randevusu 404 |
| GET | `/student/appointments/{id}/calendar.ics` | student | `text/calendar` dosyası; aktif olmayan randevu 422, başkasının randevusu 404 |
| POST | `/student/slots/{id}/waitlist` | student | 201 + randevu ve bekleme listesi; boş slot 422, kapalı slot 404, ikinci kayıt veya kendi randevusu 409 `DUPLICATE`, ceza 422 `STUDENT_BANNED` |
| DELETE | `/student/waitlist/{id}` | student | 200 + randevu ve bekleme listesi; başkasının kaydı veya olmayan kayıt 404 |
| POST | `/student/notifications/{id}/read` | student | 200 + okunmamış bildirimler; başkasının bildirimi 404 |
| GET | `/academic/panel` | academic | Doluluk, gelmeme oranı ve yoğun saatler (Chart.js); son 30 gün + önümüzdeki 14 gün |
| GET | `/academic` | academic | Aktif randevular, onay modu, haftalık şablon, izin günleri ve önümüzdeki 14 günün slotları; ufka giren günlerin slotlarını açar |
| POST | `/academic/templates` | academic | Form: `weekday` (0 = Pazartesi), `start_time`, `end_time`, `slot_minutes`; 201 + takvim, çakışan aralık 409 `TEMPLATE_OVERLAP` |
| DELETE | `/academic/templates/{id}` | academic | 200 + takvim; başkasının kaydı veya olmayan kayıt 404 |
| POST | `/academic/time-offs` | academic | Form: `day`; 201 + takvim, aynı gün 409 `DUPLICATE`, geçmiş gün 422 |
| DELETE | `/academic/time-offs/{id}` | academic | 200 + takvim; başkasının kaydı veya olmayan kayıt 404 |
| POST | `/academic/appointments/{id}/status` | academic | Form: `status` (`CONFIRMED`, `CANCELLED`, `COMPLETED`, `NO_SHOW`); 200 + randevu listesi, geçersiz geçiş 422, başkasının randevusu 404 |
| POST | `/academic/settings` | academic | Form: `auto_confirm` (true/false); 200 + randevu listesi |
| GET | `/admin` | admin | Kullanıcı listesi, hesap oluşturma formu ve resmî tatiller |
| POST | `/admin/holidays` | admin | Form: `day`, `name`; 201 + tatil listesi, aynı gün 409 `DUPLICATE`, geçmiş gün 422 |
| DELETE | `/admin/holidays/{id}` | admin | 200 + tatil listesi; olmayan kayıt 404 |
| POST | `/admin/users` | admin | Form: `email`, `full_name`, `role` (student/academic), `password`; 201 + tablo satırı, aynı e-posta 409 `DUPLICATE` |

Rol isteyen uçlar girişsiz istekte 401 `NOT_AUTHENTICATED`, yanlış rolde 403 `FORBIDDEN` döner. 401'de
`Accept: text/html` gönderen tarayıcı, JSON yerine (yine 401 koduyla) giriş formunu görür. Rol kontrolü
`src/app/dependencies.py` içindeki `require_role` ile yapılır.

Desteklenmeyen yöntem 405 `METHOD_NOT_ALLOWED` döner.

Tüm hata yanıtları `{"error": {"code": "...", "message": "..."}}` biçimindedir; kodlar `src/app/services/errors.py` içindedir.

## Mimari Kararlar (ADR)
### ADR-01: Veritabanı olarak PostgreSQL
- **Bağlam:** En kritik kural, bir slotta aynı anda tek aktif randevu olmasıdır. Uygulama içi "boş mu?"
  kontrolü iki paralel istekte yarış durumuna açıktır.
- **Karar:** PostgreSQL kullanılır; kural kısmi unique index ile veritabanında zorlanır. Kısıt ihlali
  `409 SLOT_TAKEN` olarak döner.
- **Alternatifler:** SQLite yazmaları sıraya koyar, gerçek eşzamanlılığı test ettirmez. MySQL kısmi
  index desteklemez, ek sütunla dolanmak gerekir.
- **Sonuç:** Çakışma koruması zamanlamadan bağımsızdır. Bedeli, testlerin gerçek PostgreSQL
  gerektirmesidir (CI'da servis container'ı).

### ADR-02: Kimlik doğrulama için HTTP-only cookie içinde JWT
- **Bağlam:** Arayüz sunucuda üretilir ve HTMX ile çalışır; üç rol vardır ve sunucu tek container'dır.
- **Karar:** Girişte `SECRET_KEY` ile imzalı, süreli bir JWT üretilir ve `HttpOnly`, `SameSite=Lax`,
  canlıda `Secure` cookie olarak verilir; ömrü `ACCESS_TOKEN_MINUTES = 120` dakikadır. Token yalnızca
  kullanıcı id'sini taşır, rol her istekte `users` tablosundan okunur. Şifreler argon2id ile hash'lenir.
- **Alternatifler:** `localStorage` + `Authorization` başlığı XSS'te token'ı açığa çıkarır ve HTMX
  isteklerine ek kod ister. Sunucu tarafı oturum tablosu, süresi dolan kayıtlar için
  temizlik işi getirir.
- **Sonuç:** Tarayıcı cookie'yi kendisi taşır, JavaScript okuyamaz. Bedeli, verilmiş bir token'ın
  süresi dolmadan sunucudan iptal edilememesidir; bu yüzden ömrü kısa tutulur. İstek başına bir
  kullanıcı sorgusu karşılığında silinen hesap ve rol değişikliği hemen etkili olur.

### ADR-03: Arayüz için Jinja2 + HTMX (ayrı SPA yok)
- **Bağlam:** Ekranlar form ve liste ağırlıklıdır; takvim dardır ve proje tek kişiyle yürür.
- **Karar:** HTML sunucuda Jinja2 ile üretilir, kısmi güncellemeler HTMX ile yapılır.
- **Alternatifler:** React/Vue ayrı bir derleme hattı, ikinci bir dağıtım ve CORS/oturum yönetimi ister.
- **Sonuç:** Tek depo, tek container, tek dağıtım. Bedeli, çok etkileşimli ekranların sınırlı
  kalmasıdır; panel grafikleri için yalnızca Chart.js eklenir.

### ADR-04: Slotlar zamanlanmış iş olmadan, 14 günlük ufukla tabloya yazılır
- **Bağlam:** Randevu ve bekleme listesi `slots` satırına bağlanır, çakışma kısıtı da bu satıra dayanır;
  slotların veritabanında bulunması gerekir. Ücretsiz Render servisi uyuduğu için güvenilir bir
  zamanlanmış iş yoktur.
- **Karar:** Saf `generate_slots` fonksiyonu istenen slotları hesaplar, `services/schedule.py` bunları
  tabloyla eşitler. Eşitleme; şablon, izin veya tatil değişince ve takvim sayfası açılınca çalışır.
  Aynı akademisyenin takvimini değiştiren istekler satır kilidiyle sıraya girer.
- **Alternatifler:** Slotları kaydetmeden her istekte hesaplamak, kısmi unique index'in bağlanacağı
  satırı ortadan kaldırır. Harici cron ek bir servis ve gizli anahtar ister.
- **Sonuç:** Ek altyapı gerekmez. Bedeli, sayfa açılışında bir yazma işlemi olmasıdır. Randevusu veya
  bekleyeni olan slot şablon değişse de silinmez.
