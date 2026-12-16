# EcoFleet-Core: Geçmiş Analizi ve Öğrenme Raporu

Bu belge, yol haritasının ilk sekiz fazında verilen kararları, her birinin alternatiflerini ve bedelini anlatır. Amaç projeyi anlamak ve benzer bir sistemi kendi başına kurabilmek.

## 1. Durum

- Tamamlanan fazlar: 1–8 (Faz 9 tasarlandı, kodlanmadı).
- Otomatik testler: 79 toplanan test (parametrikler dahil).
- Ana dal: `origin/main`, Faz 7'ye kadar birleştirilmiş. Faz 8 `feature/faz-08-migrasyon-performans` branch'inde.
- Veritabanı: geliştirmede SQLite, üretim hedefinde PostgreSQL. İki motor da destekleniyor; bu hem karmaşıklık hem de risk demek (bkz. K7).

## 2. Nasıl ilerledik

Süreç her fazda aynı döngüyü izledi:

1. Yol haritasından bir faz seçildi (`docs/SAAS_ROADMAP.md`).
2. Mevcut koda bakılıp kısa bir tasarım özeti ve uç durumlar yazıldı.
3. Kullanıcı onayı beklendi (CLAUDE.md kuralı).
4. Ayrı bir branch'te kod ve test yazıldı, testler çalıştırıldı.
5. Commit ve push yapıldı.

**Neden bu süreç?** Büyük bir sistemde yanlış bir mimari karar, sonraki on kararı da yanlış yönlendirir. Her fazı küçük ve onaylı tutmak, yanlış yola uzun süre gitmeyi engeller. Bedeli ise yavaşlık ve her fazda onay turu.

## 3. Büyük kararlar: ne yaptık, ne seçebilirdik, neden

### K1. Teknoloji yığını: FastAPI + SQLAlchemy + Vue

- **Yaptığımız:** Python ile FastAPI (API), SQLAlchemy (ORM), Vue (arayüz).
- **Alternatifler:**
  - Django: ORM, yönetim paneli ve kimlik doğrulama hazır gelir. Hızlı başlanır ama özelleştirme ağırlaşır.
  - Flask: daha hafif, ama doğrulama ve belgelendirme için ek kütüphaneler gerekir.
  - NestJS (TypeScript): arayüzle aynı dil, tip güvenliği güçlü.
- **Neden FastAPI:** Pydantic ile istek doğrulaması, otomatik OpenAPI belgesi, bağımlılık enjeksiyonu (`Depends`) ile yetki kontrolünü uç noktalara bağlamak kolay. Bu projede yetki ve kiracı kontrolleri tam bu mekanizmayla yapıldı.
- **Bedel:** Pydantic yerine uç noktalarda ham `dict` döndürüldü (`vehicle_to_dict` gibi). Tip güvenliği bu yüzden zayıf kaldı.

### K2. Çok kiracılılık: paylaşımlı veritabanı + `tenant_id`

- **Yaptığımız:** Tüm kiracılar aynı veritabanında; her tabloda `tenant_id` var; sorgular `TenantScope` üzerinden filtreleniyor.
- **Alternatifler:**
  - Kiracı başına şema (PostgreSQL schema): veri ayrımı daha net, ama yüzlerce şemada migration çalıştırmak zahmetli.
  - Kiracı başına veritabanı: en güçlü izolasyon, ama bakım ve maliyet en yüksek.
  - PostgreSQL Row-Level Security (RLS): izolasyon veritabanı seviyesinde zorlanır. En sağlam seçenek, ama SQLite'ta yok ve bağlantı başına oturum değişkeni gerektirir.
- **Neden paylaşımlı model:** En ucuz, tek migration ve tek yedek. SaaS başlangıcı için yaygın tercih.
- **Bedel ve önlemler:** Bir sorguda `tenant_id` unutulursa veri sızar. Bunu önlemek için:
  - `TenantScope.query` tenant kapsamını zorunlu kılar.
  - AST tabanlı statik test, router'larda kapsam dışı `db.query` kullanımını yasaklar.
  - Çapraz kiracı matrisi testleri (Firma A'nın tokeniyle Firma B'nin kaynağına erişim → 404).
