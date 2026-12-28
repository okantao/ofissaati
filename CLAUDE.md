# CLAUDE.md — OfisSaati

Bu dosya, bu depoda çalışan YZ kodlama asistanları (Claude Code, Cursor, Copilot vb.) için proje kurallarını tanımlar. Kod üretmeden önce bu dosyayı ve `docs/` altındaki dokümanları oku.

## Proje

**OfisSaati**, akademisyenlerin görüşme saatlerini yönettiği ve öğrencilerin randevu aldığı bir web uygulamasıdır.

- **Roller:** `student` (öğrenci), `academic` (akademisyen), `admin` (bölüm sekreteri)
- **Ayrıntılı gereksinimler:** `docs/01_PRD.md`
- **Mimari, ERD, durum diyagramı ve ADR'ler:** `docs/02_ARCHITECTURE.md`

Bu bir ders projesidir ve otomatik bir değerlendirme hattı tarafından okunur. **Zorunlu dizin yapısı ve dosya adları değiştirilmez.**

## Teknoloji yığını

- Python 3.11, FastAPI, SQLAlchemy 2.x, Alembic
- PostgreSQL (yerelde docker-compose, canlıda Neon/Supabase)
- Jinja2 şablonları + HTMX (ayrı bir frontend projesi yoktur), grafikler için Chart.js
- Kimlik doğrulama: JWT (HTTP-only cookie)
- Test: pytest + httpx, lint/format: Ruff
- Dağıtım: Docker → Render, CI: GitHub Actions

Yeni bir bağımlılık eklemeden önce gerekçesini PR açıklamasına yaz. Aynı işi yapan ikinci bir kütüphane ekleme.

## Dizin yapısı

```text
repo-root/
├── SUBMISSION.json  README.md  CLAUDE.md  AGENTS.md  Dockerfile  docker-compose.yml  .env.example
├── .github/workflows/ci.yml
├── docs/            # 01_PRD.md, 02_ARCHITECTURE.md, 03_AI_WORKFLOW.md, 04_TEST_REPORT.md
├── src/
│   └── app/
│       ├── main.py          # FastAPI uygulaması, /health
│       ├── config.py        # Ortam değişkenleri (pydantic-settings)
│       ├── db.py            # Engine ve session
│       ├── models/          # SQLAlchemy modelleri
│       ├── schemas/         # Pydantic şemaları
│       ├── services/        # İş mantığı (slot üretimi, durum makinesi, kurallar)
│       ├── routers/         # HTTP uç noktaları (ince katman)
│       ├── templates/       # Jinja2 + HTMX şablonları
│       └── static/
├── migrations/      # Alembic
└── tests/
    ├── unit/        # Saf fonksiyonlar, servisler
    └── integration/ # HTTP + gerçek PostgreSQL
```

- Tüm kaynak kod `src/`, tüm testler `tests/` altındadır.
- `routers/` yalnızca isteği doğrular, servisi çağırır ve yanıtı döner. **İş kuralı router'a yazılmaz**, `services/` altına yazılır.

## Komutlar

```bash
cp .env.example .env
docker compose up --build                      # Uygulama + PostgreSQL
docker compose run --rm app alembic upgrade head
ruff check . && ruff format --check .          # Lint
pytest -q                                      # Tüm testler
pytest tests/unit -q                           # Sadece birim testleri
```

Bir değişikliği bitirmeden önce **lint ve testleri çalıştır, ikisi de geçmeden işi bitmiş sayma.**

## Alan kuralları (değiştirmeden önce PRD'yi güncelle)

**Slot üretimi**
- Akademisyen haftalık bir şablon tanımlar (gün, başlangıç–bitiş, slot süresi).
- Slotlar bu şablondan üretilir. Resmî tatiller ve akademisyenin izin günleri atlanır.
- Üretim fonksiyonu saf bir fonksiyondur: veritabanına dokunmaz, girdi alıp slot listesi döner.

**Randevu durum makinesi**
- `PENDING → CONFIRMED → COMPLETED | NO_SHOW`
- `PENDING | CONFIRMED → CANCELLED`
- Başka bir geçiş `InvalidTransition` hatası fırlatır. Geçişler yalnızca `services/appointments.py` içindeki tek fonksiyondan yapılır; durum alanı başka yerde doğrudan atanmaz.

**İş kuralları**

Sabitler `config.py` içindedir, kod içine sayı gömme.
- Bir öğrencinin en fazla `MAX_ACTIVE_APPOINTMENTS = 2` aktif randevusu olabilir (`PENDING` veya `CONFIRMED`).
- İptal, randevudan en geç `CANCEL_DEADLINE_HOURS = 2` saat önce yapılabilir.
- `NO_SHOW_LIMIT = 3` kez gelmeyen öğrenci `BAN_DAYS = 7` gün randevu alamaz.
- Akademisyen otomatik onay (`auto_confirm`) ya da manuel onay seçer.

