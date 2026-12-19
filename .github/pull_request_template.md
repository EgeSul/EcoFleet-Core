## Ne değişti?

<!-- Kısa özet. Hangi sorunu çözüyor? -->

## Nasıl test edildi?

- [ ] `pytest` geçti (kapsam kapısı dahil)
- [ ] `ruff check` ve `mypy core services` temiz
- [ ] Arayüz değiştiyse: `npm run lint`, `npm test`, `npm run build` geçti
- [ ] Yeni özellik için olumlu ve cross-tenant negatif testler eklendi

## Güvenlik kontrolü

- [ ] Her sorgu `tenant_id` ile filtreleniyor (yeni uç noktalar dahil)
- [ ] Yeni benzersizlik kısıtı `(tenant_id, ...)` bileşik
- [ ] Sır, `.env` veya gerçek kişisel veri eklenmedi

## Geri alma planı

<!-- Sorun çıkarsa nasıl geri alınır? Veri migrasyonu varsa downgrade adımı nedir? -->