- **Açık kalan:** RLS, defense-in-depth olarak PostgreSQL geçişinden sonra eklenebilir.

### K3. Kimlik doğrulama: kendi HMAC token'ı + veritabanında oturum

- **Yaptığımız:** Kısa ömürlü erişim tokenı (HMAC imzalı, 15 dk), uzun ömürlü yenileme tokenı (veritabanında hash olarak; her yenilemede döner), oturum satırı (`user_sessions`).
- **Alternatifler:**
  - JWT (standart format, `PyJWT`): standart ve tanınır, ama sunucu tarafı iptal için ek mekanizma gerekir.
  - Sunucu tarafı çerez oturumu: iptal kolay, ama SPA ve mobil için CSRF ve çapraz köken yönetimi gerekir.
  - OAuth/OIDC sağlayıcısı (Keycloak, Auth0): en kurumsal yol; kurulum ve bağımlılık maliyeti yüksek.
  - Hazır kütüphane (fastapi-users): hızlı, ama kiracı ve oturum politikaları için yine uyarlama gerekir.
- **Neden stateful oturum:** Askıya alma, pasifleştirme, parola sıfırlama ve "bu cihazı kapat" gibi anında iptal gereksinimleri var. Yalnızca JWT ile bu zor.
- **Bedel ve dürüst eleştiri:** Erişim tokenı standart bir JWT değil; kendi formatımız. Bu, kriptografi gibi "kendin yazma" alanında bir risk. Öneri: erişim tokenını standart JWT'ye (`PyJWT`) taşımak.

### K4. Parola saklama: Argon2id

