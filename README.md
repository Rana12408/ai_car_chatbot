# AI Car Assistant

FastAPI tabanlı, araç verileriyle etkileşim kurmayı sağlayan bir yapay zeka asistanı projesi.

## Proje Yapısı

```
app/
├── main.py           # FastAPI uygulama girişi
├── config.py         # Uygulama ayarları
├── models/           # Pydantic şemaları
├── database/         # Veritabanı bağlantısı ve ORM modelleri
├── services/         # İş mantığı servisleri
└── routers/          # API route tanımları
```

## Kurulum

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Docker ile Çalıştırma

```bash
docker-compose up --build
```
