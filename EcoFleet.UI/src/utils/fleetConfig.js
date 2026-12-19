export const API_BASE = (import.meta.env.VITE_API_BASE || '/api').replace(/\/+$/, '');

export const FAULT_CATEGORIES = [
  "Motor & Enjektör",
  "Şanzıman & Debriyaj",
  "Fren & Balata Sistemi",
  "Hidrolik / Vakum Pompası",
  "Elektrik & Elektronik Beyin",
  "Ön Düzen & Süspansiyon",
  "Lastik & Jant Hasarı",
  "Soğutma / Radyatör & Klima",
  "Kaporta & Üst Yapı Ekipmanı"
];

export const VEHICLE_FIELDS = [
  { label: "Plaka", key: "plate" }, { label: "Araç Kodu", key: "code" }, { label: "Mülkiyet", key: "ownership" },
  { label: "Birim / Müdürlük", key: "unit" }, { label: "Alt Birim / Şube", key: "subunit" }, { label: "Sorumlu Personel", key: "responsible" },
  { label: "Tahsis Durumu", key: "assignment" }, { label: "Araç Durumu", key: "status" }, { label: "Görev / Kullanım Amacı", key: "purpose" },
  { label: "Araç Sınıfı", key: "vehicle_category" }, { label: "Araç Türü", key: "type" }, { label: "Marka", key: "brand" },
  { label: "Model", key: "model" }, { label: "Model Yılı", key: "year" }, { label: "Yakıt", key: "fuel" },
  { label: "Güncel KM", key: "km" }, { label: "Şasi No", key: "chassis" }, { label: "Motor No", key: "engine" },
  { label: "Renk", key: "color" }, { label: "Motor Hacmi (cc)", key: "engineSize" }, { label: "Motor Gücü (HP)", key: "power" },
  { label: "Vites", key: "transmission" }, { label: "Lastik Ebatı", key: "tire" }, { label: "Depo / Garaj", key: "garage" },
  { label: "GPS / Telematik No", key: "gps" }, { label: "Tescil Tarihi", key: "registration" }, { label: "Vize / Muayene Bitiş Tarihi", key: "vizeDate" },
  { label: "Egzoz Vize Bitiş", key: "exhaustVize" }, { label: "Sigorta Sonu", key: "insurance" },
  { label: "Kasko Sonu", key: "casco" }, { label: "MTV 1. Taksit", key: "mtv1" }, { label: "MTV 2. Taksit", key: "mtv2" },
  { label: "MTV Yıllık Tutar", key: "mtvAmount" }, { label: "Ruhsat No", key: "license" }, { label: "Alım Tarihi", key: "purchaseDate" },
  { label: "Alım Bedeli", key: "purchasePrice" }, { label: "Fatura No", key: "invoice" }, { label: "İhale / Doğrudan Temin No", key: "purchaseNo" },
  { label: "Garanti Bitişi", key: "warranty" }, { label: "Servis / Yetkili Firma", key: "service" }, { label: "Kiralama Firması", key: "rentalCompany" },
  { label: "Kira Sözleşme No", key: "contract" }, { label: "Kira Başlangıç", key: "rentalStart" }, { label: "Kira Bitiş", key: "rentalEnd" },
  { label: "Aylık Kira", key: "monthlyRent" }, { label: "Toplam Sözleşme Bedeli", key: "totalRent" }, { label: "Kira KM Limiti", key: "rentalKmLimit" },
  { label: "KM Aşım Bedeli", key: "excessKm" }, { label: "İkame Araç", key: "replacement" }, { label: "Araç Fotoğrafı", key: "photo" },
  { label: "Belge / Dosya", key: "doc" }, { label: "Açıklama / Not", key: "note" }
];

export const FIELD_GROUPS = [
  { title: "1. Kurumsal & Tahsis Bilgileri (10 Alan)", fields: VEHICLE_FIELDS.slice(0, 10) },
  { title: "2. Motor, Lastik, Şasi & Teknik Donanım (14 Alan)", fields: VEHICLE_FIELDS.slice(10, 24) },
  { title: "3. Vize, Muayene, Kasko, Sigorta & MTV (9 Alan)", fields: VEHICLE_FIELDS.slice(24, 33) },
  { title: "4. Satın Alma, İhale & Kiralama Sözleşmesi (15 Alan)", fields: VEHICLE_FIELDS.slice(33, 48) },
  { title: "5. Ruhsat Belgeleri & Notlar (4 Alan)", fields: VEHICLE_FIELDS.slice(49, 51) }
];

