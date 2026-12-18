# Katkı Rehberi

EcoFleet-Core'a katkıda bulunmak istediğiniz için teşekkürler. Bu rehber, değişikliğinizin projenin güvenlik ve mimari kurallarıyla uyumlu kalmasını sağlar.

## Başlamadan önce

- **Doğrudan `main` dalına değişiklik göndermeyin.** Her iş için ayrı bir dal açın: `feature/<konu>` (ör. `feature/rapor-motoru`) veya düzeltme için `fix/<konu>`.
- **Büyük mimari değişiklikler** (yeni veri modeli, kimlik doğrulama, yetki, dağıtım) için önce bir issue açın ve tasarımı tartışın. Bu tür işlerde kod yazmadan önce kısa bir tasarım özeti (3–5 madde ve olası uç durumlar) hazırlanır.
- Güvenlik açığı bulduysanız issue açmayın; [SECURITY.md](SECURITY.md) dosyasındaki adımları izleyin.

## Geliştirme ortamı

Windows kullanıyorsanız en kısa yol `baslat.bat` dosyasıdır. Bu dosya Docker üzerinde PostgreSQL'i başlatır, sanal ortamı kurar, deneme verisini yükler ve arayüzü açar.

Gereksinimler: Python 3.14, Node.js 22 ve Docker (PostgreSQL 17 için). Elle kurmak için:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-dev.txt
```

Arayüz için Node.js 22 gerekir:

```powershell
cd EcoFleet.UI
npm ci
```

## Kontroller

Pull request açmadan önce şu komutların hepsi geçmelidir. CI aynı komutları çalıştırır.

```powershell
ruff check core routers services scripts main.py EcoFleet.API tests alembic
mypy core services
pytest --cov --cov-report=json:coverage.json
python scripts/check_coverage.py coverage.json
```

Arayüz için:

```powershell
cd EcoFleet.UI
npm run lint
npm test
npm run build
```

## Kodlama kuralları

Bu kurallar projenin güvenlik çekirdeğidir; değişiklik bunları bozmamalıdır.

1. **Kiracı izolasyonu:** Her okuma, güncelleme ve silme sorgusu oturumdaki `tenant_id` ile filtrelenir. Başka kiracının kaydına kimlik numarasıyla erişim `404` döner.
2. **Bileşik benzersizlik:** Global `unique=True` eklenmez. İş kısıtları `(tenant_id, ...)` ile bileşik olur. İstisnalar: `tenants.slug` ve `user_sessions.refresh_token_hash`.
3. **Kimlik doğrulama bütünlüğü:** Argon2id parola doğrulaması, `UserSession` oturum takibi ve `Tenant.is_active` kontrolü kaldırılmaz veya zayıflatılmaz.
4. **Sır yok:** `.env`, parola, API anahtarı veya gerçek veri koda ya da commit'e girmez. Örnekler `.env.example` içinde ve sahte değerlerle tutulur.
5. **Test zorunluluğu:** Her yeni özellik için hem olumlu senaryo hem de başka kiracıdan erişimin reddedildiği (cross-tenant negatif) senaryo yazılır.

## Commit ve pull request

- Commit mesajı biçimi: `tür(kapsam): açıklama`. Türler: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Örnek: `fix(ui): binlik ayraçlı sayılar doğru okunuyor`.
- Pull request açıklamasında şunlar yer alsın: ne değişti, nasıl test edildi, geri alma planı.
- Her commit tek bir amaca hizmet etsin. Biçimlendirme değişikliği ile davranış değişikliğini ayrı commit'lere koyun.

## Lisans

Bu yazılım tescilli lisansla yayımlanır. Dış katkılar yalnızca lisans verenin önceden yazılı onayıyla kabul edilir; katkı göndermeden önce bir issue açarak iletişime geçin. Katkı koşulları `LICENSE` dosyasının 6. bölümündedir ve göndermeden önce okunmalıdır.

## Davranış kuralları

Katılımcılar [Davranış Kuralları](CODE_OF_CONDUCT.md) dosyasına uyar.
