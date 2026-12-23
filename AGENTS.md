# AGENTS.md — OfisSaati

Bu depo için YZ kodlama asistanı kurallarının **tek kaynağı `CLAUDE.md`** dosyasıdır.
Cursor, Copilot, Codex vb. araçlar kod üretmeden önce `CLAUDE.md` ve `docs/` altındaki
dokümanları okumalıdır. Aşağıdaki liste yalnızca en kritik kuralların özetidir.

1. Tüm kaynak kod `src/app/` altında, tüm testler `tests/unit/` ve `tests/integration/` altındadır.
   Zorunlu dizin yapısı ve dosya adları değiştirilmez.
2. `routers/` ince katmandır; iş kuralları `services/` altına yazılır.
3. Her yeni endpoint için `tests/integration/` altında başarılı + en az bir hata durumu testi yazılır.
4. Gizli anahtarlar koda gömülmez, `.env` üzerinden okunur; yeni değişken `.env.example`'a eklenir.
   `.env` dosyası okunmaz, yazdırılmaz, commit edilmez.
5. Hata gövdesi her zaman `{"error": {"code": "...", "message": "..."}}` biçimindedir.
6. İş kuralı sabitleri `config.py` içindedir; kod içine sayı gömülmez.
7. `datetime.now()` doğrudan çağrılmaz, `services/clock.py` kullanılır.
8. Bitirmeden önce `ruff check . && ruff format --check .` ve `pytest -q` çalıştırılır; ikisi de geçmelidir.
9. Değişiklikler `feature/*`, `fix/*`, `docs/*` dallarından PR ile `main`'e gelir; commit mesajları
   Conventional Commits biçimindedir.
10. YZ'nin yaptığı önemli hatalar `docs/03_AI_WORKFLOW.md` → **YZ Hataları ve İnsan Müdahalesi**
    başlığına yazılır.