export const DEFAULT_TECH_FALLBACKS = {
  engineSize: "1996", power: "170 HP", transmission: "Otomatik", tire: "255/70 R16",
  garage: "Menteşe Merkez Garaj", gps: "GPS-AKTİF", color: "Beyaz",
  mtv1: "Ödendi", mtv2: "Ödendi", replacement: "Yok", service: "Yetkili Servis"
};

export const MODULES = {
  faults: {
    icon: "🚨",
    title: "Arıza & Onarım Merkezi",
    fields: [
      "Plaka", "İlk Tarih (Arıza Başlangıç)", "Son Tarih (Onarım Bitiş)", "Arıza Kategorisi",
      "Aciliyet", "Arıza KM", "Çözüm KM", "Değişen Parça", "Servis / Usta",
      "İşçilik Tutarı", "Parça Tutarı", "Toplam Tutar", "Durum", "Bildiren Personel", "Detaylı Açıklama"
    ]
  },
  fuel: {
    icon: "⛽",
    title: "Yakıt Fişi & Tüketim",
    fields: ["Dept", "Araç Tipi", "Plaka", "Tarih", "Yakıt Tipi", "Birim Fiyat", "Toplam Litre", "Toplam Tutar", "KM", "Fiş No", "Bayi Adı"]
  },
  inspection: {
    icon: "🔍",
    title: "Muayene & MTV Takibi",
    fields: ["Plaka", "İlk Tarih (Muayene Giriş)", "Son Tarih (Geçerlilik Sonu)", "KM", "İstasyon", "Sonuç", "Kusur Detayı", "Muayene Ücreti", "MTV Tutarı", "Detay / Not"]
  },
  accidents: {
    icon: "💥",
    title: "Kaza & Hasar Takibi",
    fields: ["Plaka", "Tarih", "Yer", "Sürücü", "Kusur Oranı", "Tutanak No", "Eksper", "Hasar Tutarı", "Sigorta Dosya No", "Onarım Durumu", "Detay / Not"]
  },
  maintenance: {
    icon: "🔧",
    title: "Periyodik Bakım",
    fields: ["Plaka", "Tarih", "KM", "İşlem", "Parça / Malzeme", "Servis / Firma", "Tutar", "Garanti", "Not"]
  },
  tires_battery: {
    icon: "🛞",
    title: "Lastik & Akü",
    fields: ["Plaka", "Tarih", "İşlem Türü", "Marka", "Ebat / Model", "KM", "Adet", "Tutar", "Garanti", "Not"]
  },
  insurance: {
    icon: "🛡️",
    title: "Sigorta & Kasko Poliçeleri",
    fields: ["Plaka", "Poliçe No", "Tür", "Firma", "Başlangıç", "Bitiş", "Prim", "Ödeme Durumu", "Not"]
  },
  assignments: {
    icon: "📍",
    title: "Araç Tahsisleri",
    fields: ["Plaka", "Birim", "Sürücü", "Başlangıç", "Bitiş", "Görev", "Başlangıç KM", "Bitiş KM", "Not"]
  },
  usage: {
    icon: "📋",
    title: "Günlük Görev & Kullanım",
    fields: ["Plaka", "Tarih", "Sürücü", "Birim", "Başlangıç KM", "Bitiş KM", "Gidilen Yer", "Görev", "Yakıt Litre", "Not"]
  },
  purchases: {
    icon: "🏛️",
    title: "İhale & Doğrudan Temin",
    fields: ["Tür", "Dosya No", "İhale / DT No", "Konu", "Firma", "Tarih", "Sözleşme Bitiş", "Tutar", "Durum", "Not"]
  }
};

export const normalizePlateStr = (s) => String(s || '').toUpperCase().replace(/[^A-Z0-9ÇĞİÖŞÜ]/g, '');
export const normalizeNameStr = (s) => String(s || '').trim().toLowerCase().replace(/\s+/g, ' ');
export const normalizeKey = (s) => String(s || '').toLowerCase().trim()
  .replace(/ı/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/ü/g, 'u').replace(/ö/g, 'o').replace(/ç/g, 'c')
  .replace(/[^a-z0-9]/g, '');

