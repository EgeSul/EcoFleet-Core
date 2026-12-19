# EcoFleet-Core — Kurumsal Filo Yönetim Sistemi

Araç envanteri, arıza ve bakım, yakıt, sigorta ve muayene takibi, kilometre kaydı ile ihale ve doğrudan temin kayıtlarını tek bir web uygulamasında toplayan, kurum (kiracı) bazlı bir filo yönetim sistemi.

**Kimler için?** Çok araçlı kurumlar ve filo yöneticileri: her aracın kaydını tutmak, süresi yaklaşan sigorta, muayene ve vizeleri görmek, yakıt ve bakım maliyetini izlemek isteyenler.

![License](https://img.shields.io/badge/License-Proprietary-red.svg)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)
![Vue.js](https://img.shields.io/badge/Vue.js-3.x-4FC08D?logo=vuedotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-336791?logo=postgresql&logoColor=white)

## Hızlı başlangıç (Windows)

1. Docker Desktop ve Python 3.14 kurulu olsun.
2. Proje klasöründeki **`baslat.bat`** dosyasına çift tıklayın. Veritabanı, API ve arayüz otomatik açılır, deneme projesi yüklenir.
3. Tarayıcı `http://127.0.0.1:5173` adresinde açılır. Deneme projesine şu bilgilerle girin:
   - Kullanıcı adı: `deneme_admin`
   - Kurum kodu: `deneme`
   - Parola: `.devdata\dev.env` dosyasındaki `DENEME_PASSWORD` satırı
4. Durdurmak için **`durdur.bat`** dosyasını çalıştırın.

Deneme projesi 50 araç ve tüm modüllerde (arıza, yakıt, muayene, kaza, bakım, lastik, sigorta, tahsis, kullanım, ihale) örnek kayıtlar içerir.

> Üretim kurulumunda demo verisi eklenmez. Veritabanı temiz kurulur ve ilk yönetici hesabı kurulum adımlarıyla oluşturulur. Demo verisi yalnızca yerel geliştirmede `baslat.bat` ile yüklenir.

## Geliştirici ve iletişim

**Ege Sül** — [egesul1881@gmail.com](mailto:egesul1881@gmail.com)

Hata bildirimi, öneri ve kullanım soruları için e-posta ile iletişime geçebilirsiniz.

## Özellikler

- 52 alanlı araç envanteri
- Araç fotoğrafı ve teknik bilgi vitrini
- 360° araç operasyon sorgusu
- Günlük ilk/son KM takibi
- Arıza, bakım, lastik/akü, yakıt, kaza ve muayene modülleri
- Kasko, sigorta, MTV ve vize uyarıları
- Excel `.xlsx` içe/dışa aktarımı
- Petrol Ofisi yakıt Excel ayrıştırma ve çift kayıt koruması
- Admin, yetkili ve personel rollerine göre RBAC yetki kontrolü
- İsim doğrulamalı kullanıcı onayı ve yetki atama akışı
- Plaka doğrulamalı güvenli araç silme
- Bildirim okundu/okunmadı sistemi
- PostgreSQL ile şifreli, periyodik ve doğrulanan yedekleme
- Docker Compose ile API + Vue/nginx dağıtımı

## Teknoloji Yığını

| Katman | Teknoloji |
|---|---|
| Backend | Python 3.14, FastAPI, Uvicorn |
| Veri modeli | SQLAlchemy, PostgreSQL |
| Kimlik doğrulama | HMAC imzalı bearer token |
| Frontend | Vue 3, Vite, Composition API |
| Grafikler | ApexCharts |
| Excel | SheetJS / XLSX |
| Loglama | Loguru |
| Dağıtım | Docker, Docker Compose, nginx |

## Mimari

```text
Tarayıcı
  ↓
Vue 3 SPA / nginx :5173
  ↓  /api/* reverse proxy
FastAPI :8000
  ↓
SQLAlchemy
  ↓
PostgreSQL Docker volume: ecofleet-postgres (yedekler: ecofleet-data)
  ↓
Otomatik yedekler: /data/backups
```

```text
EcoFleet-Core/
├── main.py                 # FastAPI uygulaması, API uçları ve oturum kontrolü
├── EcoFleet.API/
│   ├── database.py         # SQLAlchemy (PostgreSQL) bağlantısı
│   └── models.py           # Kullanıcı, araç, KM, modül ve bildirim modelleri
├── EcoFleet.UI/
│   ├── src/App.vue         # Ana uygulama orkestratörü
│   ├── src/components/     # Modüler kullanıcı arayüzü bileşenleri
│   └── src/utils/          # Ortak tanımlar ve Excel yardımcıları
├── Dockerfile              # FastAPI imajı
├── docker-compose.yml      # API, UI ve kalıcı volume
├── EcoFleet.UI/Dockerfile  # Vue build + nginx imajı
├── EcoFleet.UI/nginx.conf  # SPA yönlendirme ve API proxy
├── requirements.txt        # Python bağımlılıkları
├── baslat.bat           # Yerel Windows hızlı başlatma
└── README.md
```

## Docker ile Çalıştırma

Docker Desktop’ın Linux container engine’inin aktif olması gerekir.

```powershell
cd C:\Users\Administrator\Desktop\Projeler\EcoFleet-Core
docker compose build
docker compose up -d
docker compose ps
```

Adresler:

- Frontend: http://127.0.0.1:5174
- API proxy: http://127.0.0.1:5174/api
- Swagger dokümantasyonu: http://127.0.0.1:5174/docs
- PostgreSQL: Docker içi `postgres:5432`

> Bu Docker yapılandırmasındaki Swagger yolu UI proxy üzerinden `/docs` olarak da yayınlanabilir; nginx yalnızca `/api/` proxy kuralını tanımlar.

### Docker loglarını görüntüleme

```powershell
docker compose logs -f api
docker compose logs -f ui
```

### Docker’ı durdurma

```powershell
docker compose down
```

Veritabanı ve yedekler Docker named volume içinde kalıcıdır:

```text
ecofleet-core_ecofleet-data
```

## Yerel Geliştirme

### Gereksinimler

- Windows 10/11
- Python 3.14 veya uyumlu sürüm
- Node.js 18 veya üzeri
- npm

### Backend

```powershell
cd C:\Users\Administrator\Desktop\Projeler\EcoFleet-Core
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Yerel API:

- http://127.0.0.1:8000
- http://127.0.0.1:8000/docs

### Frontend

```powershell
cd EcoFleet.UI
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

### Tek komut Windows başlatma

```powershell
.\baslat.bat
```

`baslat.bat` yerel geliştirme için `.venv` ve npm bağımlılıklarını otomatik kurar, ardından API ve Vite sunucularını başlatır. Docker Compose çalışıyorsa 5173 çakışmasını önlemek için önce `docker compose down` komutunu kullanın.

## İlk Kullanıcı ve Rol Akışı

Bu dağıtım sabit demo hesabı veya sabit şifre oluşturmaz.

1. Yeni kullanıcı “Kayıt Başvurusu” ekranından hesap açar.
2. Hesap `Pending` durumunda oluşturulur.
3. Admin veya yetkili kullanıcı talebi görüntüler.
4. Yetki atama işleminde hedef kişinin tam adı doğrulanır.
5. Kullanıcı onaylandığında giriş yapabilir.
6. Admin rolü yalnız mevcut admin tarafından verilebilir.

Kullanıcı görüntüleme ve iletişim bilgileri admin/yetkili rollerine göre kısıtlanır.

## Tek tıkla çalıştırma (Windows)

- `baslat.bat`: Docker'ı, PostgreSQL'i, Python ve npm paketlerini hazırlar; API'yi ve arayüzü açar; deneme projesini yükler ve tarayıcıda arayüzü açar.
- `durdur.bat`: API ve arayüz pencerelerini kapatır, PostgreSQL'i durdurur (veriler korunur).

Deneme projesi: 50 araç ve tüm modüller (arıza, yakıt, muayene, kaza, bakım, lastik, sigorta, tahsis, kullanım, ihale ve doğrudan temin). Veri `deneme-veri/deneme.json` içinde; `python scripts/generate_demo_data.py` ile yeniden üretilir.

## Yerel geliştirme (Windows, PowerShell)

Gereksinimler: Docker Desktop, Python 3.14, Node.js 22.

```powershell
python scripts/dev_env.py                      # .devdata/dev.env (sırlar; git'e girmez)
docker compose -p ecofleet-dev --env-file .devdata/dev.env -f docker-compose.dev.yml up -d postgres
python -m venv .devdata\venv314               # Python 3.14 ile
.devdata\venv314\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
.devdata\venv314\Scripts\python scripts\dev_server.py   # migration + yerel yönetici + API (8000)
cd EcoFleet.UI; npm ci; npm run dev                        # arayüz (5173); /api -> 8000
```

Giriş: kullanıcı `yerel_yonetici`, kurum kodu `e2e`, parola `.devdata/dev.env` içindeki `E2E_PASSWORD`.

## Testler

Testler PostgreSQL'e karşı çalışır (`TEST_DATABASE_URL`, adı `test` içermeli). `pg_dump` / `pg_restore` gerektiren yedek testleri bu araçlar yoksa atlanır; CI ve Docker test imajında (`postgresql-client`, sunucuyla aynı majör sürüm) çalışırlar.

```powershell
$env:TEST_DATABASE_URL = "postgresql://ecofleet:<parola>@127.0.0.1:5435/ecofleet_test"
.devdata\venv314\Scripts\python -m pytest
```

## Veritabanı ve Yedekleme

Uygulama yalnızca PostgreSQL ile çalışır. Yerel geliştirme veritabanı Docker ile `docker-compose.dev.yml` üzerinden 127.0.0.1:5435 adresinde açılır; yedekler `ECOFLEET_BACKUP_DIR` altına şifreli olarak yazılır.

Docker içindeki veri yolu:

```text
/data/ecofleet.db
/data/backups/
```

Yedekleme davranışı:

- API başlangıcında otomatik bir yedek alınır.
- Varsayılan periyot 6 saattir.
- Varsayılan saklama süresi 30 gündür.
- Admin rolü `POST /api/admin/backup-database` ile manuel yedek alabilir.

İlgili ortam değişkenleri:

| Değişken | Açıklama |
|---|---|
| `TEST_DATABASE_URL` | Testlerin PostgreSQL test veritabanı (adında `test` geçmelidir) |
| `ECOFLEET_BACKUP_DIR` | Yedek klasörü |
| `ECOFLEET_BACKUP_INTERVAL_SECONDS` | Otomatik yedek aralığı |
| `ECOFLEET_ENV` | `production` ise güvenlik kontrolleri zorunlu olur (sır anahtarı, vb.) |
| `ECOFLEET_SECRET_KEY` | HMAC oturum imzalama anahtarı (üretimde en az 32 karakter) |
| `ECOFLEET_PLATFORM_KEY` | Kurum açma uç noktası (`POST /api/tenants/onboard`, `X-Platform-Key` başlığı) için anahtar. Boşsa uç nokta kapalıdır |
| `ECOFLEET_CORS_ORIGINS` | Virgülle ayrılmış izinli frontend adresleri |

## API Oturumu

Girişten alınan bearer token tüm korumalı API uçlarında kullanılmalıdır:

```http
Authorization: Bearer <token>
```

Üretimde `ECOFLEET_SECRET_KEY` güçlü ve gizli bir değerle tanımlanmalıdır. Anahtar değişirse mevcut oturumlar geçersiz olur.

Oturum politikası (ortam değişkenleriyle ayarlanır):

| Değişken | Varsayılan | Anlamı |
|---|---|---|
| `ECOFLEET_SESSION_IDLE_HOURS` | 12 | Bu süre kullanılmayan oturum biter |
| `ECOFLEET_SESSION_ABSOLUTE_DAYS` | 30 | Mutlak ömür; yenilemelerle uzamaz |
| `ECOFLEET_MAX_ACTIVE_SESSIONS` | 10 | Kullanıcı başına eşzamanlı oturum; yeni girişte en eskisi kapanır |

Yenileme anahtarı iki kez kullanılırsa (çalınma belirtisi) oturum tamamen kapatılır.

Parola ve giriş koruması:

- Parola en az 10 karakter, en fazla 128; harf ve rakam içerir; yaygın parolalar ve kullanıcı adı/e-posta parçaları kabul edilmez.
- Hatalı parola denemesinden sonra hesap geçici olarak kilitlenir (5. denemede 1 dakika, her denemede katlanır, en fazla `ECOFLEET_ACCOUNT_LOCK_MAX_MINUTES`).
- Kimlik + IP başına `ECOFLEET_LOGIN_MAX_ATTEMPTS` deneme / `ECOFLEET_LOGIN_WINDOW_SECONDS` pencere. Hız sınırı bellek içindedir; birden fazla sunucuda Redis gerekir.
- Parola sıfırlama: `POST /api/auth/password-reset/request` (her durumda aynı yanıt) ve `POST /api/auth/password-reset/confirm`. Bağlantı 30 dakika geçerli, tek kullanımlık; SMTP (`SMTP_HOST` ...) yoksa geliştirmede sunucu logunda, üretimde gönderim başarısız sayılır.
 Oturumlar `GET /api/auth/sessions` ile listelenir, `DELETE /api/auth/sessions/{id}` ile tek tek kapatılır.

### Kalite kapıları

| Kapı | Komut | Eşik / ne denetler |
|---|---|---|
| Biçim ve lint | `ruff check core routers services scripts main.py EcoFleet.API tests alembic` | hatalar sıfır |
| Tip denetimi | `mypy core services` | güvenlik modülleri katı |
| Testler | `pytest` | 130+ test: birim, entegrasyon, çapraz kiracı, özellik tabanlı (Hypothesis), yetki matrisinden üretilen, sözleşme |
| Kapsam | `pytest --cov --cov-report=json:coverage.json` + `python scripts/check_coverage.py coverage.json` | genel ≥ %85; güvenlik modülleri ≥ %90 |
| Sözleşme | `tests/test_contract.py` | API yüzeyi `docs/api_surface.json` ile aynı; arayüzün çağırdığı her uç var (kasıtlı değişiklikte `python scripts/update_contract.py`) |
| Arayüz | `npm run lint`, `npm test`, `npm run build` (`EcoFleet.UI`) | ESLint temiz, Vitest birim testleri |
| Uçtan uca | `npx playwright test` (CI'da, `scripts/seed_e2e.py` ile) | giriş akışı |

Bilinen kusurlar testlerde `it.fails` ile işaretlenir (ör. Türkçe binlik ayracı `1.000`). Düzeltildiğinde test uyarı verir ve beklenti güncellenir.

### Üretim dağıtımı

1. **Sertifika:** `./certs/fullchain.pem` ve `./certs/privkey.pem` dosyalarını hazırlayın (nginx, root olmayan kullanıcıyla okuyabilmelidir).
2. **Ortam:** `.env.example` dosyasını `.env` olarak kopyalayıp her değeri doldurun. `ECOFLEET_ENV=production` iken uygulama şunları denetler ve hatalıysa başlamaz: güçlü `ECOFLEET_SECRET_KEY`, PostgreSQL `DATABASE_URL`, yalnızca `https://` CORS kökenleri, `https://` genel adres, 32 baytlık `ECOFLEET_BACKUP_KEY`.
3. **Başlatma:** `docker compose up -d --build`. Önce `migrate` servisi şemayı uygular ve çıkar; ardından `api` başlar.
4. **Sağlık:** `GET /ready` (veritabanı erişimi), `GET /health` (yedek durumu). Bu uçlar yalnızca özel ağdan erişilebilir; `/metrics` Prometheus biçimindedir.
5. **Güvenlik:** API belgesi (`/docs`) üretimde kapalıdır; konteynerler root olmadan ve salt okunur kökle çalışır; yetki ve veri akışı testlerle korunur.
6. **CI/CD:** `.github/workflows/ci.yml` her değişiklikte test, PostgreSQL migration doğrulaması, sır taraması, bağımlılık denetimi ve imaj taraması yapar; `main` dalında imajı GHCR'a yayınlar. Dağıtım elle onaylıdır (`production` ortamı).

### Yedekleme

- Tüm yedek dosyaları AES-GCM ile şifrelenir. Anahtar `ECOFLEET_BACKUP_KEY` (32 bayt, base64) ortam değişkeninde tutulur; **anahtar yoksa yedek alınmaz**. Anahtarı kaybetmek yedekleri okunamaz hale getirir; güvenli ve ayrı bir yerde saklayın.
- Her yedeğin yanında düz metin bir manifest bulunur (sha256, satır sayıları, dış kopya durumu).
- Dış kopya: `ECOFLEET_OFFSITE_DIR`. Yazıldıktan sonra geri okunup doğrulanır.
- Saklama: günlük 7, haftalık 4, aylık 6 yedek.
- `python scripts/backup.py` ile elle yedek alınır; uygulama her `ECOFLEET_BACKUP_INTERVAL_SECONDS` aralığında otomatik yedek alır.
- `python scripts/restore_drill.py` en son yedeği geçici bir yere açıp doğrular (üretim veritabanına dokunmaz). PostgreSQL için `ECOFLEET_DRILL_DATABASE_URL` boş bir veritabanına işaret etmelidir.
- `GET /health` son yedeğin durumunu döner; yedek 26 saatten eskiyse veya dış kopya başarısızsa `warning` verir.

Şema değişiklikleri Alembic ile yönetilir. Uygulamayı başlatmadan önce:

```powershell
python scripts/migrate.py
python scripts/migrate.py --check
```

- `scripts/migrate.py` bekleyen migration'ları uygular. Sürümsüz bir mevcut kurulum, şeması taban sürümle uyuşuyorsa `0001_baseline` olarak işaretlenir; kolon/tablo/kısıt sapması varsa hiçbir değişiklik yapılmaz ve sapmalar raporlanır.
- `--to REVISION` ile belirli sürüme gidilir; geri almak için `--allow-downgrade` gerekir.
- Liste uçları `limit` ve `offset` kabul eder (en fazla 5000); toplam kayıt sayısı `X-Total-Count` başlığında döner. Varsayılanlar: günlük KM 500, bildirim 200, denetim 250; diğer uçlarda sınır yoktur.

Mevcut bir veritabanını yeni bütünlük kurallarına karşı denetlemek için (ihlal varsa çıkış kodu 1 döner):

```powershell
python scripts/check_integrity.py --url "postgresql://kullanici:parola@127.0.0.1:5432/ecofleet"
```

`create_all` mevcut tablolara yeni kısıt eklemez; eski kurulumlarda bu denetimi çalıştırıp ihlalleri temizlemek gerekir.

### Kurum ve kullanıcı yaşam döngüsü

Platform uçları `X-Platform-Key` başlığı ile korunur (`ECOFLEET_PLATFORM_KEY` tanımlı değilse kapalıdır):

| Uç | Amaç |
|---|---|
| `GET /api/platform/tenants` | Kurumları ve durumlarını listeler |
| `POST /api/platform/tenants/{id}/suspend` / `reactivate` | Kurumu askıya alır / etkinleştirir |
| `POST /api/platform/tenants/{id}/archive` | Kurumu arşivler (geri alınamaz) |
| `POST /api/platform/tenants/{id}/purge` | Arşivden `ECOFLEET_PURGE_RETENTION_DAYS` gün sonra, kurum kodu onayıyla kalıcı siler; önce JSON arşivi yazar |

Kullanıcı durumu `POST /api/users/{id}/status` ile değişir (`suspend`, `reactivate`, `deactivate`); pasif kullanıcı yeniden etkinleştirilemez. Davet `POST /api/users/invitations` ile oluşturulur, bağlantı yalnızca o yanıtta gösterilir ve 72 saat geçerlidir.

Kota sınırları plana göre `core/plans.py` içinde tanımlıdır.

Kayıt (`POST /api/auth/register`) için kurum kodu zorunludur (`tenant_slug` gövdede, `x-tenant-slug` başlığında veya alt alan adında).

## Rol Matrisi

İzin bazında ayrıntılı matris: [docs/YETKI_MATRISI.md](docs/YETKI_MATRISI.md) (koddan üretilir, testle doğrulanır).

| Yetki | Personel | Yetkili | Admin |
|---|---|---|---|
| Araç görüntüleme | ✅ | ✅ | ✅ |
| Zimmetli araç saha alanlarını düzenleme | ✅ | ✅ | ✅ |
| Araç ekleme/düzenleme | ❌ | ✅ | ✅ |
| Araç silme | ❌ | ✅ | ✅ |
| Kullanıcı onaylama | ❌ | ✅ | ✅ |
| Admin yetkisi verme | ❌ | ❌ | ✅ |
| Denetim logları | ❌ | ❌ | ✅ |

## Güvenlik Kontrolleri

- Kullanıcı bilgileri ve kullanıcı listesi yetki kontrollüdür.
- Araç silme işlemi plaka doğrulaması gerektirir.
- Kullanıcı yetki değişikliği tam ad doğrulaması gerektirir.
- CORS origin listesi varsayılan olarak yerel frontend adresleriyle sınırlıdır.
- HMAC anahtarı ortam değişkeninden alınır.
- Veritabanı ve yedek dosyaları GitHub’a aktarılmamalıdır.
- `.gitignore` veritabanı, log, yedek, sanal ortam ve `.env` dosyalarını hariç tutar.

## Derleme ve Kontroller

Frontend derlemesi:

```powershell
cd EcoFleet.UI
npm run build
```

Backend sözdizimi:

```powershell
python -m compileall -q main.py EcoFleet.API
```

Docker Compose yapılandırması:

```powershell
docker compose config
docker compose ps
```

## GitHub Dışında Tutulması Gerekenler

- `ecofleet.db`
- `*.db-shm`, `*.db-wal`
- `backups/`
- `logs/`
- `.venv/`, `venv/`
- `EcoFleet.UI/node_modules/`
- `EcoFleet.UI/dist/`
- `.env` ve gizli anahtarlar

## Lisans

Bu yazılım tescilli lisansla yayımlanmıştır; tüm hakları saklıdır. Kullanım, kopyalama, değiştirme, dağıtım veya satış için lisans verenin yazılı izni gerekir. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın. Bu lisanstan önce MIT ile yayımlanmış sürümlerin koşulları için LICENSE dosyasının 7. bölümüne bakın.

## SaaS Hazırlık Katmanı

Phase 2 kapsamında sistem çok kiracı (multi-tenant) veri izolasyonu için `tenant_id` alanlarını kullanır.

- `User`, `Vehicle`, `DailyKmLog`, `ModuleRecord`, `NotificationLog`, `AuditLog` modellerinde tenant ayrımı bulunur.
- Kullanıcı oturum yanıtına tenant kimliği eklenir.
- Kritik listeleme endpointleri tenant bazlı filtrelenir.
- Araç verilerine `Ağır Vasıta`, `Kamyon`, `Kepçe`, `SUV`, `Sedan`, `Panelvan` ve `Kamyonet` sınıfı eklenebilir.
- Girişte 5 hatalı parola denemesi hesabı 15 dakika kilitler.
- Güvenlik olayları `SecurityEvent` tablosuna risk puanı ve IP bilgisiyle yazılır.
- E-posta OTP doğrulaması vardır; SMTP bilgileri ortam değişkenleriyle tanımlanır.

## PostgreSQL Geçişi

Docker Compose PostgreSQL 16 servisinden kullanılır:

```yaml
DATABASE_URL=postgresql://ecofleet:<şifre>@postgres:5432/ecofleet
```

SQLite artık desteklenmiyor. Eski bir SQLite kurulumunu taşımak için: `python scripts/migrate_sqlite_to_postgres.py --sqlite <dosya> --target <postgresql-url>` (hedef boş ve en son migration'da olmalı; işlem tek transaction'dır).

## OTP ve SMTP

`.env.example` içindeki SMTP değişkenleri üretim ortamında doldurulmalıdır:

```text
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
ECOFLEET_REQUIRE_EMAIL_OTP=1
ECOFLEET_EMAIL_OTP_MODE=production
```

Demo modu için `ECOFLEET_EMAIL_OTP_MODE=demo` kullanılabilir. Üretimde demo kodu açıkça API cevabına eklenmemelidir.

## Yedek Geri Yükleme

Admin kullanıcılar JSON yedeğini geri yükleyebilir:

```http
POST /api/admin/restore-database
Content-Type: application/json

{"backup_file":"ecofleet-YYYYMMDD-HHMMSS.json"}
```

Geri yükleme endpointi yalnız admin kullanıcıya açıktır ve dosya yolu `BACKUP_DIR` klasörü dışına çıkamaz.
