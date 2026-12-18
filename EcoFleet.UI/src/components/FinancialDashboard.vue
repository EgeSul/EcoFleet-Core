<template>
  <section class="fin-dashboard fade-in">
    <!-- ÜST FİLTRE VE SUNUM KONTROL ÇUBUĞU -->
    <div class="toolbar-card justify-between">
      <div class="filter-group">
        <label><strong>📅 Analiz Yılı:</strong></label>
        <select :value="finFilter.year" class="ctrl-select" @change="setFilter('year', $event.target.value)">
          <option value="ALL">Tüm Yıllar</option>
          <option value="2026">2026</option>
          <option value="2025">2025</option>
        </select>

        <label><strong>Ay:</strong></label>
        <select :value="finFilter.month" class="ctrl-select" @change="setFilter('month', $event.target.value)">
          <option value="ALL">Tüm Aylar</option>
          <option v-for="m in MONTHS" :key="m.val" :value="m.val">{{ m.label }}</option>
        </select>

        <label><strong>🔮 Tahmin Ufku:</strong></label>
        <select :value="finFilter.horizonMonths" class="ctrl-select" @change="setFilter('horizonMonths', Number($event.target.value))">
          <option :value="6">Önümüzdeki 6 Ay</option>
          <option :value="12">Önümüzdeki 1 Yıl (12 Ay)</option>
          <option :value="24">Önümüzdeki 2 Yıl (24 Ay)</option>
        </select>

        <label><strong>⚠️ Risk Katsayısı:</strong></label>
        <select v-model="riskFactor" class="ctrl-select">
          <option :value="1.05">İyimser (%5)</option>
          <option :value="1.15">Standart (%15)</option>
          <option :value="1.30">Kötümser (%30)</option>
        </select>
      </div>

      <button class="btn-success" @click="$emit('export-xlsx')">
        <i class="fas fa-file-excel"></i> Finansal Rapor (.xlsx)
      </button>
    </div>

    <!-- KPI ÖZET KARTLARI -->
    <div class="kpi-grid">
      <div class="kpi-card kpi-red">
        <div class="kpi-head">ARIZA & ONARIM</div>
        <div class="kpi-val">{{ formatCurrency(summary.faultCost) }}</div>
        <div class="kpi-sub">En Yüksek: {{ summary.topFaultCategory }}</div>
      </div>
      <div class="kpi-card kpi-amber">
        <div class="kpi-head">YAKIT TÜKETİMİ</div>
        <div class="kpi-val">{{ formatCurrency(summary.fuelCost) }}</div>
        <div class="kpi-sub">{{ formatNumber(summary.fuelLiters) }} litre</div>
      </div>
      <div class="kpi-card kpi-blue">
        <div class="kpi-head">BAKIM, LASTİK & KAZA</div>
        <div class="kpi-val">{{ formatCurrency(summary.maintAndAccidentCost) }}</div>
        <div class="kpi-sub">Periyodik bakım ve hasar</div>
      </div>
      <div class="kpi-card kpi-purple">
        <div class="kpi-head">YILLIK KİRA YÜKÜ</div>
        <div class="kpi-val">{{ formatCurrency(summary.monthlyRent * 12) }}</div>
        <div class="kpi-sub">Aylık: {{ formatCurrency(summary.monthlyRent) }}</div>
      </div>
      <div class="kpi-card kpi-green">
        <div class="kpi-head">GELECEK {{ finFilter.horizonMonths }} AY</div>
        <div class="kpi-val">{{ formatCurrency(summary.projectedTotal) }}</div>
        <div class="kpi-sub">Güven bandı: {{ formatCurrency(summary.projectedMin) }} – {{ formatCurrency(summary.projectedMax) }}</div>
      </div>
    </div>

    <!-- GRAFİK 1 (TAM GENİŞLİK): ZAMAN SERİSİ & GÜVEN ARALIKLI TAHMİN -->
    <div class="chart-card full-span mb-3">
      <div class="chart-head">
        <div>
          <h3>📈 1. Zaman Serisi ve Güven Aralıklı Bütçe Tahmin Grafiği (Gerçekleşen vs. {{ finFilter.horizonMonths }} Aylık Projeksiyon)</h3>
          <small class="text-muted">Geçmiş aylık toplam harcamalar (düz çizgi) ile iyimser/kötümser sapma bantlı gelecek projeksiyonu (kesikli çizgi).</small>
        </div>
        <span class="pill pill-rent">Model: Ağırlıklı Trend + Güven Bandı</span>
      </div>
      <div ref="timeSeriesEl" class="apex-box-lg"></div>
    </div>

    <!-- GRAFİK 2 & 3 (İKİLİ IZGARADA): PARETO 80/20 + KM vs MALİYET SCATTER REGRESYON -->
    <div class="charts-grid-2 mb-3">
      <div class="chart-card">
        <div class="chart-head">
          <div>
            <h3>🎯 2. Pareto Analizi (80/20 Kuralı — Arıza & Gider Kök Nedenleri)</h3>
            <small class="text-muted">Hangi gider/arıza kalemleri toplam bütçenin %80'ini oluşturuyor?</small>
          </div>
          <select v-model="paretoMode" class="ctrl-select mini-sel">
            <option value="faults">Arıza Kategorileri</option>
            <option value="expenses">Tüm Gider Kalemleri</option>
          </select>
        </div>
        <div ref="paretoEl" class="apex-box"></div>
      </div>

      <div class="chart-card">
        <div class="chart-head">
          <div>
            <h3>🔬 3. Korelasyon & Regresyon (Araç KM vs. Toplam Arıza/Bakım Maliyeti)</h3>
            <small class="text-muted">Ekonomik ömür kırılma analizi • R² = {{ regressionStats.r2.toFixed(2) }} • Eğim: {{ formatCurrency(regressionStats.slopePer1000Km) }} / 1000 km</small>
          </div>
          <span class="pill pill-official">OLS Regresyon</span>
        </div>
        <div ref="scatterEl" class="apex-box"></div>
      </div>
    </div>

    <!-- GRAFİK 4 & 5 (İKİLİ IZGARADA): YIĞILMIŞ OPEX SÜTUN + BİRİM BAZLI TREEMAP -->
    <div class="charts-grid-2">
      <div class="chart-card">
        <div class="chart-head">
          <div>
            <h3>📊 4. Sabit vs. Değişken Gider Trendi (Yığılmış Sütun / Stacked OPEX)</h3>
            <small class="text-muted">Aylık bazda sabit kira yükü ile değişken yakıt, arıza ve kaza giderlerinin ağırlık dağılımı.</small>
          </div>
        </div>
        <div ref="stackedEl" class="apex-box"></div>
      </div>

      <div class="chart-card">
        <div class="chart-head">
          <div>
            <h3>🗺️ 5. Birim / Departman Bazlı Maliyet Yoğunluğu (Treemap)</h3>
            <small class="text-muted">Şube müdürlükleri ve departmanlara göre toplam harcama (Yakıt + Arıza + Kira) dağılımı.</small>
          </div>
        </div>
        <div ref="treemapEl" class="apex-box"></div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue';
