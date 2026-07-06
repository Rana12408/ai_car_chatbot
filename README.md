# AI Car Assistant

Kullanıcıların marka/model/fiyat/km gibi kriterlere göre araç ilanı takibi yapabildiği bir **Telegram botu**. Bot, [Arabam.com](https://www.arabam.com) üzerinden Selenium ile ilan verisi toplar, kullanıcı kriterleriyle puanlayarak eşleştirir ve yeni bir eşleşme bulunduğunda kullanıcıya Telegram üzerinden bildirim gönderir.

## Özellikler

- **Telegram bot arayüzü** (`/start`, `/ara`, `/listem`) — kullanıcılar marka/model/max fiyat/max km kriteri kaydedebilir.
- **Kriter kaydı → anında eşleştirme**: `/ara` komutu, kriteri kaydettikten hemen sonra mevcut ilanlar arasında eşleşme arar ve daha önce gönderilmemiş eşleşmeleri (en fazla 5 tanesi) kullanıcıya yollar.
- **Arabam.com scraper'ı** (`app/services/scraper_service.py`):
  - Marka/model bilgisinden site içi otomatik-tamamlama arama kutusunu kullanarak ilgili kategori URL'ini bulur (`build_arabam_search_url`).
  - Bulunan URL'leri veritabanında **cache'ler** — aynı marka/model için tekrar autocomplete'e gitmez, site tarafı tutarsızlıklardan (aynı sorguya farklı sonuç dönmesi) etkilenmez.
  - Sayfa sayfa (pagination) ilan çeker, aynı ilanın tekrar sayılmasını engeller, boş/hatalı sayfada döngüyü hatasız durdurur.
  - Bir cache kaydı artık geçersiz hale gelirse (ör. ilk sayfa boş dönerse) otomatik olarak cache'i siler ve bir sonraki aramada yeniden çözer.
  - Her ilanı `galeriden` / `sahibinden` (satıcı tipi) olarak etiketler.
- **Eşleştirme motoru** (`app/services/matching_service.py`): marka, model, fiyat aralığı, km ve şehir kriterlerine göre 0-100 arası puanlama yapar.
- **Kalıcı depolama**: kullanıcılar, kriterler, ilanlar, fiyat geçmişi, gönderilen bildirimler ve marka/model → URL cache'i SQLAlchemy modelleri + Alembic migration'ları ile PostgreSQL'de tutulur.

## Teknoloji Yığını

| Katman | Teknoloji |
|---|---|
| Bot / mesajlaşma | `python-telegram-bot` |
| Web scraping | Selenium (headless Chrome) |
| Veritabanı | PostgreSQL + SQLAlchemy ORM |
| Migration | Alembic |
| API iskeleti | FastAPI (bkz. [Bilinen Sınırlamalar](#bilinen-sınırlamalar)) |
| Konteynerizasyon | Docker / Docker Compose |

## Proje Yapısı

```
app/
├── main.py                      # FastAPI iskeleti (bkz. Bilinen Sınırlamalar)
├── config.py
├── models/
│   └── schemas.py               # Pydantic şemaları (henüz boş/taslak)
├── database/
│   ├── connection.py            # SQLAlchemy engine/session
│   └── models.py                # ORM modelleri (User, UserAlert, Listing, ...)
├── services/
│   ├── telegram_bot.py          # Bot komutları: /start, /ara, /listem
│   ├── scraper_service.py       # Arabam.com scraper + URL cache
│   ├── matching_service.py      # İlan-kriter eşleştirme/puanlama
│   └── listing_repository.py    # İlanları veritabanına kaydetme
└── routers/                      # API route tanımları (henüz boş)

alembic/versions/                 # Veritabanı migration'ları
tests/                             # Script tarzı, gerçek siteye karşı çalışan testler
run_bot.py                         # Telegram botunu başlatan giriş noktası
```

## Kurulum

### Gereksinimler

- Python 3.11+
- PostgreSQL (yerelde veya Docker ile)
- Google Chrome (Selenium için; `selenium` 4.6+ ChromeDriver'ı otomatik yönetir)
- Bir Telegram bot token'ı ([@BotFather](https://t.me/BotFather) üzerinden alınır)

### 1) Ortam değişkenleri

`.env.example` dosyasını `.env` olarak kopyalayıp doldurun:

```bash
cp .env.example .env
```

| Değişken | Açıklama |
|---|---|
| `DATABASE_URL` | PostgreSQL bağlantı string'i (`postgresql://kullanici:sifre@host:5432/veritabani`) |
| `TELEGRAM_BOT_TOKEN` | BotFather'dan alınan bot token'ı |

### 2) Bağımlılıklar

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/macOS

pip install -r requirements.txt
```

### 3) Veritabanı migration'ları

```bash
alembic upgrade head
```

### 4) Botu çalıştırma

```bash
python run_bot.py
```

Bot, Telegram'da uzun-polling (long polling) modunda çalışmaya başlar.

## Docker ile Çalıştırma

```bash
docker-compose up --build
```

`docker-compose.yml`, uygulama servisini ve bir PostgreSQL servisini ayağa kaldırır. Docker içinde Telegram botunu çalıştırmak isterseniz `Dockerfile`'daki `CMD` satırını `python run_bot.py` olarak güncelleyin (bkz. [Bilinen Sınırlamalar](#bilinen-sınırlamalar)).

## Bot Komutları

| Komut | Açıklama |
|---|---|
| `/start` | Kullanıcıyı kaydeder, kısa bir tanıtım mesajı gösterir. |
| `/ara <marka> <model> <max_fiyat> <max_km>` | Yeni bir takip kriteri kaydeder ve mevcut ilanlar arasında anında eşleşme arar. Örnek: `/ara BMW 216d 2200000 150000` |
| `/listem` | Kayıtlı aktif kriterlerin listesini gösterir. |

## Testler

Testler `pytest` yerine, bu projedeki mevcut yaklaşıma uygun olarak **doğrudan çalıştırılabilir script**'ler şeklindedir ve gerçek siteye (arabam.com) ve gerçek veritabanına karşı çalışır — CI'da otomatik koşulacak izole birim testleri değildir:

```bash
python -m tests.test_url_builder
python -m tests.test_scraper_service
python -m tests.test_pagination
python -m tests.test_listing_repository
python -m tests.test_matching_service
```

## Bilinen Sınırlamalar

- `app/main.py` şu an yalnızca bir FastAPI iskeletidir ("Hello World"); asıl ürün mantığı Telegram botunda (`run_bot.py`) çalışır. `docker-compose.yml`/`Dockerfile` varsayılan olarak bu FastAPI iskeletini başlatır, botu değil.
- Sahibinden.com entegrasyonu bilinçli olarak eklenmedi: site, Cloudflare Managed Challenge ile korunuyor ve bunu atlatmaya yönelik bir scraper yazmak sitenin kullanım şartlarıyla çelişir. Bunun yerine Arabam.com'un kendi `galeriden`/`sahibinden` (satıcı tipi) etiketi kullanılıyor.
- `app/models/schemas.py` ve `app/routers/` şu an boş; ileride bir REST API yüzeyi eklenmek istenirse buradan devam edilebilir.
