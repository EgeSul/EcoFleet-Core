# EcoFleet-Core — SaaS Yol Haritası

Bu belge, EcoFleet-Core'un tek kurumluk bir ERP prototipinden çok kiracılı (multi-tenant) bir SaaS ürününe dönüşümü için fazları tanımlar.

## Çalışma Kuralları

- Her faz kendi branch'inde geliştirilir: `feature/faz-XX-<konu>`.
- Her faz için önce kısa tasarım özeti ve uç durumlar onaylanır, sonra kod yazılır (CLAUDE.md).
- Her yeni özellik için pozitif ve **cross-tenant negatif** pytest senaryosu zorunludur.
- Faz tamamlanmadan bir sonraki faza geçilmez; bağımlılıklar aşağıda belirtilmiştir.
- Her faz sonunda "Öğrenme Özeti" üretilir.

## Faz Özeti

| Faz | Branch | Konu | Bağımlılık |
|---|---|---|---|
| 1 | `feature/faz-01-temel-kritik` | Çalışır temel ve kritik güvenlik açıkları | — |
| 2 | `feature/faz-02-tenant-izolasyonu` | Tenant bağımsızlığı | 1 |
| 3 | `feature/faz-03-veri-butunlugu` | Bileşik benzersizlik ve veri kısıtlamaları | 2 |
| 4 | `feature/faz-04-kurum-yonetimi` | Kurum yönetimi ve tenant/kullanıcı yaşam döngüsü | 2, 3 |
| 5 | `feature/faz-05-yetki-matrisi` | Granüler yetki matrisi (RBAC) | 4 |
| 6 | `feature/faz-06-saas-oturum` | SaaS oturum sistemi | 1, 5 |
| 7 | `feature/faz-07-parola-erisim` | Parola güvenliği ve erişim engelleme | 6 |
| 8 | `feature/faz-08-migrasyon-performans` | Veritabanı migration ve performans | 3 |
| 9 | `feature/faz-09-yedekleme` | Yedekleme stratejileri | 8 |
| 10 | `feature/faz-10-production-altyapi` | Production altyapı bileşenleri | 1, 9 |
| 11 | `feature/faz-11-test-kapsami` | Test kapsamı ve kalite kapıları | Tüm fazlarla paralel, son fazda kapanır |
| 12 | `feature/faz-12-uretim-postgres` | PostgreSQL tek motor, demo çıkışı | 8, 9 |
| 13 | `feature/faz-13-deneme-filo` | Limitsiz kullanım, deneme filo verisi, tek tıkla başlatma | 12 |
| — | `feature/proje-eksikleri` | Kapanış durumu: aşağıdaki "Proje Eksikleri" bölümüne bakın | 13 |

---

## Faz 1 — Çalışır Temel ve Kritik Düzeltmeler

**Amaç:** Projenin temiz kurulumda ayağa kalkması ve bilinen kritik açıkların kapanması.

- Dockerfile: `services/` kopyası, tek ve doğru `PYTHONPATH`.
- `requirements.txt`: `argon2-cffi` eklenmesi; dev bağımlılıkların `requirements-dev.txt`'e ayrılması.
- `docker-compose.yml`: `ECOFLEET_SECRET_KEY` zorunlu, `ECOFLEET_ENV` tanımı.
- `POST /api/tenants/onboard`: platform anahtarı (`ECOFLEET_PLATFORM_KEY`) ile koruma.
- Yetkili rolünün admin hesaplarına işlem yapmasının engellenmesi; "son aktif admin" koruması.
- Rol değerlerinin `Literal["personel","yetkili","admin"]` ile sınırlanması.
- Public kayıtta `tenant_slug` zorunluluğu; `tenant_id` varsayılanının kaldırılması.
- `LoginRequest` / `RegisterRequest` çift tanımlarının silinmesi.
- Reddedilen kullanıcıya doğru mesaj (`Rejected` dalının ulaşılabilir hale getirilmesi).