export const parseTRNum = (val) => {
  if (typeof val === 'number') return Number.isFinite(val) ? val : 0;
  let s = String(val ?? '').trim().replace(/[₺\s]/g, '');
  if (!s) return 0;
  if (s.includes('.') && s.includes(',')) {
    // "1.234,50": nokta binlik, virgül ondalık
    s = s.replace(/\./g, '').replace(',', '.');
  } else if (s.includes(',')) {
    // "1234,5": virgül ondalık
    s = s.replace(',', '.');
  } else if (/^-?\d{1,3}(\.\d{3})+$/.test(s)) {
    // "1.000" ve "1.000.000": yalnızca üç haneli nokta grupları binlik ayracıdır
    s = s.replace(/\./g, '');
  }
  const n = parseFloat(s);
  return Number.isFinite(n) ? n : 0;
};

// Sunucu hatasını kullanıcıya gösterilecek Türkçe metne çevirir.
// 422 doğrulama hatalarında FastAPI detail alanını bir liste olarak döndürür.
// 429 yanıtında Retry-After başlığı varsa ne kadar bekleneceğini ekler.
export const describeApiError = (status, detail, retryAfter) => {
  let message = 'Sunucu işlemi reddetti!';
  if (Array.isArray(detail)) {
    message = detail.map((d) => d?.msg).filter(Boolean).join(' ') || message;
  } else if (detail) {
    message = String(detail);
  }
  if (status !== 429) return message;
  const seconds = Number.parseInt(retryAfter, 10);
  if (!Number.isFinite(seconds) || seconds <= 0) return message;
  const wait = seconds < 60 ? `${seconds} saniye` : `${Math.ceil(seconds / 60)} dakika`;
  return `${message} Yaklaşık ${wait} sonra tekrar deneyebilirsiniz.`;
};

export const toIsoDateStr = (raw) => {
  const s = String(raw || '').trim();
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
  const m = s.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
  return m ? `${m[3]}-${m[2]}-${m[1]}` : '';
};

export const isDateField = (key) => [
  'registration', 'vizeDate', 'exhaustVize', 'inspection', 'insurance',
  'casco', 'purchaseDate', 'warranty', 'rentalStart', 'rentalEnd'
].includes(key);

export const getSpecVal = (v, key) => {
  if (!v) return '-';
  const raw = v[key];
  if (raw !== undefined && raw !== null && String(raw).trim() !== '') return raw;
  return DEFAULT_TECH_FALLBACKS[key] || '-';
};

