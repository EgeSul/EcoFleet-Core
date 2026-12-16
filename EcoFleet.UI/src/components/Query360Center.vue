<template>
  <section class="page-section fade-in">
    <div class="toolbar-card">
      <div style="width:100%;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; flex-wrap:wrap; gap:8px;">
          <h3>🔎 360° Operasyonel Sorgu Motoru (Arıza, Kaza, Yakıt Fişi, Muayene & Günlük KM)</h3>
          <div class="action-buttons">
            <button class="btn-outline btn-sm" @click="resetAdvancedQuery">
              <i class="fas fa-undo"></i> Sorguyu Sıfırla
            </button>
            <button class="btn-success btn-sm" @click="exportQueryResultsXLSX">
              <i class="fas fa-file-excel"></i> Sorgu Sonucunu Excel (.xlsx) İndir
            </button>
          </div>
        </div>

        <div class="form-grid-4">
          <div class="form-group">
            <label>Sorgu Veri Kaynağı</label>
            <select v-model="advQuery.targetScope">
              <option value="ALL_VEHICLES">🚗 Tüm Araç Envanteri</option>
              <option value="FAULTS">🚨 Arıza Kayıtları (İlk/Son Tarih & Kategori)</option>
              <option value="FUEL">⛽ Yakıt Fişleri (Petrol Ofisi & Tüketim)</option>
              <option value="INSPECTION">🔍 Muayene Kayıtları (İlk/Son Tarih)</option>
              <option value="ACCIDENTS">💥 Kaza Yapan Araçlar Raporu</option>
              <option value="DAILY_KM">🛣️ Günlük İlk/Son KM Hareketleri</option>
            </select>
          </div>
          <div class="form-group">
            <label>Plaka Arama</label>
            <input type="text" v-model="advQuery.plate" placeholder="Örn: 48 MUS 001 veya 104..." />
          </div>
          <div class="form-group">
            <label>İlk Tarih (Başlangıç Tarihi)</label>
            <input type="date" v-model="advQuery.startDate" />
          </div>
          <div class="form-group">
            <label>Son Tarih (Bitiş Tarihi)</label>
            <input type="date" v-model="advQuery.endDate" />
          </div>
          <div class="form-group">
            <label>Birim / Şube / Departman</label>
            <select v-model="advQuery.unit">
              <option value="">Tümü</option>
              <option v-for="u in uniqueUnits" :key="u" :value="u">{{ u }}</option>
            </select>
          </div>
          <div class="form-group">
            <label>Arıza Kategorisi / Neden</label>
            <select v-model="advQuery.faultCategory">
              <option value="">Tüm Arıza Türleri</option>
              <option v-for="fc in FAULT_CATEGORIES" :key="fc" :value="fc">{{ fc }}</option>
            </select>
          </div>
          <div class="form-group">
            <label>KM Aralığı (Min - Max KM)</label>
            <div style="display:flex; gap:6px;">
              <input type="number" v-model="advQuery.minKm" placeholder="Min KM" />
              <input type="number" v-model="advQuery.maxKm" placeholder="Max KM" />
            </div>
          </div>
          <div class="form-group">
            <label>Yasal Süre / Kasko / Sigorta Durumu</label>
            <select v-model="advQuery.legalFilter">
              <option value="">Tümü</option>
              <option value="CASCO_SOON">🛡️ Kaskosu Yaklaşan / Geçen (&lt;30 Gün)</option>
              <option value="INSURANCE_SOON">📄 Sigortası Yaklaşan / Geçen (&lt;30 Gün)</option>
              <option value="VIZE_SOON">🗓️ Vize / Muayenesi Yaklaşan / Geçen</option>
              <option value="HAS_ACCIDENT">💥 Kaza Kaydı Olan Araçlar</option>
              <option value="HAS_FAULT">🚨 Arıza Kaydı Olan Araçlar</option>
            </select>
          </div>
          <div class="form-group">
            <label>Araç Sınıfı</label>
            <select v-model="advQuery.category">
              <option value="">Tüm Araç Sınıfları</option>
              <option value="Ağır Vasıta">Ağır Vasıta</option>
              <option value="Kamyon">Kamyon</option>
              <option value="Kepçe">Kepçe / İş Makinesi</option>
              <option value="SUV">SUV</option>
              <option value="Sedan">Sedan</option>
              <option value="Panelvan">Panelvan</option>
              <option value="Kamyonet">Kamyonet</option>
            </select>
          </div>
        </div>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card kpi-blue">
        <div class="kpi-head">BULUNAN KAYIT SAYISI</div>
        <div class="kpi-val">{{ advancedQueryResults.rows.length }}</div>
        <div class="kpi-sub">Anlık Filtrelenen Sonuç</div>
      </div>
      <div class="kpi-card kpi-red">
        <div class="kpi-head">SORGU TOPLAM MALİYET / TUTAR</div>
        <div class="kpi-val">{{ formatCurrency(advancedQueryResults.totalCost) }}</div>
        <div class="kpi-sub">Filtrelenen Kayıtların Gider Toplamı</div>
      </div>
      <div class="kpi-card kpi-green">
        <div class="kpi-head">SORGU TOPLAM KM HAREKETİ</div>
        <div class="kpi-val">{{ formatNumber(advancedQueryResults.totalKm) }} km</div>
        <div class="kpi-sub">Seçili Kayıtlardaki KM Toplamı</div>
      </div>
    </div>

    <div class="table-card">
      <div class="table-scroll">
        <table class="muski-table">
          <thead>
            <tr>
              <th v-for="col in advancedQueryResults.columns" :key="col">{{ col }}</th>
              <th>Ayrı İnceleme Butonları</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, rIdx) in advancedQueryResults.rows.slice(0, 250)" :key="rIdx">
              <td v-for="col in advancedQueryResults.columns" :key="col">
                <strong v-if="col === 'Plaka'" class="plate-badge" @click="$emit('open-plate-52', row[col])" title="52 Bilgi Kartını Aç">
                  {{ row[col] }}
                </strong>
                <span v-else>{{ row[col] ?? '-' }}</span>
              </td>
              <td>
                <div class="row-actions" v-if="row['Plaka']">
                  <button class="btn-primary btn-xs" @click="$emit('open-plate-52', row['Plaka'])">
                    📋 52 Bilgi
                  </button>
                  <button class="btn-teal btn-xs" @click="$emit('open-plate-360', row['Plaka'])">
                    🔎 360° Sorgu
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="advancedQueryResults.rows.length === 0">
              <td :colspan="advancedQueryResults.columns.length + 1" class="empty-row">
                Seçilen sorgu kriterlerine uygun kayıt bulunamadı.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="table-footer" v-if="advancedQueryResults.rows.length > 250">
        <span>Performans için ilk 250 satır gösteriliyor. Tüm {{ advancedQueryResults.rows.length }} kaydı görmek için <strong>Excel (.xlsx)</strong> indirebilirsiniz.</span>
      </div>
    </div>
  </section>