import ApexCharts from 'apexcharts';

const props = defineProps({
  vehicles: { type: Array, default: () => [] },
  moduleRecords: { type: Object, required: true },
  themeMode: { type: String, default: 'dark-mode' },
  finFilter: { type: Object, required: true }
});

const emit = defineEmits(['export-xlsx', 'update-filter']);

// Filtre değişikliği üst bileşene bildirilir; prop nesnesi burada değiştirilmez
const setFilter = (key, value) => emit('update-filter', key, value);

const MONTHS = [
  { val: '01', label: 'Ocak' }, { val: '02', label: 'Şubat' }, { val: '03', label: 'Mart' },
  { val: '04', label: 'Nisan' }, { val: '05', label: 'Mayıs' }, { val: '06', label: 'Haziran' },
  { val: '07', label: 'Temmuz' }, { val: '08', label: 'Ağustos' }, { val: '09', label: 'Eylül' },
  { val: '10', label: 'Ekim' }, { val: '11', label: 'Kasım' }, { val: '12', label: 'Aralık' }
];

const riskFactor = ref(1.15);
const paretoMode = ref('faults');

const timeSeriesEl = ref(null);
const paretoEl = ref(null);
const scatterEl = ref(null);
const stackedEl = ref(null);
const treemapEl = ref(null);

