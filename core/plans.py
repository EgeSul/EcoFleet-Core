# Plan başına kota. None = sınırsız (karar: araç ve kullanıcı sayısında limit yok).
# Plan alanı faturalama/özellik ayrımı için korunur; sayı sınırı gerektiğinde buradan değer verilir.
# Mantık dışı büyüklükteki istekler (ör. tek seferde 5000'den fazla toplu satır) ayrıca şema seviyesinde sınırlanır.
PLAN_LIMITS = {
    "demo": {"users": None, "vehicles": None},
    "basic": {"users": None, "vehicles": None},
    "pro": {"users": None, "vehicles": None},
    "enterprise": {"users": None, "vehicles": None},
}