</template>

<script setup>
import { reactive, computed } from 'vue';
import {
  FAULT_CATEGORIES,
  MODULES,
  normalizePlateStr,
  parseTRNum,
  toIsoDateStr,
  getSpecVal,
  getDateAlertInfo,
  formatNumber,
  formatCurrency,
  downloadRealXLSX
} from '../utils/fleetConfig.js';

const props = defineProps({
  vehicles: { type: Array, default: () => [] },
  moduleRecords: { type: Object, required: true },
  dailyKmLogs: { type: Array, default: () => [] }
});

const emit = defineEmits(['open-plate-52', 'open-plate-360', 'notify']);

const advQuery = reactive({
  targetScope: 'ALL_VEHICLES',
  plate: '',
  startDate: '',
  endDate: '',
  unit: '',
  faultCategory: '',
  minKm: '',
  maxKm: '',
  legalFilter: '',
  category: ''
});

const uniqueUnits = computed(() => {
  const fromVehicles = props.vehicles.map(v => v.unit).filter(Boolean);
  const fromFuel = (props.moduleRecords.fuel || []).map(f => f['Dept']).filter(Boolean);
  return [...new Set([...fromVehicles, ...fromFuel])].sort();
});

const resetAdvancedQuery = () => {
  advQuery.targetScope = 'ALL_VEHICLES';
  advQuery.plate = '';
  advQuery.startDate = '';
  advQuery.endDate = '';
  advQuery.unit = '';
  advQuery.faultCategory = '';
  advQuery.minKm = '';
  advQuery.maxKm = '';
  advQuery.legalFilter = '';
  advQuery.category = '';
};