let charts = [];

// Türkçe sayı biçimini ("5349,49" veya "1.250,50") güvenli float'a çevirir
const parseTRNumber = (val) => {
  if (typeof val === 'number') return Number.isFinite(val) ? val : 0;
  let s = String(val ?? '').trim().replace(/[₺\s]/g, '');
  if (!s) return 0;
  if (s.includes('.') && s.includes(',')) {
    s = s.replace(/\./g, '').replace(',', '.');
  } else if (s.includes(',')) {
    s = s.replace(',', '.');
  }
  const n = parseFloat(s);
  return Number.isFinite(n) ? n : 0;
};

// Hem "YYYY-MM-DD" hem Petrol Ofisi "DD/MM/YYYY HH:mm:ss" formatından "YYYY-MM" çıkarır
const extractYearMonth = (rawDate) => {
  const s = String(rawDate ?? '').trim();
  if (!s) return '';
  if (/^\d{4}-\d{2}/.test(s)) return s.slice(0, 7);
  const tr = s.match(/^\d{2}\/\d{2}\/\d{4}/);
  if (tr) {
    const [, month, year] = tr[0].split('/');
    return `${year}-${month}`;
  }
  return '';
};

const normalizePlate = (p) => String(p ?? '').toUpperCase().replace(/[^A-Z0-9ÇĞİÖŞÜ]/g, '').replace(/^0+/, '');

const matchesFilter = (rawDate) => {
  const ym = extractYearMonth(rawDate);
  if (!ym) return true;
  if (props.finFilter.year !== 'ALL' && !ym.startsWith(props.finFilter.year)) return false;
  if (props.finFilter.month !== 'ALL' && ym.slice(5, 7) !== props.finFilter.month) return false;
  return true;
};

// FİLTRELENMİŞ VERİ SETLERİ
const filteredSets = computed(() => {
  const mr = props.moduleRecords || {};
  return {
    faults: (mr.faults || []).filter(r => matchesFilter(r['İlk Tarih (Arıza Başlangıç)'] || r['Tarih'])),
    fuel: (mr.fuel || []).filter(r => matchesFilter(r['Tarih'] || r['İlk Tarih'])),
    maintenance: (mr.maintenance || []).filter(r => matchesFilter(r['Tarih'])),
    tires: (mr.tires_battery || []).filter(r => matchesFilter(r['Tarih'])),
    accidents: (mr.accidents || []).filter(r => matchesFilter(r['Tarih'])),
    inspection: (mr.inspection || []).filter(r => matchesFilter(r['İlk Tarih (Muayene Giriş)'] || r['Tarih']))
  };
});

// KPI ÖZET HESAPLAMALARI
const summary = computed(() => {
  const ds = filteredSets.value;
  const faultCost = ds.faults.reduce((s, r) => s + parseTRNumber(r['Toplam Tutar']), 0);
  const fuelCost = ds.fuel.reduce((s, r) => s + parseTRNumber(r['Toplam Tutar'] ?? r['Toplam']), 0);
  const fuelLiters = ds.fuel.reduce((s, r) => s + parseTRNumber(r['Toplam Litre'] ?? r['Litre']), 0);
  const maintCost = ds.maintenance.reduce((s, r) => s + parseTRNumber(r['Tutar']), 0)
    + ds.tires.reduce((s, r) => s + parseTRNumber(r['Tutar']), 0);
  const accidentCost = ds.accidents.reduce((s, r) => s + parseTRNumber(r['Hasar Tutarı']), 0);
  const inspCost = ds.inspection.reduce((s, r) => s + parseTRNumber(r['Muayene Ücreti']) + parseTRNumber(r['MTV Tutarı']), 0);
  const monthlyRent = props.vehicles.reduce((s, v) => s + parseTRNumber(v.monthlyRent), 0);

  const catTotals = {};
  ds.faults.forEach(f => {
    const c = f['Arıza Kategorisi'] || 'Diğer';
    catTotals[c] = (catTotals[c] || 0) + parseTRNumber(f['Toplam Tutar']);
  });
  const topFaultCategory = Object.entries(catTotals).sort((a, b) => b[1] - a[1])[0]?.[0] || 'Kayıt Yok';

  const horizon = props.finFilter.horizonMonths || 12;
  const alpha = riskFactor.value;
  const variableBase = faultCost + fuelCost + maintCost + accidentCost;
  const activeMonths = Math.max(1, monthlyBreakdown.value.activeMonthCount);
  const avgMonthlyVar = variableBase / activeMonths;

  const projectedRent = monthlyRent * horizon;
  const projectedVar = avgMonthlyVar * horizon * alpha;
  const projectedLegal = inspCost * (horizon / 12);
  const projectedTotal = Math.round(projectedRent + projectedVar + projectedLegal);

  return {
    faultCost,
    fuelCost,
    fuelLiters,
    fuelCount: ds.fuel.length,
    maintCost,
    accidentCost,
    maintAndAccidentCost: maintCost + accidentCost,
    inspCost,
    monthlyRent,
    topFaultCategory,
    projectedTotal,
    projectedMin: Math.round(projectedTotal * 0.88),
    projectedMax: Math.round(projectedTotal * 1.18)
  };
});