**Eşzamanlılık**
- Bir slotta aynı anda en fazla bir aktif randevu olabilir. Bu kural **veritabanı seviyesinde** (kısmi unique index) zorlanır, uygulama içi kontrol tek başına yeterli sayılmaz.
- Kısıt ihlali `409 Conflict` olarak döner.

**Bekleme listesi**
- Bir randevu iptal edilince slot, bekleme listesinde sıradaki öğrenciye aynı transaction içinde atanır ve bildirim gönderilir. Randevuya `CANCEL_DEADLINE_HOURS` saatten az kaldıysa atama yapılmaz, slot boş kalır.

**Zaman**
- Veritabanında tüm zamanlar UTC (`timestamptz`) tutulur. Arayüzde `Europe/Istanbul` saatine çevrilir.

## HTTP ve hata kuralları

- `401`: giriş yok, `403`: rol yetkisiz, `404`: kayıt yok, `409`: slot çakışması veya tekrar eden kayıt, `422`: doğrulama veya iş kuralı ihlali (limit, iptal süresi, ceza).
- Hata gövdesi her zaman şu yapıdadır: `{"error": {"code": "SLOT_TAKEN", "message": "..."}}`. Hata kodları `services/errors.py` içinde tanımlıdır.
- `GET /health`, veritabanına `SELECT 1` atar. Sağlıklıysa `200 {"status": "ok", "db": "ok"}`, değilse `503` döner.
- Her istek için yapılandırılmış log tutulur (yöntem, yol, durum, süre). Beklenmeyen hatalar stack trace ile loglanır; ancak kullanıcıya stack trace gösterilmez.

## Test kuralları

- **Her yeni endpoint için `tests/integration/` altında en az bir test** yazılır: başarılı durum + en az bir hata durumu.
- Her iş kuralı ve her durum geçişi için `tests/unit/` altında test yazılır.
- Eşzamanlılık testi gerçek PostgreSQL ile çalışır (SQLite kullanılmaz): aynı slota iki paralel istek atıldığında biri `201`, diğeri `409` dönmelidir.
- Zamana bağlı testlerde saat sabitlenir (`freezegun` veya enjekte edilen `now`). `datetime.now()` doğrudan çağrılmaz, `services/clock.py` kullanılır.
- Testi geçirmek için testi zayıflatma veya silme. Test yanlışsa nedenini PR açıklamasında belirt.

## Kod stili

- Ruff varsayılanları + `line-length = 100`. Tüm fonksiyonlarda tip ipuçları kullanılır.
- Kod içindeki isimler İngilizce, kullanıcıya görünen metinler Türkçe olur.
- Küçük ve tek amaçlı fonksiyonlar yaz. Kodun yaptığını tekrarlayan yorum yazma, "neden" sorusunu açıklayan yorum yaz.

## Güvenlik

- Gizli anahtarlar (DB URL, `SECRET_KEY`, SMTP şifresi) **asla koda veya repoya yazılmaz**, `.env` üzerinden okunur. Yeni bir değişken eklendiğinde `.env.example` de güncellenir.
- `.env` dosyasını okuma, yazdırma veya commit etme.
- Şifreler bcrypt/argon2 ile hash'lenir. SQL yalnızca ORM veya parametreli sorgularla yazılır.
- Her endpoint'te rol kontrolü bulunur. Bir öğrenci yalnızca kendi randevularını görebilir.

## Git süreci

- `main` korumalıdır. Değişiklikler `feature/<kisa-ad>`, `fix/<kisa-ad>` veya `docs/<kisa-ad>` dallarından PR ile gelir.
- Commit mesajları: `feat: ...`, `fix: ...`, `test: ...`, `docs: ...`, `chore: ...` (Conventional Commits).
- Küçük ve sık commit at. Her PR tek bir konuyu kapsar ve CI'dan yeşil geçer.
- Zorunlu dosyaları (`SUBMISSION.json`, `docs/*.md`, `ci.yml`, `Dockerfile`) silme veya yeniden adlandırma.

## Dokümantasyon

- Endpoint eklenir veya değişirse `docs/02_ARCHITECTURE.md` içindeki **API Özeti** güncellenir.
- Şema değişirse ERD (Mermaid) güncellenir.
- Önemli bir teknik karar alınırsa yeni bir ADR eklenir.
- YZ önemli bir hata yaptıysa (halüsinasyon, yanlış kütüphane, kuralı çiğneyen kod) bunu `docs/03_AI_WORKFLOW.md` içindeki **YZ Hataları ve İnsan Müdahalesi** başlığına not et: ne üretildi, nasıl fark edildi, nasıl düzeltildi.
- Zorunlu başlıklar (`## Problem`, `## Sistem Mimarisi`, `## Test Stratejisi` vb.) birebir korunur.

## Yapma

- Kapsam dışı özellik ekleme: mobil uygulama, SMS, Google Calendar senkronizasyonu, video görüşme.
- Ayrı bir SPA (React/Vue) projesi açma. Arayüz Jinja2 + HTMX ile kalır (ADR-03).
- Var olmayan bir kütüphane fonksiyonunu tahmin ederek kullanma. Emin değilsen dokümantasyonu kontrol et ya da sor.
