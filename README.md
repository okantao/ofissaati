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

## Canlıya Alma (Render + Neon)
1. [Neon](https://neon.tech) üzerinde ücretsiz bir PostgreSQL projesi açın, bağlantı adresini
   (`postgresql://...?sslmode=require`) kopyalayın.
2. Render → **New → Blueprint** → bu repoyu seçin; `render.yaml` servisi Docker ile kurar.
3. İstendiğinde `DATABASE_URL` değerine Neon adresini yapıştırın (`SECRET_KEY` otomatik üretilir).
4. Yayın bitince `https://<servis>.onrender.com/health` adresinin `200 {"status":"ok","db":"ok"}`
   döndüğünü kontrol edin ve adresi bu README ile `SUBMISSION.json` içine yazın.

> Ücretsiz Render servisi uykudan 30–60 sn'de uyanır; demo öncesi `/health` açılarak uyandırılır.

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