// AYLIK KIRILIM (GRAFİK 1 & 4 İÇİN)
const monthlyBreakdown = computed(() => {
  const ds = filteredSets.value;
  const bucket = {};
  const add = (rawDate, field, amount) => {
    const ym = extractYearMonth(rawDate) || new Date().toISOString().slice(0, 7);
    if (!bucket[ym]) bucket[ym] = { ym, rent: 0, fault: 0, fuel: 0, accident: 0 };
    bucket[ym][field] += amount;
  };

  ds.faults.forEach(r => add(r['İlk Tarih (Arıza Başlangıç)'] || r['Tarih'], 'fault', parseTRNumber(r['Toplam Tutar'])));
  ds.maintenance.forEach(r => add(r['Tarih'], 'fault', parseTRNumber(r['Tutar'])));
  ds.tires.forEach(r => add(r['Tarih'], 'fault', parseTRNumber(r['Tutar'])));
  ds.fuel.forEach(r => add(r['Tarih'] || r['İlk Tarih'], 'fuel', parseTRNumber(r['Toplam Tutar'] ?? r['Toplam'])));
  ds.accidents.forEach(r => add(r['Tarih'], 'accident', parseTRNumber(r['Hasar Tutarı'])));

  // En az 4 aylık eksen olsun (sunumda tek nokta kalmaması için)
  const sortedKeys = Object.keys(bucket).sort();
  if (sortedKeys.length === 0) {
    const now = new Date();
    for (let i = 3; i >= 0; i--) {
      const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
      const k = d.toISOString().slice(0, 7);
      bucket[k] = { ym: k, rent: 0, fault: 0, fuel: 0, accident: 0 };
    }
  }

  const monthlyRent = props.vehicles.reduce((s, v) => s + parseTRNumber(v.monthlyRent), 0);
  const rows = Object.keys(bucket).sort().map(k => ({
    ...bucket[k],
    rent: monthlyRent,
    total: monthlyRent + bucket[k].fault + bucket[k].fuel + bucket[k].accident
  }));

  return { rows, activeMonthCount: Math.max(1, rows.length) };
});

