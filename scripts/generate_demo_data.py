"""Deneme filo projesinin verisini üretir: deneme-veri/deneme.json (deterministik, sabit tohum).

Kullanım: python scripts/generate_demo_data.py
Aynı girdiyle her çalıştırmada aynı dosya üretilir; üretilen dosya git'te tutulur.
Alan adları arayüz yapılandırmasıyla (EcoFleet.UI/src/utils/fleetConfig.js) birebir aynıdır.
"""
import json
import os
import random
import sys
from datetime import date, timedelta

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "deneme-veri", "deneme.json")
TODAY = date(2026, 12, 17)
SEED = 20261217
VEHICLE_COUNT = 50

UNITS = ["Merkez", "Su Dağıtım", "Kanalizasyon", "Arıza Ekibi", "Yönetim"]
PERSONNEL = ["Ahmet Yılmaz", "Mehmet Demir", "Ayşe Kaya", "Fatma Çelik", "Ali Şahin", "Hüseyin Aydın", "Zeynep Arslan", "Emre Koç"]
MODELS = [
    ("Fiat", "Doblo", "Dizel", "Hafif Ticari"), ("Ford", "Transit", "Dizel", "Hafif Ticari"),
    ("Renault", "Clio", "Benzin", "Binek"), ("Toyota", "Corolla", "Hibrit", "Binek"),
    ("Volkswagen", "Caddy", "Dizel", "Hafif Ticari"), ("Hyundai", "H100", "Dizel", "Hafif Ticari"),
    ("Peugeot", "Partner", "Dizel", "Hafif Ticari"), ("Dacia", "Duster", "LPG", "Binek"),
    ("Fiat", "Egea", "Benzin", "Binek"), ("Mercedes", "Sprinter", "Dizel", "Hafif Ticari"),
]
LETTERS = "ABCDEFGHJKLMNPRSTUVYZ"
STATUSES = ["Aktif"] * 40 + ["Serviste"] * 4 + ["Arızalı"] * 3 + ["Pasif"] * 3
PRICE = {"Dizel": 47.80, "Benzin": 52.15, "LPG": 24.90, "Hibrit": 52.15}


def iso(day: date) -> str:
    return day.isoformat()


def money(rnd: random.Random, low: float, high: float) -> str:
    return f"{rnd.uniform(low, high):.2f}"


def build_vehicles(rnd: random.Random):
    vehicles, policies, plates = [], [], set()
    while len(vehicles) < VEHICLE_COUNT:
        plate = f"48 {rnd.choice(LETTERS)}{rnd.choice(LETTERS)} {rnd.randint(100, 999)}"
        if plate in plates:
            continue
        plates.add(plate)
        index = len(vehicles)
        brand, model, fuel, category = MODELS[index % len(MODELS)]
        unit = UNITS[index % len(UNITS)]
        responsible = PERSONNEL[index % len(PERSONNEL)]
        km = rnd.randint(8000, 260000)
        start = TODAY - timedelta(days=rnd.randint(30, 200))
        policy_end = start + timedelta(days=365)
        policies.append({
            "Plaka": plate, "Poliçe No": f"POL-2026-{index + 1:04d}", "Tür": rnd.choice(["Trafik", "Kasko"]),
            "Firma": rnd.choice(["Anadolu Sigorta", "Axa Sigorta", "Allianz Sigorta"]),
            "Başlangıç": iso(start), "Bitiş": iso(policy_end), "Prim": money(rnd, 4500, 16000),
            "Ödeme Durumu": rnd.choice(["Ödendi", "Taksitli"]), "Not": "",
        })
        vehicle = {
            "plate": plate, "code": f"ARC-{index + 1:03d}", "ownership": "Resmî", "unit": unit,
            "subunit": f"{unit} Ekibi {index % 4 + 1}", "responsible": responsible,
            "assignment": f"{unit} / {responsible}", "status": rnd.choice(STATUSES), "purpose": "Saha hizmeti",
            "vehicle_category": category, "type": "Kamyonet" if category == "Hafif Ticari" else "Otomobil",
            "brand": brand, "model": model, "year": str(rnd.randint(2016, 2025)), "fuel": fuel,
            "km": str(km), "chassis": f"WDB{rnd.randint(10**8, 10**9 - 1)}", "color": rnd.choice(["Beyaz", "Gri", "Mavi", "Turuncu"]),
            "garage": "Merkez Garaj", "gps": rnd.choice(["Var", "Yok"]),
            "registration": iso(start - timedelta(days=rnd.randint(200, 900))),
            "vizeDate": iso(TODAY + timedelta(days=rnd.randint(-60, 400))),
            "inspection": "", "insurance": iso(policy_end), "mtvAmount": money(rnd, 1200, 9000),
            "purchaseDate": iso(start - timedelta(days=rnd.randint(300, 1500))),
            "purchasePrice": str(rnd.randint(650000, 1850000)), "purchaseNo": f"ALM-2026-{index + 1:03d}",
            "warranty": "24 ay / 100.000 km", "service": "Yetkili Servis",
        }
        vehicle["inspection"] = vehicle["vizeDate"]
        if index % 7 == 0:  # her yedinci araç kiralık: kiralama alanları dolu
            vehicle.update({
                "ownership": "Kiralık", "rentalCompany": "Muğla Oto Kiralama", "contract": f"KS-{index + 1:04d}",
                "rentalStart": iso(start), "rentalEnd": iso(start + timedelta(days=730)),
                "monthlyRent": money(rnd, 28000, 46000), "totalRent": money(rnd, 600000, 900000),
                "rentalKmLimit": "25000", "excessKm": "2.50",
            })
        vehicles.append(vehicle)
    return vehicles, policies


