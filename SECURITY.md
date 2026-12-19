# Güvenlik Politikası

EcoFleet-Core, kurumsal filo verisi taşıdığı için güvenlik açıklarını ciddiye alır. Lütfen bir açık bulduğunuzu düşünüyorsanız bu sayfadaki adımları izleyin.

## Desteklenen sürümler

Güvenlik düzeltmeleri yalnızca `main` dalındaki en güncel sürüm için yapılır. Eski sürümler için ayrı bakım yapılmaz.

| Sürüm | Destek |
| --- | --- |
| `main` (en güncel) | Evet |
| Diğer her şey | Hayır |

## Açığı nasıl bildirirsiniz

**Açığı herkese açık bir issue, pull request veya yorumla paylaşmayın.** Bunun yerine şu yollardan birini kullanın:

1. **GitHub özel bildirimi:** Deponun **Security** sekmesinden **Report a vulnerability** ile özel bir danışma açın. (Bu özellik depo sahibi tarafından etkinleştirilmiş olmalıdır.)
2. **E-posta:** `egesul1881@gmail.com` adresine yazın. Konu satırına `[EcoFleet-Core güvenlik]` ekleyin.

Bildiriminizde şunları belirtin:

- Etkilenen sürüm veya commit
- Adım adım yeniden üretme yöntemi
- Olası etki (ör. kiracılar arası veri sızıntısı, kimlik doğrulama atlatma)
- Varsa kanıt veya örnek istek. Gerçek parola, token veya kişisel veri eklemeyin; yerine sahte veri kullanın.

## Yanıt süresi (hedef)

- İlk yanıt: en geç 5 iş günü içinde.
- Doğrulanan açıklar için düzeltme planı ve tahmini süre paylaşılır. Ciddiyet değerlendirmesi ve düzeltme takvimi açığın etkisine göre belirlenir.
- Düzeltme yayımlandıktan sonra, bildirimi yapan kişi isterse adıyla teşekkür edilir.

Bu bir hedeftir; yasal bir taahhüt değildir.

## Kapsam

Kapsama girenler:

- Kiracılar arası veri erişimi (tenant izolasyonu) ve yetki atlatma
- Kimlik doğrulama, parola saklama, oturum ve hesap kilitleme mekanizmaları
- API ve arayüzdeki enjeksiyon, XSS, CSRF veya SSRF türü açıklar
- Docker imajı ve dağıtım yapılandırması (`Dockerfile`, `docker-compose.yml`, `EcoFleet.UI/nginx.conf`)

Kapsam dışı:

- Yalnızca yerel geliştirme ortamında (`.devdata/`, `baslat.bat`) kendi makinenizde oluşan sorunlar
- Demo veri setindeki (`deneme-veri/`) örnek bilgiler
- Üçüncü taraf bağımlılıkların bilinen açıkları. Bunlar için önce ilgili projeye bildirim yapın; depodaki `pip-audit` taraması da bu bağımlılıkları izler.

## Sır yönetimi

Bu depoda gerçek parola, API anahtarı, `.env` dosyası veya özel anahtar bulunmamalıdır. Böyle bir şey fark ederseniz yukarıdaki yollardan bildirin. Yanlışlıkla commit edilmiş bir sırrı bildirdikten sonra, sırrı değiştirin; yalnızca dosyadan silmek yeterli değildir, çünkü git geçmişinde kalır.