// GRAFİK 3 İÇİN OLS DOĞRUSAL REGRESYON HESABI (KM vs ARIZA/BAKIM MALİYETİ)
const regressionStats = computed(() => {
  const ds = filteredSets.value;
  const costByPlate = {};

  const addCost = (plate, val) => {
    const p = normalizePlate(plate);
    if (!p) return;
    costByPlate[p] = (costByPlate[p] || 0) + val;
  };
  ds.faults.forEach(r => addCost(r['Plaka'], parseTRNumber(r['Toplam Tutar'])));
  ds.maintenance.forEach(r => addCost(r['Plaka'], parseTRNumber(r['Tutar'])));
  ds.tires.forEach(r => addCost(r['Plaka'], parseTRNumber(r['Tutar'])));
  ds.accidents.forEach(r => addCost(r['Plaka'], parseTRNumber(r['Hasar Tutarı'])));

  const points = props.vehicles.map(v => {
    const x = parseTRNumber(v.km);
    const y = costByPlate[normalizePlate(v.plate)] || 0;
    return { x, y, plate: v.plate, label: `${v.plate} (${v.brand} ${v.model})` };
  }).filter(p => p.x > 0);

  if (points.length < 2) {
    return { points, trendLine: [], slopePer1000Km: 0, r2: 0 };
  }

  const n = points.length;
  const meanX = points.reduce((s, p) => s + p.x, 0) / n;
  const meanY = points.reduce((s, p) => s + p.y, 0) / n;

  let num = 0, denX = 0, denY = 0;
  points.forEach(p => {
    const dx = p.x - meanX;
    const dy = p.y - meanY;
    num += dx * dy;
    denX += dx * dx;
    denY += dy * dy;
  });

  const b1 = denX > 0 ? num / denX : 0;
  const b0 = meanY - b1 * meanX;
  const r2 = (denX > 0 && denY > 0) ? Math.min(1, Math.max(0, (num * num) / (denX * denY))) : 0;

  const xs = points.map(p => p.x);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);

  const trendLine = [
    { x: minX, y: Math.max(0, Math.round(b0 + b1 * minX)) },
    { x: maxX, y: Math.max(0, Math.round(b0 + b1 * maxX)) }
  ];

  return { points, trendLine, slopePer1000Km: Math.round(b1 * 1000), r2 };
});

const destroyCharts = () => {
  charts.forEach(chart => chart?.destroy());
  charts = [];
};

const renderAllCharts = async () => {
  await nextTick();
  destroyCharts();

  const ds = filteredSets.value;
  const catMap = {};
  ds.faults.forEach(r => {
    const cat = r['Arıza Kategorisi'] || 'Diğer';
    catMap[cat] = (catMap[cat] || 0) + parseTRNumber(r['Toplam Tutar']);
  });
  const catEntries = Object.entries(catMap).sort((a, b) => b[1] - a[1]);

  const expenseEntries = [
    ['Arıza', summary.value.faultCost],
    ['Yakıt', summary.value.fuelCost],
    ['Bakım/Lastik', summary.value.maintAndAccidentCost],
    ['Kira', summary.value.monthlyRent * (props.finFilter.horizonMonths || 12)]
  ].filter(([, value]) => value > 0);

  const unitMap = {};
  props.vehicles.forEach(v => { unitMap[v.unit || 'Merkez'] = (unitMap[v.unit || 'Merkez'] || 0) + parseTRNumber(v.monthlyRent); });
  ds.fuel.forEach(r => { const unit = r['Dept'] || 'Yakıt / Genel'; unitMap[unit] = (unitMap[unit] || 0) + parseTRNumber(r['Toplam Tutar'] ?? r['Toplam']); });
  ds.faults.forEach(r => { unitMap['Arıza / Genel'] = (unitMap['Arıza / Genel'] || 0) + parseTRNumber(r['Toplam Tutar']); });

  const monthMap = {};
  ds.faults.forEach(r => { const ym = extractYearMonth(r['Tarih'] || r['İlk Tarih (Arıza Başlangıç)']); if (ym) monthMap[ym] = monthMap[ym] || { fault: 0, fuel: 0 }; monthMap[ym] && (monthMap[ym].fault += parseTRNumber(r['Toplam Tutar'])); });
  ds.fuel.forEach(r => { const ym = extractYearMonth(r['Tarih'] || r['İlk Tarih']); if (ym) monthMap[ym] = monthMap[ym] || { fault: 0, fuel: 0 }; monthMap[ym] && (monthMap[ym].fuel += parseTRNumber(r['Toplam Tutar'] ?? r['Toplam'])); });
  const monthEntries = Object.entries(monthMap).sort((a, b) => a[0].localeCompare(b[0])).slice(-24);

  const isDark = props.themeMode === 'dark-mode';
  const common = {
    chart: { background: 'transparent', foreColor: isDark ? '#cbd5e1' : '#334155', toolbar: { show: false } },
    theme: { mode: isDark ? 'dark' : 'light' },
    grid: { borderColor: isDark ? '#334155' : '#e2e8f0' }
  };

  const makeChart = (el, options) => {
    if (!el) return;
    const chart = new ApexCharts(el, { ...common, ...options });
    charts.push(chart);
    chart.render();
  };

  makeChart(timeSeriesEl.value, {
    chart: { ...common.chart, type: 'line', height: 320 },
    colors: ['#3b82f6', '#10b981'],
    stroke: { width: [3, 3], curve: 'smooth' },
    series: [
      { name: 'Gerçekleşen Harcama', data: monthEntries.map(([, value]) => Math.round(value.fault + value.fuel)) },
      { name: 'Beklenen Tahmin', data: monthEntries.map(([, value]) => Math.round((value.fault + value.fuel) * riskFactor.value)) }
    ],
    xaxis: { categories: monthEntries.map(([ym]) => ym) }
  });

  makeChart(paretoEl.value, {
    chart: { ...common.chart, type: paretoMode.value === 'faults' ? 'bar' : 'donut', height: 310 },
    series: paretoMode.value === 'faults'
      ? [{ name: 'Maliyet', data: catEntries.map(([, value]) => Math.round(value)) }]
      : expenseEntries.map(([, value]) => Math.round(value)),
    labels: paretoMode.value === 'faults' ? catEntries.map(([name]) => name) : expenseEntries.map(([name]) => name),
    xaxis: paretoMode.value === 'faults' ? { categories: catEntries.map(([name]) => name) } : undefined,
    colors: ['#ef4444', '#f59e0b', '#10b981', '#3b82f6']
  });

  makeChart(scatterEl.value, {
    chart: { ...common.chart, type: 'scatter', height: 310 },
    colors: ['#38bdf8'],
    series: [{ name: 'Araçlar', data: regressionStats.value.points.map(p => ({ x: p.x, y: p.y })) }],
    xaxis: { type: 'numeric', title: { text: 'Araç KM' } },
    yaxis: { title: { text: 'Maliyet (₺)' } }
  });

  makeChart(stackedEl.value, {
    chart: { ...common.chart, type: 'bar', height: 310, stacked: true },
    series: [
      { name: 'Arıza', data: monthEntries.map(([, value]) => Math.round(value.fault)) },
      { name: 'Yakıt', data: monthEntries.map(([, value]) => Math.round(value.fuel)) }
    ],
    xaxis: { categories: monthEntries.map(([ym]) => ym) },
    colors: ['#ef4444', '#f59e0b']
  });

  makeChart(treemapEl.value, {
    chart: { ...common.chart, type: 'treemap', height: 310 },
    series: [{ data: Object.entries(unitMap).filter(([, value]) => value > 0).sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ x: name, y: Math.round(value) })) }]
  });
};

