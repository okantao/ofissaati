import os

# Uygulama modülleri import edilmeden önce zorunlu ayarlar dolu olmalı. CI ve docker-compose
# gerçek değerleri ortamdan verir; setdefault onların üzerine yazmaz.
os.environ.setdefault(
    "DATABASE_URL", "postgresql://ofissaati:ofissaati@localhost:5432/ofissaati_test"
)
os.environ.setdefault("SECRET_KEY", "yalnizca-testlerde-kullanilan-anahtar")