**Kabul kriterleri:** Temiz bir venv'de `pip install -r requirements.txt` ve `pytest` geçer; Docker imajı build edilip `/docs` döner; yeni negatif testler geçer.

## Faz 2 — Tenant Bağımsızlığı

**Amaç:** Hiçbir kiracının verisi, başka bir kiracının isteğiyle erişilebilir veya değiştirilebilir olmasın.

- Tüm okuma/yazma/silme yollarının `current_user["tenant_id"]` ile filtrelendiğinin sistematik denetimi (main.py'deki her `db.query` çağrısı).
- İş mantığının `routers/` + `services/` yapısına taşınması; tenant filtresinin servis katmanında zorunlu hale getirilmesi (tenant'sız sorgu yapılamayan bir repository deseni).
- `tenant_id` tek kaynağı: yalnızca token'dan (sunucu tarafı) alınır; istek gövdesinden gelen `tenant_id` yok sayılır.
- Subdomain / `x-tenant-slug` ile token'daki tenant'ın uyuşmazlığının reddedilmesi.
- Cross-tenant matris testi: her endpoint için A kiracısı kullanıcısının B kiracısının kaynağına erişimi → `404`.
- PostgreSQL uyumluluk kontrolü (satır seviyesi izolasyon için değerlendirme notu; RLS kararı).

**Kabul kriterleri:** Endpoint × kaynak türü matrisinin tamamı cross-tenant testiyle kapsanır; hiçbir sorgu tenant filtresi olmadan çalışmaz.

## Faz 3 — Veri Bütünlüğü: Bileşik Benzersizlik ve Kısıtlamalar

**Amaç:** Veritabanının kendisi kuralları zorlasın.

- Tüm iş kısıtlarının `(tenant_id, ...)` bileşik olması; global `unique=True` yalnızca `tenants.slug` ve `user_sessions.refresh_token_hash` için kalması (CLAUDE.md kuralı 2).
- `CHECK` kısıtları: `km >= 0`, `liters >= 0`, `total_amount >= 0`, rol ve durum enum'ları.
- Yabancı anahtar (FK) tutarlılığı: `ModuleRecord`, `FuelRecord`, `DailyKmLog` için tenant ile birlikte kompozit FK.
- Kullanıcı kimlikleri: tenant bazlı `username`, `email`, `phone` tekilliği (mevcut ayrımın doğrulanması).
- `Vehicle.plate_norm` ve `FuelRecord` çift kayıt koruması için `row_hash` kapsamının netleştirilmesi.
- `FuelRecord` ile `ModuleRecord(module_key="fuel")` arasında tek veri kaynağı kararı.
- Tarih alanlarının tipinin standartlaştırılması (`DateTime` tek tip, UTC).

**Kabul kriterleri:** Doğrudan DB seviyesinde kısıt ihlali denemeleri (ör. negatif km) reddedilir; her kısıt için test vardır.

## Faz 4 — Kurum Yönetimi ve Yaşam Döngüsü

**Amaç:** Kurumların ve kullanıcıların tam yaşam döngüsünün yönetilmesi.

**Kurum (tenant) yaşam döngüsü:** `provisioning → active → suspended → (reactivated) → archived → purged`
- Askıya alma: yeni giriş ve yazma engellenir, okuma politikası tanımlanır.
- Plan ve kota alanları (kullanıcı sayısı, araç sayısı) ve kota aşım davranışı.
- Kurum kapatma: soft delete, veri saklama süresi, kalıcı silme (purge) işlemi ve onay.
- Platform yöneticisi paneli için yönetim uç noktaları (platform anahtarı ile).

**Kullanıcı yaşam döngüsü:** `invited → pending → active → suspended → deactivated`
- Davet akışı (tek kullanımlık, süreli token), başvuru onayı, rol değişikliği, pasifleştirme, yeniden aktifleştirme.
- Kullanıcı silme yerine pasifleştirme; denetim izi korunur.
- Son aktif admin koruması (Faz 1'de başlar, burada genelleştirilir).

**Kabul kriterleri:** Her geçiş için izin verilen ve verilmeyen durum testleri; askıya alınmış kurumun tüm kullanıcılarının erişimi kesilir.

## Faz 5 — Granüler Yetki Matrisi (RBAC)

**Amaç:** Üç sabit rol yerine izin (permission) tabanlı, kuruma özel yetkilendirme.

- İzin modeli: `resource:action` (ör. `vehicle:read`, `vehicle:update_field`, `module:create`, `user:approve`, `backup:restore`).
- Rol = izin kümesi; roller kurum bazında özelleştirilebilir, sistem rolleri salt okunur.
- Alan düzeyinde yetki: personelin yalnızca `km, status, garage, tire, note, photo` alanlarını değiştirebilmesinin izin modeline taşınması.
- Kapsam (scope) kuralları: `own` (kendi zimmetli aracı) / `unit` (birim) / `tenant` (tüm kurum).
- Yetki değerlendirmesinin tek bir yerde (policy katmanı) yapılması; endpoint'lerde dağınık `role` kontrollerinin kaldırılması.
- Yetki matrisi dokümantasyonu ve kontrol testi (her endpoint bir izinle eşleşmeli).

**Kabul kriterleri:** Yetki matrisi tablosu ile testler birebir eşleşir; yeni bir endpoint izin tanımı olmadan merge edilemez (test ile zorlanır).

## Faz 6 — SaaS Oturum Sistemi

**Amaç:** Çok cihazlı, izlenebilir ve güvenli oturum yönetimi.

- Oturum (refresh token) ailesi (token family): rotasyonda yeniden kullanım tespit edilirse tüm aile iptal edilir.
- Hareketsizlik zaman aşımı (idle timeout) ve mutlak oturum süresi.
- Kullanıcının açık oturumlarını listeleyip tek tek sonlandırabilmesi (cihaz bilgisi, IP, son kullanım).
- `logout-all` ve parola değişiminde diğer oturumların kapatılması (mevcut davranışın genişletilmesi).
- Erişim token'ı kısa ömürlü; sunucu tarafında `session_id` doğrulaması zorunlu (mevcut yapı korunur).
- `Tenant.is_active` ve `User.approval_status` kontrollerinin refresh yolunda da yapılması (savunma derinliği).

**Kabul kriterleri:** Çalınmış bir refresh token'ın yeniden kullanımı tüm oturumları kapatır; testle kanıtlanır.

## Faz 7 — Parola Güvenliği ve Erişim Engelleme

**Amaç:** Hesap ele geçirme ve kaba kuvvet saldırılarına karşı katmanlı koruma.

- Parola politikası: uzunluk, karmaşıklık, kullanıcı adı/e-posta içermeme, yaygın parola listesi kontrolü.
- Hesap bazlı kilitleme: art arda N hatalı girişte geçici kilit (üssel geri çekilme).
- IP ve tenant bazlı hız sınırlama (rate limit) — başlangıçta bellek içi, üretimde Redis.
- Parola sıfırlama akışı: süreli, tek kullanımlık, token hash'li saklanan bağlantı.
- Opsiyonel çok faktörlü doğrulama (TOTP) altyapısı; kurum bazında zorunlu yapılabilir.
- Parola hash parametrelerinin (Argon2id) periyodik yükseltilmesi (`check_needs_rehash` zaten var; test ile doğrulanır).
- Hassas olay denetimi: başarısız girişler, kilitlenmeler, parola sıfırlamalar audit log'a yazılır.
- Kullanıcı enumerasyonunu önleyen genel hata mesajları (mevcut "kullanıcı bulunamadı" mesajlarının sadeleştirilmesi).

**Kabul kriterleri:** Kilit ve rate limit testleri; sıfırlama token'ı tek kullanımlık ve süreli; hata mesajları kullanıcı varlığını ifşa etmez.

## Faz 8 — Veritabanı Migration ve Performans

**Amaç:** Şema değişikliklerinin güvenli yönetimi ve büyük veride performans.

- Alembic kurulumu; mevcut şemanın baseline migration olarak işaretlenmesi.
- `create_all` kullanımının kaldırılması; her şema değişikliği migration ile.
- Migration testi: boş DB'de ve mevcut bir kopyada `upgrade`/`downgrade` (ileri ve geri).
- SQLite (geliştirme) ve PostgreSQL (üretim) ile çalışan tek bir şema; dialect farklarının belgelenmesi.
- İndeks denetimi: tenant + sık filtrelenen alanlar için bileşik indeksler (`tenant_id, plate_norm`, `tenant_id, module_key, created_at` vb.).
- Liste uç noktalarında sayfalama (`limit`/`cursor`), `DailyKmLog` ve audit log için üst sınır.
- N+1 sorgu tespiti (test ortamında SQL sayım testi).
- Bağlantı havuzu (pool) ayarları, uzun işlemlerin (toplu içe aktarma) parçalara bölünmesi.

**Kabul kriterleri:** Migration'lar hem yukarı hem aşağı çalışır; liste uç noktaları sabit sorgu sayısı ile çalışır; büyük veri setiyle ölçüm raporu.

## Faz 9 — Yedekleme Stratejileri

**Amaç:** Veri kaybına karşı ölçülebilir ve test edilmiş yedekleme.

- Üç katman: (1) otomatik tam DB yedeği, (2) kiracı bazlı dışa aktarma (mevcut `TenantBackupService`), (3) dış depolama (off-site) kopyası.
- Yedeklerin şifrelenmesi (at-rest) ve anahtar yönetimi.
- Saklama politikası (günlük/haftalık/aylık), dosya bütünlüğü (checksum zaten var; imza eklenmesi).
- Geri yükleme provası (restore drill): otomatik test ortamında periyodik geri yükleme ve doğrulama.
- Kiracı geri yüklemesinin yalnızca o kiracıyı etkilediğinin cross-tenant testi (mevcut testin genişletilmesi).
- RPO/RTO hedefleri tanımı ve izleme (yedek yaşı metriği).
- Üretimde PostgreSQL için PITR (nokta-zamanlı kurtarma) değerlendirmesi.

**Kabul kriterleri:** Restore provası başarıyla çalışır; yedek yaşı alarm eşiğinin altında kalır; şifresiz yedek dosyası üretilmez.

## Faz 10 — Production Altyapı Bileşenleri

**Amaç:** Uygulamanın güvenli şekilde yayına alınabilmesi.

- Ters vekil (reverse proxy) ve TLS sonlandırma; `/docs` ve `/openapi.json` üretimde kapalı.
- Konteyner: root olmayan kullanıcı, salt okunur dosya sistemi, minimal taban imaj, sağlık uç noktası (`/health`, `/ready`).
- Sırların yönetimi: `.env` yerine gizli yönetici (secrets manager); CI'da sır taraması.
- Yapılandırılmış (JSON) loglama, istek kimliği (request id), metrikler (Prometheus).
- Ortam ayrımı: `dev`, `staging`, `production`; üretimde zorunlu ayar doğrulaması (başlangıçta fail-fast).
- CI/CD: test → lint → güvenlik taraması (bağımlılık ve imaj) → imaj yayınlama → dağıtım.
- Güvenlik başlıkları (HSTS, CSP, X-Content-Type-Options), CORS'un ortama göre kısıtlanması.
- Yatay ölçekleme hazırlığı: oturum ve rate limit durumunun dış depoya taşınması (Faz 7 ile uyumlu).

**Kabul kriterleri:** Pipeline yeşil; staging ortamında uçtan uca smoke testi; üretim yapılandırması eksikse uygulama başlamaz.

## Faz 11 — Test Kapsamı ve Kalite Kapıları

**Amaç:** Tüm fazların test altyapısının sürdürülebilir hale getirilmesi.

- Test piramidi: birim (servis ve policy), entegrasyon (API + DB), uçtan uca (tarayıcı).
- Kapsam eşiği: backend satır kapsamı ≥ %85, servis ve policy katmanı ≥ %95; CI'da kapı.
- Yetki ve izolasyon matrisinin otomatik üretilmesi ve her endpoint için test zorunluluğu.
- Özellik tabanlı (property-based) testler: rastgele tenant/kullanıcı çiftleriyle izolasyon.
- Frontend: Vitest (birim) ve Playwright (uçtan uca); giriş, kayıt onayı, araç düzenleme akışları.
- Sözleşme (contract) testleri: OpenAPI şemasının istemci ile uyumu.
- Mevcut `pytest.ini` temizliği (`-x` kaldırılması, `-W ignore` yerine seçici uyarı yönetimi).
- Lint ve tip denetimi (ruff, mypy; ESLint).

**Kabul kriterleri:** CI'da kapsam kapısı aktif; tüm yetki matrisi hücreleri testle kapsanır; frontend kritik akışları e2e testten geçer.

---

## Proje Eksikleri: Kapanış Durumu (2026-12-18)

Bu tablo `feature/proje-eksikleri` dalındaki durumu özetler. "Açık" olanlar mimari tasarım onayı bekler (CLAUDE.md kuralı).

| Kalem | Durum | Not |
|---|---|---|
| Topluluk dosyaları | Tamam | SECURITY, CONTRIBUTING, CODE_OF_CONDUCT, issue ve PR şablonları |
| Lisans | Tamam | Tescilli (tüm haklar saklı). Telif sahipliği (kurum işi mi?) ve hukuki inceleme önerilir |
| parseTRNum "1.000" kusuru | Tamam | Üç haneli nokta grubu binlik sayılır; "1.5" ondalık kalır |
| FinancialDashboard prop değiştirme | Tamam | Filtre `update-filter` olayıyla gider; e2e testi var |
| 429 yanıtı ve Retry-After | Tamam | Giriş ve parola sıfırlama limitleri; hesap kilidinde başlık yok |
| 409 çakışma mesajı | Mevcut | Sunucu Türkçe mesaj döner ve arayüz gösterir |
| Playwright e2e | Tamam (yerelde) | 3/3 geçti; GitHub CI'da henüz çalıştırılmadı |
| Docker imajları | Kısmen | `ecofleet-api` ve `ecofleet-ui` derlendi; compose yığını (TLS, salt okunur kök) uçtan uca denenmedi |
| GitHub CI | Açık | Yerel eşdeğer kontroller geçti; ilk gerçek çalıştırma push sonrası |
| Yol haritası Faz 12–13 | Tamam | Bu tablo ve faz özeti tablosu |
| Gelişmiş raporlama | Açık | Tasarım onayı bekliyor (öneri A: sunucu tarafı toplulaştırma uçları) |
| km ve tarih alanları metin | Açık | Faz 8'de ertelenen tip migrasyonu; raporlamanın önkoşulu |
| Sayfalama arayüzü | Açık | API hazır (`limit`, `offset`, `X-Total-Count`); varsayılan tüm kayıtları döner |
| TOTP | Açık | Tasarım gerekir |
| Parola sıfırlama arayüzü | Açık | API hazır; ekran eklenecek |
| SMTP | Açık | Gönderim için kurum SMTP bilgisi gerekir |
| Redis | Açık | Yatay ölçekleme için tasarım gerekir (hız sınırı ve kilitler şu an süreç içi) |

## Açık Kararlar (Onay Bekleyenler)

1. Üretim veritabanı: PostgreSQL 17 kararı verildi ve Faz 12'de uygulandı.
2. Rate limit ve oturum deposu: şu an bellek içi. Redis kararı açık (yukarıdaki tabloya bakın).
3. Kiracı izolasyonu: uygulama katmanı (repository) mi, yoksa PostgreSQL RLS mi? (Öneri: önce uygulama katmanı, RLS'i Faz 8 sonrası değerlendirme.)
4. Yakıt verisi: `FuelRecord` tablosu mu, `ModuleRecord` mu tek kaynak?