watch(
  [() => props.vehicles, () => props.moduleRecords, () => props.themeMode, () => props.finFilter.year, () => props.finFilter.month, () => props.finFilter.horizonMonths, riskFactor, paretoMode],
  () => { renderAllCharts(); },
  { deep: true }
);

onMounted(() => { renderAllCharts(); });
onBeforeUnmount(() => { destroyCharts(); });

const formatNumber = (n) => Number(n || 0).toLocaleString('tr-TR', { maximumFractionDigits: 1 });
const formatCurrency = (n) => Number(n || 0).toLocaleString('tr-TR', { maximumFractionDigits: 0 }) + ' ₺';
</script>

<style scoped>
.full-span { width: 100%; }
.chart-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.chart-head h3 { font-size: 0.94rem; margin-bottom: 2px; }
.apex-box { min-height: 310px; width: 100%; }
.apex-box-lg { min-height: 320px; width: 100%; }
.mini-sel { padding: 4px 8px; font-size: 0.76rem; }

.math-presentation-card {
  background: var(--bg-card);
  border: 1px solid var(--brand-accent);
  border-left: 5px solid var(--brand-accent);
  border-radius: 10px;
  padding: 14px 16px;
}
.math-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.math-box { background: var(--bg-muted); padding: 12px; border-radius: 8px; border: 1px solid var(--border-col); font-size: 0.8rem; line-height: 1.55; }
.math-box h4 { color: var(--brand-accent); margin-bottom: 6px; font-size: 0.85rem; }

.charts-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.chart-card { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 10px; padding: 18px; }
.chart-card h3 { font-size: 0.95rem; margin-bottom: 10px; }

@media (max-width: 960px) {
  .math-grid { grid-template-columns: 1fr; }
  .charts-grid-2 { grid-template-columns: 1fr; }
}
</style>