- **Yaptığımız:** `argon2-cffi` ile Argon2id; giriş sırasında parametre eskiyse yeniden hash'leme.
- **Alternatifler:** bcrypt (yaygın, bellek-hard değil), PBKDF2 (NIST uyumlu, GPU'ya daha açık), scrypt.
- **Neden:** OWASP'ın birinci önerisi; bellek yoğun olduğu için GPU saldırılarını zorlaştırır.
- **Bedel:** Yerel derleme gerektiren bir bağımlılık (`argon2-cffi`).

### K5. Yetkilendirme: izin matrisi (RBAC) ve sabit roller

- **Yaptığımız:** 23 izin, üç sistem rolü (personel, yetkili, admin); her uç bir izin bağımlılığı ile korunuyor; rol × uç testleri var.
- **Alternatifler:**
  - Kurum bazlı özel roller: esnek, ama yeni tablo ve yönetim ekranı gerektirir (ertelendi).
  - ABAC (nitelik tabanlı): çok esnek, ama karmaşık ve test etmesi zor.
  - Harici politika motoru (OPA, Casbin): merkezi politika, ek servis maliyeti.
- **Neden:** Üç rol ihtiyacı karşılıyor; kod içinde tek matris okunabilir ve testlenebilir.
- **Bedel:** Yeni bir rol istendiğinde kod değişir. Hedef-bağımlı kurallar (yetkili bir admin'e dokunamaz) izin tablosunun dışında, router içinde yaşıyor. Bu bilinçli bir ayrım.

### K6. Şema değişimi: `create_all`'dan Alembic'e

- **Yaptığımız:** Başlangıçta uygulama açılışında `create_all` çalışıyordu. Sonra Alembic ile taban sürüm (`0001_baseline`, mevcut şema) ve performans sürümü (`0002`). Mevcut kurulumlar için sürümsüz kurulumda sapma kontrolü.
- **Alternatifler:**
  - En baştan Alembic ile her değişikliği migration olarak yazmak: en temiz yol.
  - Flyway veya düz SQL dosyaları: Java ekosistemi, ama her yerden çalışır.
  - Hiç migration yok, veriyi JSON ile taşımak: basit, ama kayıp ve kesinti riski yüksek.
- **Neden bu yol:** Geçmiş şema zaten vardı; geriye dönük tüm migration zinciri yazmak yerine mevcut şemayı taban almak daha hızlı.
- **Bedel:** Eski kurulumların hangi durumda olduğunu bilmiyoruz; `migrate.py` bunu sapma kontrolüyle tahmin ediyor. Gerçek geçmiş olmadığı için geri dönüş sınırlı.

### K7. Veritabanı: SQLite ve PostgreSQL birlikte

- **Yaptığımız:** Varsayılan SQLite (sıfır kurulum), üretim hedefi PostgreSQL (`DATABASE_URL`), docker-compose'da PostgreSQL servisi.
- **Alternatifler:**
  - En baştan yalnızca PostgreSQL: testlerde gerçek PostgreSQL (Docker veya testcontainers). Daha az koşul, daha az sürpriz.
  - Yalnızca SQLite: basit ama eşzamanlılık ve üretim için yetersiz.
- **Neden çift destek:** Geliştirmeyi kolaylaştırdı ve testleri hızlı tuttu (bellek içi SQLite).
- **Bedel (ağır):** İki motorda farklı davranışlar:
  - SQLite'ta yabancı anahtarlar varsayılan kapalı; `PRAGMA foreign_keys=ON` gerekti.
  - Kısmi indeks için iki ayrı `where` parametresi gerekti.
  - SQLite'ta tablo değiştirmek için "batch" modu gerekti.
  - Sorgu planları iki motorda farklı; PostgreSQL'de yapılan performans testleri SQLite'ta doğrulanamıyor.
- **Sonuç:** Bu bedel, PostgreSQL'e tek motor olarak geçmeyi gerekli kılıyor (bkz. §6).

### K8. Yedekleme: JSON dışa aktarımı

- **Yaptığımız:** Veritabanı yedeği ve kiracı dışa aktarımı JSON olarak; checksum SHA-256 ile.
- **Alternatifler:**
  - Veritabanı motorunun kendi yedeği (`pg_dump`, SQLite yedek API'si): tutarlı ve hızlı, ama taşınabilirlik düşük.
  - Dosya kopyası: SQLite'ta tehlikeli (yazma sırasında tutarsız).
  - Artımlı yedek ve PITR: en güçlü, en karmaşık.
- **Neden JSON:** İnsan tarafından okunabilir, kiracı bazlı geri yükleme mümkün. Ama gerçek bir veritabanı yedeği değil.
- **Bedel:** Şifreleme yok, dış kopya yok, geri yükleme provası yok. Bunlar Faz 9'un konusu.

### K9. Kısıtlar: hem veritabanında hem uygulamada

- **Yaptığımız:** Kısıtlar (`UNIQUE`, `CHECK`, bileşik yabancı anahtar) veritabanında; aynı kurallar uygulama doğrulamasında da (`validate_*`).
- **Alternatifler:** Yalnızca uygulamada (hızlı, ama bir hata veriyi bozar) ya da yalnızca veritabanında (hata mesajları zayıf).
- **Neden iki katman:** Uygulamadaki bir hata, veritabanı kısıtıyla yakalanır. Kullanıcıya anlamlı mesaj uygulama katmanından gelir.
- **Bedel:** Aynı kuralın iki yerde tanımlanması; `USER_ROLES` gibi sabit listeler tek yerden (`models.py`) kullanılarak azaltıldı.

### K10. Veri modeli: metin alanları ve JSON yükü

- **Yaptığımız:** Araç tablosu 52 metin kolonlu (Excel dışa aktarımına uyum); modül kayıtları `payload_json` metni; tarihler metin.
- **Alternatifler:** Tipli kolonlar, normalize edilmiş tablolar, `DateTime` ve sayısal `km`.
- **Neden:** Mevcut arayüz ve Excel akışı metne dayalıydı; değişiklik büyük bir yeniden yazım demekti.
- **Bedel (bizi ısıran):** Metin km alanı bozuk değerlerle 500 hatası üretti (`float("abc")`). Bunu doğrulama katmanı ile çözdük ama kök neden hâlâ duruyor. Tarih karşılaştırmaları ve sorgular da zor.
- **Öneri:** Ayrı bir faz olarak tipli şemaya geçiş; önce veri temizliği.

### K11. Sayfalama: offset + isteğe bağlı limit

- **Yaptığımız:** `limit` ve `offset` (en fazla 5000), toplam sayı `X-Total-Count` başlığında; varsayılan davranış korundu.
- **Alternatifler:** Keyset (cursor) sayfalama: derin sayfalarda çok daha hızlı; ama arayüz değişikliği gerekir.
- **Neden:** Arayüz değişmeden geri uyumlu. **Bedel:** Çok büyük tablolarda `OFFSET` yavaşlar.

### K12. Hız sınırı ve hesap kilidi

- **Yaptığımız:** Bellek içi kayan pencere (kimlik + IP) ve veritabanında hesap kilidi sayacı.
- **Alternatifler:** Redis tabanlı sınır (çok sunucuda tutarlı), ağ geçidi (nginx, API gateway) sınırı.
- **Neden:** Tek sunucuda yeterli ve bağımlılıksız. **Bedel:** Birden fazla süreç veya sunucuda sınır aşılır. Kilit sayacı veritabanında olduğu için bu kısım tutarlı.

### K13. Commit stratejisi: `flush` ve tek commit

- **Yaptığımız:** Toplu yazmalarda denetim ve günlük KM kayıtları `flush` ile, en sonda tek `commit`.
- **Alternatifler:** Her yardımcı kendi commit'ini yapar (basit, ama yavaş ve kısmi yazım riski).
- **Neden:** Performans ve tutarlılık. **Bedel:** Çağıranın işlem sınırını doğru yönetmesi gerekir; `autoflush=False` olduğu için sonraki sorgular için `flush` şart.

### K14. Platform yönetimi: paylaşımlı anahtar

- **Yaptığımız:** Kurum açma, askıya alma, arşivleme ve kalıcı silme `X-Platform-Key` ile korunuyor; anahtar yoksa uç nokta kapalı.
- **Alternatifler:** Platform yöneticileri için ayrı kullanıcılar ve MFA; ayrı yönetim arayüzü; IP kısıtı.
- **Neden:** Basit ve test edilebilir. **Bedel:** Anahtar sızarsa tüm kurumlar tehlikede. Öneri: anahtar rotasyonu ve ayrı platform kullanıcıları.

### K15. Silme: arşiv, bekleme süresi, sonra kalıcı silme

- **Yaptığımız:** Kurum önce arşivlenir (geri alınamaz), 30 gün sonra kurum kodu onayıyla kalıcı silinir, silmeden önce JSON arşivi yazılır.
- **Alternatifler:** Anında silme (basit, ama geri dönüşsüz ve yasal risk); yumuşak silme (kayıtta bayrak, veri şişer).
- **Neden:** Denetim ve yanlışlıkla silmeye karşı koruma. **Bedel:** Silinmeyi bekleyen veri ve arşiv yönetimi.

## 4. Yapılan hatalar ve öğrenilen dersler

Dürüst bir değerlendirme için bunlar önemli:

1. **Sessiz alan ezmesi (`origin/main`):** Altı modelde `tenant_id` iki kez tanımlanmıştı. Python'da sınıf gövdesinde aynı isimle ikinci tanım birincinin üzerine yazar; yabancı anahtar sessizce kayboldu. Testler geçiyordu çünkü kod her zaman `tenant_id` yazıyordu. **Ders:** Bir kolonun veritabanında gerçekten var olup olmadığını test etmek, yalnızca davranışı test etmekten farklıdır. Yinelenen tanımları yakalayan bir statik test eklenmeli.

2. **Kırık toplu içe aktarma:** Faz 2'de `db.query(...)` `scope.query(...)`'e çevrilirken, bir sütun sorgusu (`ModuleRecord.row_hash`) model beklediği için 500 üretti. Bu, Faz 5'teki rol × uç matrisi testi tarafından yakalandı. **Ders:** Her uç için en az bir gerçek istek içeren test. Mevcut testler bu ucu hiç çağırmamıştı.

3. **Metin km ve 500 hatası:** Girdi sınırda doğrulanmadığı için bozuk değer sunucuyu düşürdü. **Ders:** Doğrulama kullanıcı girdisinin girdiği yerde yapılmalı; ve dönüşümler (`float`) güvenli sarmalanmalı.

4. **Düzenleme betiklerinin satır sonu hatası:** Dosyaları Python betikleriyle yeniden yazarken CRLF satır sonları iki kez yazıldı ve her satırdan sonra boş satırlar çoğaldı. Testler yine geçti. **Ders:** Biçim hatalarını testler yakalamaz; düzenleme sonrası dosya biçimi kontrol edilmeli. Mümkünse düzenleme araçları kullanılmalı.

5. **Kişisel e-posta commit'lerde:** Git kimliği global yapılandırmadan geliyordu ve push öncesi fark edildi. Commit'ler nötr kimlikle yeniden yazıldı (yalnızca yerel olanlar). **Ders:** Push öncesi `git log --format` ile yazar kontrolü yapılmalı; repo-yerel kimlik ayarlanmalı.

6. **Dallanma ve ana dal ayrışması:** Fazlar birbirine bağlı dallar (`stacked`) olarak açıldı. Ana dal bu arada birleştirildiği için çakışmalar çıktı ve rebase gerekti. **Ders:** Küçük ve sık birleşen PR'lar, uzun zincirlerden daha az acı verir.

7. **Test beklentisini değiştirme riski:** Bazı testlerde beklenen durum değiştirildi (oturum iptali sonrası 401 yerine 403 beklenmesi gibi). Bazıları doğru düzeltmeydi, bazıları gerçek bir davranış değişikliğini gizleyebilirdi. **Ders:** Önce "bu davranış doğru mu?" sorulmalı, sonra test değiştirilmeli. Her değişiklik commit mesajında gerekçelendirilmeli.

8. **Davranış değişiklikleri:** Yetki matrisiyle personelin bildirimleri okuması ve toplu modül içe aktarması kısıtlandı. Bunlar bilinçli kararlardı ama raporlanmalıydı; raporlandı. **Ders:** Güvenlik sıkılaştırmaları kullanıcıya görünür olmalı.

9. **Sayım yanıltması:** FastAPI sürümünde `app.routes` içinde dahil edilen router'lar tek tek görünmüyor; bu yüzden "11 route" gibi bir sayı yanıltıcı oldu. **Ders:** Sayım yerine davranış test edilmeli.

10. **Çıkarılan güvenlik olayı kaydı:** `main` birleşmesindeki `SecurityEvent` modeli yoktu; ilgili kod 500 üretiyordu. Kod kaldırıldı ve bu bilinçli olarak raporlandı. **Ders:** Eksik bir modele referans veren kod, yüklenmediği sürece fark edilmez.

## 5. Bugün bilerek bıraktığımız eksikler (dürüst liste)

- **Erişim tokenı standart değil.** Öneri: PyJWT.
- **Çok kurumlu kimlikte belirsiz giriş mesajı** kimlik varlığını açığa çıkarıyor (400 "birden fazla kurum").
- **Denetim ve platform arşivi şifrelenmiyor** (Faz 9 ele alacak).
- **Parola sıfırlama için arayüz yok**; sadece API var. Bağlantı SMTP olmadan üretimde gönderilemez.
- **Hız sınırı ve kilit sayaçları çok sunucuda tutarlı değil** (Redis gerekir).
- **Tarih ve km metin** (K10).
- **PostgreSQL üzerinde hiç test çalıştırılmadı.** Docker bu makinede çalışmadı. Migration ve kısıtların PostgreSQL'de doğrulanması kritik bir eksik.
- **Arayüz eski kalıyor:** Sayfalama ve yeni hata kodları (409, 429) arayüzde ele alınmıyor.
- **Demo kalıntıları:** `ECOFLEET_SEED_DEMO`, demo OTP modu (`.env.example`), `demo` kurum planı.

## 6. Demo'dan çıkış ve SQLite'tan PostgreSQL'e geçiş planı

İstek: tüm fazlar bittiğinde proje demodan çıksın ve SQLite yerine daha sağlam bir veritabanına geçsin. Önerilen yol:

**Faz 12: Üretime geçiş (PostgreSQL ve demo çıkışı)**

1. **Tek motor:** Üretim ve test PostgreSQL. SQLite ya yalnızca hızlı birim testleri için kalır ya da tamamen kaldırılır (karar gerekli).
2. **Testler PostgreSQL'de:** CI'da PostgreSQL servis konteyneri; tüm test paketi orada da çalışır. Bu, K7'deki farklılık riskini kapatır.
3. **Migration'lar PostgreSQL'de:** Kısmi indeks, `CHECK`, bileşik yabancı anahtar ve `0001`/`0002` PostgreSQL'de doğrulanır.
4. **Veri taşıma aracı:** SQLite'tan PostgreSQL'e tablo tablo, yabancı anahtar sırasıyla; satır sayıları ve checksum karşılaştırması; başarısızlıkta geri dönüş.
5. **Demo çıkışı:** `ECOFLEET_SEED_DEMO` kaldırılır, demo OTP modu kaldırılır, `demo` planı için adlandırma kararı verilir (ör. `trial`), demo verileri temizlenir.
6. **Yedek:** Faz 9'daki `pg_dump` tabanlı tam yedek ve geri yükleme provası; PostgreSQL'de gerçek PITR değerlendirmesi.
7. **Üretim ayarları:** `ECOFLEET_ENV=production` zorunlu, `DATABASE_URL` zorunlu, gizli değerler yalnızca ortam değişkenleriyle.

**Karar bekleyen iki nokta:**
- SQLite tamamen kaldırılsın mı, yoksa yalnızca testlerde kalsın mı?
- Demo planının yeni adı ne olsun?

## 7. Öğrenme yol haritası

Bu projeyi anlamak için şu sırayla okumanızı öneririm; her konunun kodda nerede olduğu parantez içinde:

1. **HTTP ve REST:** İstek/yanıt, durum kodları (401, 403, 404, 409, 429). (`routers/`)
2. **FastAPI bağımlılıkları:** `Depends` ile kimlik ve yetki. (`core/deps.py`, `core/permissions.py`)
3. **Veri modeli ve ORM:** Tablolar, ilişkiler, kısıtlar. (`EcoFleet.API/models.py`)
4. **İşlem (transaction) ve commit:** `flush` ile `commit` farkı. (`core/helpers.py` içindeki `_finish`)
5. **Çok kiracılılık:** Kapsam ve sızıntı riski. (`core/scope.py`, `test_tenant_security.py`)
6. **Kimlik doğrulama:** Parola hash'i (Argon2), token, oturum yenileme ve yeniden kullanım tespiti. (`core/security.py`, `routers/auth.py`)
7. **RBAC:** İzinler, roller, uç koruma. (`core/permissions.py`, `docs/YETKI_MATRISI.md`)
8. **Migration:** Taban sürüm, delta, sapma kontrolü. (`alembic/`, `scripts/migrate.py`)
9. **Test piramidi:** Birim, entegrasyon, güvenlik matrisi. (`test_tenant_security.py`)
10. **Güvenlik kavramları:** OWASP ASVS, parola politikası, hız sınırı, kilit, numaralandırma (enumeration).
11. **Dağıtım:** Docker, Compose, ortam değişkenleri. (`Dockerfile`, `docker-compose.yml`)

Önerim: her konu için bu belgedeki karar bölümünü okuyun, sonra ilgili kodu açıp testin ne kanıtladığına bakın. Test, kuralın yazılı hali olduğu için en iyi öğretici kaynaktır.

## 8. Kendimize dair değerlendirme

Hızlı üretim, kararların gerekçesini ve bedelini görünür kılmadan ilerlerse öğrenmeyi engeller. Bu nedenle her fazda tasarım özeti ve onay turu bilinçli bir tercihti. Yine de bazı kararları (K3 token formatı, K7 çift veritabanı motoru) başta daha sorgulamak gerekirdi. Bu rapor o sorgulamayı geriye dönük yapmak için yazıldı.
