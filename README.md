# OfisSaati

## Proje Özeti
OfisSaati, akademisyenlerin haftalık görüşme saatlerini tanımladığı ve öğrencilerin bu saatlerden
randevu aldığı bir web uygulamasıdır. Çakışan randevular veritabanı seviyesinde engellenir; iptal
edilen slotlar bekleme listesindeki öğrenciye otomatik atanır.

## Canlı Erişim
- **Canlı Uygulama:** _henüz yayınlanmadı_
- **Health Check:** _henüz yayınlanmadı_

## Kurulum ve Çalıştırma

### Docker ile (önerilen)
```bash
cp .env.example .env
docker compose up --build        # Uygulama: http://localhost:8000, PostgreSQL: 5432
```

### Docker olmadan (geliştirme)
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
docker compose up -d db                              # yalnızca veritabanı
uvicorn app.main:app --reload --app-dir src
```

### Lint ve test
```bash
ruff check . && ruff format --check .
pytest -q
```

## Dokümantasyon
- [Ürün Gereksinimleri (PRD)](docs/01_PRD.md)
- [Mimari](docs/02_ARCHITECTURE.md)
- [YZ Çalışma Günlüğü](docs/03_AI_WORKFLOW.md)
- [Test Raporu](docs/04_TEST_REPORT.md)

## Ekip
| Kişi | Sorumluluk |
| --- | --- |
| Kişi 1 | Backend & Veritabanı |
| Kişi 2 | Frontend, DevOps & QA |