export const getVehicleImageSrc = (v) => {
  if (v && v.photo && String(v.photo).startsWith('data:image')) return v.photo;
  const plate = (v?.plate || '48 MUS').replace(/[<>&"']/g, '');
  const brand = `${v?.brand || 'MUSKİ'} ${v?.model || 'Hizmet Aracı'}`.replace(/[<>&"']/g, '');
  const bg = v?.status === 'Arızalı' ? '#7f1d1d' : (v?.ownership === 'Kiralık' ? '#0f4c5c' : '#17365d');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="240" viewBox="0 0 400 240">
    <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="${bg}"/><stop offset="100%" stop-color="#0b132b"/></linearGradient></defs>
    <rect width="400" height="240" fill="url(#g)"/>
    <circle cx="340" cy="40" r="80" fill="rgba(255,255,255,0.04)"/>
    <path d="M75 150 L95 102 L225 102 L255 125 L325 128 L330 155 L70 155 Z" fill="#38bdf8" opacity="0.9"/>
    <rect x="108" y="110" width="52" height="24" rx="4" fill="#0f172a"/>
    <rect x="170" y="110" width="50" height="24" rx="4" fill="#0f172a"/>
    <circle cx="118" cy="158" r="22" fill="#0f172a" stroke="#e2e8f0" stroke-width="5"/>
    <circle cx="282" cy="158" r="22" fill="#0f172a" stroke="#e2e8f0" stroke-width="5"/>
    <rect x="12" y="14" width="145" height="30" rx="5" fill="#ffffff" stroke="#2563eb" stroke-width="3"/>
    <text x="84" y="34" font-family="monospace" font-size="16" font-weight="bold" fill="#0f172a" text-anchor="middle">${plate}</text>
    <text x="200" y="215" font-family="sans-serif" font-size="15" font-weight="bold" fill="#f8fafc" text-anchor="middle">${brand}</text>
  </svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
};

export const getDateAlertInfo = (rawDate) => {
  if (!rawDate || !/^\d{4}-\d{2}-\d{2}/.test(String(rawDate))) {
    return { days: null, text: "Girilmedi", level: "warning", percent: 0 };
  }
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(String(rawDate).slice(0, 10));
  const diffDays = Math.round((target - today) / (1000 * 60 * 60 * 24));

  if (diffDays < 0) return { days: diffDays, text: `${Math.abs(diffDays)} GÜN GEÇTİ!`, level: "danger", percent: 100 };
  if (diffDays === 0) return { days: 0, text: "BUGÜN SON!", level: "danger", percent: 95 };
  if (diffDays <= 30) return { days: diffDays, text: `${diffDays} Gün Kaldı`, level: "warning", percent: 80 };
  return { days: diffDays, text: `${diffDays} Gün Var`, level: "normal", percent: 35 };
};

export const computeLegalAlert = (v) => {
  const vize = getDateAlertInfo(v.vizeDate || v.inspection);
  const ins = getDateAlertInfo(v.insurance);
  const cas = getDateAlertInfo(v.casco);
  const parts = [];
  let level = 'normal';

  if (vize.days !== null && vize.days <= 30) { parts.push(`Vize: ${vize.text}`); if (vize.days < 0) level = 'danger'; else if (level !== 'danger') level = 'warning'; }
  if (ins.days !== null && ins.days <= 30) { parts.push(`Sigorta: ${ins.text}`); if (ins.days < 0) level = 'danger'; else if (level !== 'danger') level = 'warning'; }
  if (cas.days !== null && cas.days <= 30) { parts.push(`Kasko: ${cas.text}`); if (cas.days < 0) level = 'danger'; else if (level !== 'danger') level = 'warning'; }

  return { level, summary: parts.join(' | ') || 'Yasal Süreler Tamam' };
};

export const statusClass = (s) => ({
  'Aktif': 'st-active', 'Serviste': 'st-service', 'Arızalı': 'st-danger', 'Pasif': 'st-passive'
}[s] || 'st-active');

export const formatNumber = (n) => Number(n || 0).toLocaleString('tr-TR');
export const formatCurrency = (n) => Number(n || 0).toLocaleString('tr-TR') + ' ₺';

export const downloadRealXLSX = (filenameBase, sheetName, headers, rows) => {
  const cleanName = filenameBase.replace(/\.(csv|xlsx)$/i, '') + '.xlsx';
  if (window.XLSX) {
    const aoa = [headers, ...rows];
    const ws = window.XLSX.utils.aoa_to_sheet(aoa);
    ws['!cols'] = headers.map(() => ({ wch: 20 }));
    const wb = window.XLSX.utils.book_new();
    window.XLSX.utils.book_append_sheet(wb, ws, sheetName.slice(0, 31));
    window.XLSX.writeFile(wb, cleanName);
    return;
  }
  const xmlRows = [headers, ...rows].map(r =>
    `<Row>${r.map(c => `<Cell><Data ss:Type="String">${String(c ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}</Data></Cell>`).join('')}</Row>`
  ).join('');
  const xml = `<?xml version="1.0"?><?mso-application progid="Excel.Sheet"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet ss:Name="${sheetName.slice(0,31)}"><Table>${xmlRows}</Table></Worksheet></Workbook>`;
  const blob = new Blob([xml], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = cleanName;
  a.click();
};

export const parseUploadedSpreadsheet = async (file) => {
  if (window.XLSX && /\.(xlsx|xls)$/i.test(file.name)) {
    const buf = await file.arrayBuffer();
    const wb = window.XLSX.read(buf, { type: 'array' });
    const ws = wb.Sheets[wb.SheetNames[0]];
    return window.XLSX.utils.sheet_to_json(ws, { defval: '' });
  }
  const text = await file.text();
  const sep = text.indexOf(';') !== -1 ? ';' : ',';
  const lines = text.split(/\r?\n/).filter(l => l.trim() !== '');
  if (lines.length < 2) return [];
  const clean = (s) => s.replace(/^"|"$/g, '').replace(/""/g, '"').trim();
  const headers = lines[0].split(sep).map(clean);
  return lines.slice(1).map(line => {
    const vals = line.split(sep).map(clean);
    const obj = {};
    headers.forEach((h, i) => { obj[h] = vals[i] || ''; });
    return obj;
  });
};