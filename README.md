# OfisSaati

## Proje Özeti
OfisSaati, akademisyenlerin haftalık görüşme saatlerini tanımladığı ve öğrencilerin bu saatlerden
randevu aldığı bir web uygulamasıdır. Çakışan randevular veritabanı seviyesinde engellenir; iptal
edilen slotlar bekleme listesindeki öğrenciye otomatik atanır.

## Canlı Erişim
- **Canlı Uygulama:** https://ofissaati.onrender.com
- **Health Check:** https://ofissaati.onrender.com/health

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
alembic upgrade head                                 # şemayı kur/güncelle
uvicorn app.main:app --reload --app-dir src
```

Docker ile çalışırken migration'lar container açılışında kendiliğinden uygulanır. Model değişince:
`alembic revision --autogenerate -m "kisa aciklama"`.

### İlk sekreter hesabı
Öğrenci ve akademisyen hesaplarını sekreter `/admin` sayfasından açar. Sekreter hesabı komut satırından
oluşturulur; şifre ekranda gösterilmeden sorulur:
```bash
docker compose exec app python -m app.create_admin --email sekreter@example.edu --name "Ad Soyad"
```
Docker olmadan: `src/` klasörü `PYTHONPATH` içindeyken aynı `python -m app.create_admin ...` komutu
çalışır. Canlı veritabanı için komut, `DATABASE_URL` Neon adresine ayarlanarak yerelden çalıştırılır.

### Lint ve test
```bash
ruff check . && ruff format --check .
pytest -q
```
Entegrasyon testleri şemayı sıfırladığı için adı `_test` ile biten ayrı bir veritabanı ister
(varsayılan `ofissaati_test`; bir kez: `docker compose exec db createdb -U ofissaati ofissaati_test`).
Veritabanı yoksa bu testler yerelde atlanır, CI'da başarısız olur.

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

## Yol Haritası (23–30 Aralık 2026)
| Gün | İş |
| --- | --- |
| 23 Ara | Yeni depo: iskelet, PRD, CI, Docker, `/health`, giriş sayfası şablonu |
| 24 Ara | Mimari doküman (ERD, durum diyagramı, ADR'ler), veri modeli ve Alembic migration'ları; ilk Render yayını |
| 25 Ara | JWT ile giriş/çıkış, üç rol ve yetki testleri |
| 26 Ara | Haftalık müsaitlik şablonu, slot üretimi (tatil/izin atlama) ve akademisyen ekranı |
| 27 Ara | Randevu durum makinesi, iş kuralları, öğrenci ve onay ekranları, 201/409 eşzamanlılık testi |
| 28 Ara | Bekleme listesi, `.ics` dışa aktarma, akademisyen paneli (Chart.js); özellik dondurma |
| 29 Ara | Hata düzeltme, test raporu, YZ günlüğü, canlı kontrol ve demo videosu |
| 30 Ara | `SUBMISSION.json`, `repo_bundle.txt`, `git_history.txt` ve teslim |

E-posta bildirimleri yalnızca vakit kalırsa eklenir.
