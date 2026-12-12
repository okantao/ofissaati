# Sistem Mimarisi ve Tasarım — OfisSaati

## Sistem Mimarisi
```mermaid
graph LR
    Browser[Tarayıcı - Jinja2 + HTMX] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
```

## Veritabanı Şeması (ERD)
_Kişi 1 tarafından doldurulacak._

## API Özeti
| Yöntem | Yol | Rol | Açıklama |
| --- | --- | --- | --- |
| GET | `/health` | herkes | Uygulama ve veritabanı durumu |

## Mimari Kararlar (ADR)
### ADR-01: Veritabanı olarak PostgreSQL
_Doldurulacak._

### ADR-02: Kimlik doğrulama için HTTP-only cookie içinde JWT
_Doldurulacak._

### ADR-03: Arayüz için Jinja2 + HTMX (ayrı SPA yok)
_Doldurulacak._
