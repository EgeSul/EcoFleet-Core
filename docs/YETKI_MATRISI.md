# EcoFleet Yetki Matrisi

Bu dosya `core/permissions.py` içinden üretilir ve testle doğrulanır.
Hedefe bağlı kurallar (ör. yetkili bir admin hesabına dokunamaz, son aktif admin korunur) bu matrise dahil değildir.

| İzin | Personel | Yetkili | Admin |
|---|:---:|:---:|:---:|
| `audit:read` | – | – | ✓ |
| `backup:create` | – | – | ✓ |
| `backup:export` | – | – | ✓ |
| `backup:restore` | – | – | ✓ |
| `daily_km:read` | ✓ | ✓ | ✓ |
| `module:bulk_import` | – | ✓ | ✓ |
| `module:create` | ✓ | ✓ | ✓ |
| `module:delete` | – | ✓ | ✓ |
| `module:read` | ✓ | ✓ | ✓ |
| `notification:manage` | – | ✓ | ✓ |
| `notification:read` | – | ✓ | ✓ |
| `tenant:read` | ✓ | ✓ | ✓ |
| `user:approve` | – | ✓ | ✓ |
| `user:assign_admin` | – | – | ✓ |
| `user:create_direct` | – | ✓ | ✓ |
| `user:invite` | – | ✓ | ✓ |
| `user:manage_status` | – | ✓ | ✓ |
| `user:read` | – | ✓ | ✓ |
| `vehicle:create` | – | ✓ | ✓ |
| `vehicle:delete` | – | ✓ | ✓ |
| `vehicle:read` | ✓ | ✓ | ✓ |
| `vehicle:update` | – | ✓ | ✓ |
| `vehicle:update_own_fields` | ✓ | ✓ | ✓ |