const inDateRange = (dateVal) => {
  if (!advQuery.startDate && !advQuery.endDate) return true;
  const d = toIsoDateStr(dateVal);
  if (!d) return false;
  if (advQuery.startDate && d < advQuery.startDate) return false;
  if (advQuery.endDate && d > advQuery.endDate) return false;
  return true;
};

const getFaultCountForPlate = (plate) => {
  const pNorm = normalizePlateStr(plate);
  return (props.moduleRecords.faults || []).filter(f => normalizePlateStr(f['Plaka']) === pNorm).length;
};

const advancedQueryResults = computed(() => {
  const pQuery = normalizePlateStr(advQuery.plate);

  if (advQuery.targetScope === 'FAULTS') {
    const rows = (props.moduleRecords.faults || []).filter(r => {
      if (pQuery && !normalizePlateStr(r['Plaka']).includes(pQuery)) return false;
      if (advQuery.faultCategory && r['Arıza Kategorisi'] !== advQuery.faultCategory) return false;
      if (!inDateRange(r['İlk Tarih (Arıza Başlangıç)'] || r['Tarih'])) return false;
      return true;
    });
    const totalCost = rows.reduce((s, r) => s + parseTRNum(r['Toplam Tutar']), 0);
    const totalKm = rows.reduce((s, r) => s + Math.max(0, parseTRNum(r['Çözüm KM']) - parseTRNum(r['Arıza KM'])), 0);
    return { columns: MODULES.faults.fields, rows, totalCost, totalKm };
  }

  if (advQuery.targetScope === 'FUEL') {
    const rows = (props.moduleRecords.fuel || []).filter(r => {
      if (pQuery && !normalizePlateStr(r['Plaka']).includes(pQuery)) return false;
      if (advQuery.unit && String(r['Dept'] || '').toLowerCase() !== advQuery.unit.toLowerCase()) return false;
      if (!inDateRange(r['Tarih'] || r['İlk Tarih'])) return false;
      return true;
    });
    const totalCost = rows.reduce((s, r) => s + parseTRNum(r['Toplam Tutar'] ?? r['Toplam']), 0);
    const totalKm = rows.reduce((s, r) => s + parseTRNum(r['KM'] || r['Son KM']), 0);
    return { columns: MODULES.fuel.fields, rows, totalCost, totalKm };
  }

  if (advQuery.targetScope === 'INSPECTION') {
    const rows = (props.moduleRecords.inspection || []).filter(r => {
      if (pQuery && !normalizePlateStr(r['Plaka']).includes(pQuery)) return false;
      if (!inDateRange(r['İlk Tarih (Muayene Giriş)'] || r['Tarih'])) return false;
      return true;
    });
    const totalCost = rows.reduce((s, r) => s + parseTRNum(r['Muayene Ücreti']) + parseTRNum(r['MTV Tutarı']), 0);
    return { columns: MODULES.inspection.fields, rows, totalCost, totalKm: 0 };
  }

  if (advQuery.targetScope === 'ACCIDENTS') {
    const rows = (props.moduleRecords.accidents || []).filter(r => {
      if (pQuery && !normalizePlateStr(r['Plaka']).includes(pQuery)) return false;
      if (!inDateRange(r['Tarih'])) return false;
      return true;
    });
    const totalCost = rows.reduce((s, r) => s + parseTRNum(r['Hasar Tutarı']), 0);
    return { columns: MODULES.accidents.fields, rows, totalCost, totalKm: 0 };
  }

  if (advQuery.targetScope === 'DAILY_KM') {
    const rows = props.dailyKmLogs.filter(r => {
      if (pQuery && !normalizePlateStr(r.plate).includes(pQuery)) return false;
      if (!inDateRange(r.date_str)) return false;
      return true;
    }).map(r => ({
      "Plaka": r.plate, "Tarih": r.date_str, "İlk Saat": r.first_edit_time,
      "İlk KM": r.first_km, "Son Saat": r.last_edit_time, "Son KM": r.last_km,
      "Günlük KM Farkı": r.daily_km_diff, "Son Düzenleyen": r.last_editor
    }));
    const totalKm = rows.reduce((s, r) => s + parseTRNum(r['Günlük KM Farkı']), 0);
    return {
      columns: ["Plaka", "Tarih", "İlk Saat", "İlk KM", "Son Saat", "Son KM", "Günlük KM Farkı", "Son Düzenleyen"],
      rows, totalCost: 0, totalKm
    };
  }

  const rows = props.vehicles.filter(v => {
    if (pQuery && !normalizePlateStr(v.plate).includes(pQuery)) return false;
    if (advQuery.unit && v.unit !== advQuery.unit) return false;
    const kmNum = parseTRNum(v.km);
    if (advQuery.minKm !== '' && kmNum < parseFloat(advQuery.minKm)) return false;
    if (advQuery.maxKm !== '' && kmNum > parseFloat(advQuery.maxKm)) return false;

    if (advQuery.legalFilter === 'CASCO_SOON' && (getDateAlertInfo(v.casco).days ?? 999) > 30) return false;
    if (advQuery.legalFilter === 'INSURANCE_SOON' && (getDateAlertInfo(v.insurance).days ?? 999) > 30) return false;
    if (advQuery.legalFilter === 'VIZE_SOON' && (getDateAlertInfo(v.vizeDate || v.inspection).days ?? 999) > 30) return false;
    if (advQuery.legalFilter === 'HAS_ACCIDENT' && !(props.moduleRecords.accidents || []).some(a => normalizePlateStr(a['Plaka']) === normalizePlateStr(v.plate))) return false;
    if (advQuery.legalFilter === 'HAS_FAULT' && getFaultCountForPlate(v.plate) === 0) return false;
    if (advQuery.faultCategory) {
      const hasCat = (props.moduleRecords.faults || []).some(f => normalizePlateStr(f['Plaka']) === normalizePlateStr(v.plate) && f['Arıza Kategorisi'] === advQuery.faultCategory);
      if (!hasCat) return false;
    }
    if (advQuery.category && String(v.vehicle_category || '').toLowerCase() !== advQuery.category.toLowerCase()) return false;
    return true;
  }).map(v => ({
    "Plaka": v.plate, "Mülkiyet": v.ownership, "Birim": v.unit, "Sorumlu": v.responsible,
    "Marka/Model": `${v.brand} ${v.model}`, "Motor Hacmi": getSpecVal(v, 'engineSize') + ' cc',
    "Lastik Ebatı": getSpecVal(v, 'tire'), "Güncel KM": v.km, "Durum": v.status,
    "Vize Bitiş": v.vizeDate || v.inspection, "Sigorta Bitiş": v.insurance, "Kasko Bitiş": v.casco
  }));

  const totalKm = rows.reduce((s, r) => s + parseTRNum(r['Güncel KM']), 0);
  return {
    columns: ["Plaka", "Mülkiyet", "Birim", "Sorumlu", "Marka/Model", "Motor Hacmi", "Lastik Ebatı", "Güncel KM", "Durum", "Vize Bitiş", "Sigorta Bitiş", "Kasko Bitiş"],
    rows, totalCost: 0, totalKm
  };
});

const exportQueryResultsXLSX = () => {
  const cols = advancedQueryResults.value.columns;
  const rows = advancedQueryResults.value.rows.map(r => cols.map(c => r[c] ?? ''));
  downloadRealXLSX(`MUSKI_360_Sorgu_Sonucu_${new Date().toISOString().slice(0, 10)}.xlsx`, "Sorgu_Sonucu", cols, rows);
  emit('notify', '🔎 Sorgu sonuçları Excel (.xlsx) olarak indirildi.');
};
</script>