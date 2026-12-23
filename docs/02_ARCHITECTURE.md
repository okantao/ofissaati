# Sistem Mimarisi ve Tasarım — OfisSaati

## Sistem Mimarisi
```mermaid
graph LR
    Browser[Tarayıcı - Jinja2 + HTMX] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
```

## Veritabanı Şeması (ERD)
_Veri modeliyle birlikte doldurulacak (2. gün)._

## API Özeti
| Yöntem | Yol | Rol | Açıklama |
| --- | --- | --- | --- |
| GET | `/health` | herkes | `SELECT 1` ile DB kontrolü; 200 `{"status":"ok","db":"ok"}` veya 503 |
| GET | `/` | herkes | Şimdilik `/login`'e 303 yönlendirir |
| GET | `/login` | herkes | Giriş sayfası (Jinja2 + HTMX) |
| POST | `/auth/login` | herkes | _Planlandı (3. gün)._ Form: `email`, `password`; başarıda cookie + `HX-Redirect`, hatada 401 |

Tüm hata yanıtları `{"error": {"code": "...", "message": "..."}}` biçimindedir; kodlar `src/app/services/errors.py` içindedir.

## Mimari Kararlar (ADR)
### ADR-01: Veritabanı olarak PostgreSQL
_Doldurulacak._

### ADR-02: Kimlik doğrulama için HTTP-only cookie içinde JWT
_Doldurulacak._

### ADR-03: Arayüz için Jinja2 + HTMX (ayrı SPA yok)
_Doldurulacak._