def build_modules(rnd: random.Random, vehicles):
    plates = [v["plate"] for v in vehicles]
    km_of = {v["plate"]: int(v["km"]) for v in vehicles}

    def day(low=-240, high=0):
        return iso(TODAY + timedelta(days=rnd.randint(low, high)))

    modules = {"faults": [], "fuel": [], "inspection": [], "accidents": [], "maintenance": [],
               "tires_battery": [], "assignments": [], "usage": [], "purchases": []}
    for number in range(12):
        plate = rnd.choice(plates)
        labor, parts = rnd.uniform(800, 9000), rnd.uniform(0, 14000)
        repaired = rnd.random() < 0.7
        modules["faults"].append({
            "Plaka": plate, "İlk Tarih (Arıza Başlangıç)": day(-200, -5),
            "Son Tarih (Onarım Bitiş)": day(-4, 0) if repaired else "",
            "Arıza Kategorisi": rnd.choice(["Motor", "Fren", "Elektrik", "Lastik", "Kaporta", "Şanzıman"]),
            "Aciliyet": rnd.choice(["Düşük", "Orta", "Yüksek"]), "Arıza KM": str(km_of[plate] - rnd.randint(0, 4000)),
            "Çözüm KM": str(km_of[plate]) if repaired else "", "Değişen Parça": rnd.choice(["Balata", "Triger seti", "Akü", "Rot", "Far"]),
            "Servis / Usta": rnd.choice(["Yetkili Servis", "Usta Hasan Oto", "Merkez Bakım"]),
            "İşçilik Tutarı": f"{labor:.2f}", "Parça Tutarı": f"{parts:.2f}", "Toplam Tutar": f"{labor + parts:.2f}",
            "Durum": "Onarıldı" if repaired else rnd.choice(["Serviste", "Parça Bekliyor"]),
            "Bildiren Personel": rnd.choice(PERSONNEL), "Detaylı Açıklama": f"Deneme arıza kaydı {number + 1}.",
        })
    for number in range(40):
        plate = rnd.choice(plates)
        litres = round(rnd.uniform(18, 70), 1)
        fuel = next(v["fuel"] for v in vehicles if v["plate"] == plate)
        price = PRICE.get(fuel, 47.80)
        modules["fuel"].append({
            "Dept": rnd.choice(UNITS), "Araç Tipi": "Kamyonet", "Plaka": plate, "Tarih": day(-180, 0),
            "Yakıt Tipi": fuel, "Birim Fiyat": f"{price:.2f}", "Toplam Litre": f"{litres:.1f}",
            "Toplam Tutar": f"{litres * price:.2f}", "KM": str(km_of[plate] - rnd.randint(0, 3000)),
            "Fiş No": f"FIS-{number + 1:05d}", "Bayi Adı": rnd.choice(["Opet Muğla", "Shell Fethiye", "Petrol Ofisi Marmaris"]),
        })
    for plate in rnd.sample(plates, 15):
        modules["inspection"].append({
            "Plaka": plate, "İlk Tarih (Muayene Giriş)": day(-365, -30), "Son Tarih (Geçerlilik Sonu)": day(-30, 400),
            "KM": str(km_of[plate]), "İstasyon": "TÜVTÜRK Muğla", "Sonuç": rnd.choice(["Uygun", "Uygun", "Uygun Değil"]),
            "Kusur Detayı": rnd.choice(["", "Fren balatası", "Far ayarı"]), "Muayene Ücreti": money(rnd, 900, 1400),
            "MTV Tutarı": money(rnd, 1200, 9000), "Detay / Not": "",
        })
    for number in range(4):
        plate = rnd.choice(plates)
        modules["accidents"].append({
            "Plaka": plate, "Tarih": day(-300, -20), "Yer": rnd.choice(["Fethiye Yolu", "Marmaris Çevre Yolu", "Milas Kavşağı"]),
            "Sürücü": rnd.choice(PERSONNEL), "Kusur Oranı": rnd.choice(["%0", "%30", "%50"]), "Tutanak No": f"TUT-{number + 1:04d}",
            "Eksper": "Ege Eksperlik", "Hasar Tutarı": money(rnd, 3000, 42000), "Sigorta Dosya No": f"SD-{number + 1:05d}",
            "Onarım Durumu": rnd.choice(["Tamamlandı", "Devam Ediyor"]), "Detay / Not": "",
        })
    for _ in range(25):
        plate = rnd.choice(plates)
        modules["maintenance"].append({
            "Plaka": plate, "Tarih": day(-200, 0), "KM": str(km_of[plate] - rnd.randint(0, 5000)),
            "İşlem": rnd.choice(["Yağ ve Filtre Değişimi", "Periyodik Bakım", "Fren Bakımı", "Akü Kontrolü"]),
            "Parça / Malzeme": "Motor yağı 5W30, yağ filtresi", "Servis / Firma": rnd.choice(["Yetkili Servis", "Merkez Bakım"]),
            "Tutar": money(rnd, 1500, 9000), "Garanti": "6 ay / 10.000 km", "Not": "",
        })
    for _ in range(10):
        plate = rnd.choice(plates)
        modules["tires_battery"].append({
            "Plaka": plate, "Tarih": day(-200, 0), "İşlem Türü": rnd.choice(["Lastik Değişimi", "Akü Değişimi"]),
            "Marka": rnd.choice(["Michelin", "Lassa", "Bosch"]), "Ebat / Model": "205/65 R16", "KM": str(km_of[plate]),
            "Adet": "4", "Tutar": money(rnd, 4000, 22000), "Garanti": "24 ay", "Not": "",
        })
    for vehicle in vehicles:
        modules["assignments"].append({
            "Plaka": vehicle["plate"], "Birim": vehicle["unit"], "Sürücü": vehicle["responsible"],
            "Başlangıç": day(-200, -10), "Bitiş": "", "Görev": rnd.choice(["Saha Kontrolü", "Arıza Müdahalesi", "Şebeke İnceleme"]),
            "Başlangıç KM": vehicle["km"], "Bitiş KM": "", "Not": "",
        })
    for _ in range(60):
        plate = rnd.choice(plates)
        start_km = km_of[plate] - rnd.randint(0, 9000)
        modules["usage"].append({
            "Plaka": plate, "Tarih": day(-120, 0), "Sürücü": rnd.choice(PERSONNEL), "Birim": rnd.choice(UNITS),
            "Başlangıç KM": str(start_km), "Bitiş KM": str(start_km + rnd.randint(20, 180)),
            "Gidilen Yer": rnd.choice(["Fethiye", "Marmaris", "Milas", "Bodrum", "Köyceğiz"]), "Görev": "Şebeke kontrolü",
            "Yakıt Litre": f"{rnd.uniform(5, 35):.1f}", "Not": "",
        })
    for number in range(12):
        modules["purchases"].append({
            "Tür": rnd.choice(["İhale", "Doğrudan Temin"]), "Dosya No": f"IHL-2026-{number + 1:03d}",
            "İhale / DT No": f"DT-{number + 1:04d}",
            "Konu": rnd.choice(["Araç kiralama hizmeti", "Yakıt alımı", "Periyodik bakım hizmeti", "Lastik alımı", "Sigorta hizmeti"]),
            "Firma": rnd.choice(["Muğla Oto Kiralama", "Ege Akaryakıt", "Kıyı Servis Ltd."]), "Tarih": day(-300, -10),
            "Sözleşme Bitiş": day(-60, 500), "Tutar": money(rnd, 50000, 800000),
            "Durum": rnd.choice(["Devam Ediyor", "Tamamlandı", "İptal"]), "Not": "",
        })
    return modules


def main() -> int:
    rnd = random.Random(SEED)
    vehicles, policies = build_vehicles(rnd)
    modules = build_modules(rnd, vehicles)
    modules["insurance"] = policies
    data = {
        "generated_for": iso(TODAY),
        "tenant": {
            "slug": "deneme", "company_name": "Deneme Filo Projesi (Muğla)", "admin_username": "deneme_admin",
            "admin_full_name": "Deneme Yönetici", "admin_email": "yonetici@example.com", "admin_phone": "",
        },
        "vehicles": vehicles,
        "modules": modules,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Yazıldı: {OUT} | araç: {len(vehicles)} | modül kayıtları: {sum(len(v) for v in modules.values())}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
