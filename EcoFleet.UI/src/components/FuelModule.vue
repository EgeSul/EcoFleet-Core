<template>
  <section class="fuel-module fade-in">
    
    <!-- ÜST ÖZET KPI KARTLARI -->
    <div class="kpi-grid">
      <div class="kpi-card kpi-amber">
        <div class="kpi-head">TOPLAM YAKIT HARCAMASI</div>
        <div class="kpi-val">{{ formatCurrency(stats.totalAmount) }}</div>
        <div class="kpi-sub">Filtrelenen {{ filteredRecords.length }} Fiş</div>
      </div>
      <div class="kpi-card kpi-blue">
        <div class="kpi-head">TOPLAM TÜKETİLEN YAKIT</div>
        <div class="kpi-val">{{ formatNumber(stats.totalLiters) }} Lt</div>
        <div class="kpi-sub">Ort. Fiş: {{ formatNumber(stats.avgLiterPerFill) }} Lt</div>
      </div>
      <div class="kpi-card kpi-teal">
        <div class="kpi-head">ORTALAMA BİRİM FİYAT</div>
        <div class="kpi-val">{{ stats.avgUnitPrice.toFixed(2) }} ₺/Lt</div>
        <div class="kpi-sub">Ağırlıklı Litre Ortalaması</div>
      </div>
      <div class="kpi-card kpi-purple">
        <div class="kpi-head">AKTİF PLAKA & DEPARTMAN</div>
        <div class="kpi-val">{{ stats.uniquePlates }} Araç</div>
        <div class="kpi-sub">{{ stats.uniqueDepts }} Farklı Birim / Dept</div>
      </div>
      <div class="kpi-card kpi-red" @click="toggleAnomalyFilter" style="cursor:pointer;" title="Yüksek litre (>100 Lt) veya eksik fiş/KM kayıtlarını filtrele">
        <div class="kpi-head">DENETİM / ANOMALİ UYARISI</div>
        <div class="kpi-val">{{ stats.anomalyCount }} Kayıt</div>
        <div class="kpi-sub">>100 Lt Alım veya Fiş No 'X'</div>
      </div>
    </div>

    <!-- PETROL OFİSİ EXCEL YÜKLEME VE AKSİYON ÇUBUĞU -->
    <div class="toolbar-card justify-between">
      <div class="search-box" style="max-width: 380px;">
        <i class="fas fa-search"></i>
        <input 
          type="text" 
          v-model="filters.search" 
          placeholder="Plaka, Fiş No, Bayi Adı veya Departman ara..." 
        />
        <button v-if="filters.search" class="clear-btn" @click="filters.search = ''"><i class="fas fa-times"></i></button>
      </div>

      <div class="action-buttons">
        <button v-if="canEditOperations" class="btn-teal" @click="openManualModal">
          <i class="fas fa-plus"></i> Manuel Yakıt Fişi
        </button>
        <button v-if="canManageVehicles" class="btn-success" @click="triggerPoExcel">
          <i class="fas fa-gas-pump"></i> Petrol Ofisi Excel (.xlsx) Yükle
        </button>
        <button class="btn-primary" @click="exportFilteredFuelXLSX">
          <i class="fas fa-file-excel"></i> Listeyi İndir (.xlsx)
        </button>
        <button class="btn-outline" @click="exportDeptSummaryXLSX">
          <i class="fas fa-layer-group"></i> Departman Özeti (.xlsx)
        </button>
      </div>
    </div>

    <!-- DETAYLI FİLTRELEME ŞERİDİ -->
    <div class="toolbar-card">
      <div class="filter-group" style="width:100%;">
        <select v-model="filters.dept" class="ctrl-select">
          <option value="">Tüm Departmanlar ({{ uniqueDepts.length }})</option>
          <option v-for="d in uniqueDepts" :key="d" :value="d">{{ d }}</option>
        </select>

        <select v-model="filters.fuelType" class="ctrl-select">
          <option value="">Tüm Yakıt Tipleri</option>
          <option v-for="ft in uniqueFuelTypes" :key="ft" :value="ft">{{ ft }}</option>
        </select>

        <select v-model="filters.station" class="ctrl-select" style="max-width: 240px;">
          <option value="">Tüm Bayiler / İstasyonlar ({{ uniqueStations.length }})</option>
          <option v-for="st in uniqueStations" :key="st" :value="st">{{ st }}</option>
        </select>

        <input type="date" v-model="filters.startDate" class="ctrl-select" title="Başlangıç Tarihi" />
        <input type="date" v-model="filters.endDate" class="ctrl-select" title="Bitiş Tarihi" />

        <label class="anomaly-check">
          <input type="checkbox" v-model="filters.onlyAnomaly" />
          <span>🚨 Sadece Anomali (>100 Lt / Fiş 'X')</span>
        </label>

        <select v-model="pageSize" class="ctrl-select" style="margin-left:auto;">
          <option :value="25">25 Satır</option>
          <option :value="50">50 Satır</option>
          <option :value="100">100 Satır</option>
          <option :value="500">500 Satır</option>
        </select>

        <button class="btn-outline btn-sm" @click="resetFilters">Sıfırla</button>
      </div>
    </div>

    <!-- DEPARTMAN BAZLI HIZLI ÖZET ŞERİDİ (ÜST 5 HARCAMA YAPAN BİRİM) -->
    <div v-if="topDepartments.length > 0" class="dept-summary-bar mb-3">
      <div class="dept-chip" v-for="d in topDepartments" :key="d.dept" @click="filters.dept = (filters.dept === d.dept ? '' : d.dept)" :class="{ active: filters.dept === d.dept }">
        <span class="dc-name">{{ d.dept }}</span>
        <strong>{{ formatCurrency(d.total) }}</strong>
        <small>{{ formatNumber(d.liters) }} Lt • {{ d.count }} Fiş</small>
      </div>
    </div>

    <!-- YAKIT FİŞLERİ ANA TABLOSU (PETROL OFİSİ 11 SÜTUN) -->
    <div class="table-card">
      <div class="table-scroll">
        <table class="muski-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Dept (Birim)</th>
              <th>Araç Tipi</th>
              <th>Plaka (Tıkla ➔ 52 Bilgi)</th>
              <th>Tarih & Saat</th>
              <th>Yakıt Tipi</th>
              <th>Birim Fiyat</th>
              <th>Toplam Litre</th>
              <th>Toplam Tutar</th>
              <th>KM</th>
              <th>Fiş No</th>
              <th>Bayi Adı</th>
              <th>İşlem</th>
            </tr>
          </thead>
          <tbody>
            <tr 
              v-for="rec in paginatedRecords" 
              :key="rec.id" 
              :class="{ 'row-anomaly': isAnomalyRow(rec) }"
            >
              <td class="font-mono">#{{ rec.id }}</td>
              <td><span class="pill pill-rent">{{ rec['Dept'] || '-' }}</span></td>
              <td><small>{{ rec['Araç Tipi'] || '-' }}</small></td>
              <td>
                <strong class="plate-badge" @click="$emit('open-plate-52', rec['Plaka'])" title="52 Bilgi Kartını Aç">
                  {{ rec['Plaka'] }}
                </strong>
              </td>
              <td class="font-mono">{{ rec['Tarih'] || rec['İlk Tarih'] || '-' }}</td>
              <td>
                <span :class="['fuel-pill', fuelTypeClass(rec['Yakıt Tipi'] || rec['Yakıt Türü'])]">
                  {{ rec['Yakıt Tipi'] || rec['Yakıt Türü'] || '-' }}
                </span>
              </td>
              <td class="font-mono">{{ formatDecimal(rec['Birim Fiyat']) }} ₺</td>
              <td class="font-mono font-bold">
                {{ formatDecimal(rec['Toplam Litre'] ?? rec['Litre']) }} Lt
                <span v-if="parseTRNumber(rec['Toplam Litre'] ?? rec['Litre']) >= 100" class="anom-tag" title="Tek seferde 100 Litre ve üzeri yüksek yakıt alımı">⚠️</span>
              </td>
              <td class="font-mono font-bold text-amber">{{ formatCurrency(parseTRNumber(rec['Toplam Tutar'] ?? rec['Toplam'])) }}</td>
              <td class="font-mono">{{ formatKm(rec['KM'] || rec['Son KM']) }}</td>
              <td class="font-mono">
                <span :class="rec['Fiş No'] === 'X' ? 'pill pill-danger' : ''">{{ rec['Fiş No'] || '-' }}</span>
              </td>
              <td class="bayi-cell" :title="rec['Bayi Adı'] || rec['İstasyon']">{{ rec['Bayi Adı'] || rec['İstasyon'] || '-' }}</td>
              <td>
                <div class="row-actions">
                  <button class="btn-teal btn-xs" @click="$emit('open-plate-360', rec['Plaka'])" title="360° Operasyon Karnesi">🔎 360°</button>
                  <button v-if="canDelete" class="act-btn passive" @click="deleteRecord(rec.id)" title="Fişi Sil"><i class="fas fa-trash"></i></button>
                </div>
              </td>
            </tr>
            <tr v-if="paginatedRecords.length === 0">
              <td colspan="13" class="empty-row">
                Seçilen kriterlere uygun yakıt kaydı bulunamadı. Sağ üstten <strong>Petrol Ofisi Excel (.xlsx)</strong> dosyasını doğrudan yükleyebilirsiniz.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="table-footer">
        <span>Toplam <strong>{{ filteredRecords.length }}</strong> yakıt fişinden <strong>{{ paginatedRecords.length }}</strong> kayıt gösteriliyor (Sayfa {{ currentPage }} / {{ totalPages }}).</span>
        <div class="pagination-btns">
          <button class="btn-outline btn-sm" :disabled="currentPage <= 1" @click="currentPage--">◀ Önceki</button>
          <button class="btn-outline btn-sm" :disabled="currentPage >= totalPages" @click="currentPage++">Sonraki ▶</button>
        </div>
      </div>
    </div>

    <!-- GİZLİ PETROL OFİSİ EXCEL DOSYA SEÇİCİ -->
    <input type="file" ref="poFileInput" accept=".xlsx,.xls,.csv" @change="handlePoFileSelect" hidden />

    <!-- MODAL 1: PETROL OFİSİ EXCEL ÖNİZLEME VE AKILLI AKTARIM ONAYI -->
    <div class="modal-backdrop" v-if="importPreview.open" @click.self="!importPreview.uploading && (importPreview.open = false)">
      <div class="modal-window modal-xl fade-in-up">
        <div class="modal-header">
          <div>
            <h2>⛽ Petrol Ofisi Automatic Excel Aktarım Önizlemesi</h2>
            <small style="opacity:0.85;">{{ importPreview.fileName }} — Başlık Satırı: #{{ importPreview.headerRowIndex + 1 }}</small>
          </div>
          <button v-if="!importPreview.uploading" class="icon-btn" @click="importPreview.open = false"><i class="fas fa-times"></i></button>
        </div>

        <div class="modal-body">
          <!-- Rapor Üst Bilgisi (Logo altındaki dönem ve müşteri bilgisi) -->
          <div class="po-meta-strip mb-3">
            <div class="po-meta-item"><span>Rapor Müşterisi</span><strong>{{ importPreview.meta.customer || 'MUSKİ / Muğla Akaryakıt' }}</strong></div>
            <div class="po-meta-item"><span>Faturalama Dönemi</span><strong>{{ importPreview.meta.period || 'Otomatik Algılandı' }}</strong></div>
            <div class="po-meta-item"><span>Okunan Geçerli Satır</span><strong class="text-success">{{ importPreview.rows.length }} Fiş</strong></div>
            <div class="po-meta-item"><span>Toplam Litre / Tutar</span><strong>{{ formatNumber(importPreview.totalLiters) }} Lt / {{ formatCurrency(importPreview.totalAmount) }}</strong></div>
          </div>

          <!-- Parçalı Yükleme İlerleme Çubuğu -->
          <div v-if="importPreview.uploading" class="upload-progress-box mb-3">
            <div class="up-label">
              <span>SQL Veritabanına Aktarılıyor (Çift Kayıt Korumalı)...</span>
              <strong>%{{ importPreview.progressPct }} ({{ importPreview.processedCount }} / {{ importPreview.rows.length }})</strong>
            </div>
            <div class="up-track"><div class="up-fill" :style="{ width: importPreview.progressPct + '%' }"></div></div>
          </div>

          <p class="text-muted mb-2" style="font-size:0.82rem;">
            İlk 15 satırın ayrıştırılmış önizlemesi (Mükerrer fişler veritabanında <code>row_hash</code> ile otomatik iptal edilir):
          </p>

          <div class="table-card">
            <div class="table-scroll" style="max-height: 330px;">
              <table class="muski-table">
                <thead>
                  <tr>
                    <th v-for="col in PO_FIELDS" :key="col">{{ col }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(r, idx) in importPreview.rows.slice(0, 15)" :key="idx">
                    <td v-for="col in PO_FIELDS" :key="col">{{ r[col] || '-' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="modal-footer">
          <button class="btn-outline" :disabled="importPreview.uploading" @click="importPreview.open = false">İptal</button>
          <button class="btn-success" :disabled="importPreview.uploading || importPreview.rows.length === 0" @click="commitPoImportToSql">
            <i class="fas fa-database"></i>
            {{ importPreview.uploading ? 'Aktarılıyor...' : `${importPreview.rows.length} Yakıt Fişini Veritabanına İşle` }}
          </button>
        </div>
      </div>
    </div>

    <!-- MODAL 2: MANUEL YAKIT FİŞİ EKLEME -->
    <div class="modal-backdrop" v-if="manualModalOpen" @click.self="manualModalOpen = false">
      <div class="modal-window fade-in-up">
        <div class="modal-header">
          <h2>⛽ Yeni Manuel Yakıt Fişi Ekle</h2>
          <button class="icon-btn" @click="manualModalOpen = false"><i class="fas fa-times"></i></button>
        </div>
        <div class="modal-body">
          <div class="form-grid-3">
            <div class="form-group">
              <label>Plaka *</label>
              <input type="text" list="muski-plates-datalist" v-model="manualForm['Plaka']" placeholder="Örn: 48ADZ838" @change="onManualPlateChange" />
              <datalist id="muski-plates-datalist">
                <option v-for="v in vehicles" :key="v.id" :value="v.plate">{{ v.plate }} ({{ v.unit }})</option>
              </datalist>
            </div>
            <div class="form-group">
              <label>Dept (Departman / Birim)</label>
              <input type="text" v-model="manualForm['Dept']" placeholder="Örn: KANAL / ELEKTRİK / İÇME SUYU" />
            </div>
            <div class="form-group">
              <label>Araç Tipi</label>
              <input type="text" v-model="manualForm['Araç Tipi']" placeholder="Örn: 2M3 KAMYONET" />
            </div>
            <div class="form-group">
              <label>Tarih *</label>
              <input type="datetime-local" v-model="manualDateInput" />
            </div>
            <div class="form-group">
              <label>Yakıt Tipi</label>
              <select v-model="manualForm['Yakıt Tipi']">
                <option value="Motorin MED">Motorin MED</option>
                <option value="Motorin (Ultimate)">Motorin (Ultimate)</option>
                <option value="KBN95 V/MAX 95">KBN95 V/MAX 95</option>
                <option value="LPG">LPG</option>
              </select>
            </div>
            <div class="form-group">
              <label>Birim Fiyat (₺) *</label>
              <input type="number" step="0.01" v-model="manualForm['Birim Fiyat']" @input="recalcManualTotal" />
            </div>
            <div class="form-group">
              <label>Toplam Litre *</label>
              <input type="number" step="0.01" v-model="manualForm['Toplam Litre']" @input="recalcManualTotal" />
            </div>
            <div class="form-group">
              <label>Toplam Tutar (₺)</label>
              <input type="number" step="0.01" v-model="manualForm['Toplam Tutar']" />
            </div>
            <div class="form-group">
              <label>KM</label>
              <input type="number" v-model="manualForm['KM']" placeholder="Örn: 54200" />
            </div>
            <div class="form-group">
              <label>Fiş No</label>
              <input type="text" v-model="manualForm['Fiş No']" placeholder="Örn: 00423128" />
            </div>
            <div class="form-group" style="grid-column: span 2;">
              <label>Bayi Adı / İstasyon</label>
              <input type="text" v-model="manualForm['Bayi Adı']" placeholder="Örn: HAS PETROL ÜRÜNLERİ-MUĞLA" />
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-outline" @click="manualModalOpen = false">İptal</button>
          <button class="btn-primary" @click="saveManualFuelRecord">💾 Fişi Veritabanına Kaydet</button>
        </div>
      </div>
    </div>

  </section>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue';

const props = defineProps({
  records: { type: Array, default: () => [] },
  vehicles: { type: Array, default: () => [] },
  canEditOperations: { type: Boolean, default: true },
  canManageVehicles: { type: Boolean, default: false },
  canDelete: { type: Boolean, default: false },
  apiFetch: { type: Function, required: true }
});

const emit = defineEmits(['refresh-data', 'notify', 'open-plate-52', 'open-plate-360']);

// Petrol Ofisi Automatic Excel'indeki 11 Standart Sütun
const PO_FIELDS = [
  "Dept", "Araç Tipi", "Plaka", "Tarih", "Yakıt Tipi",
  "Birim Fiyat", "Toplam Litre", "Toplam Tutar", "KM", "Fiş No", "Bayi Adı"
];

const filters = reactive({
  search: '',
  dept: '',
  fuelType: '',
  station: '',
  startDate: '',
  endDate: '',
  onlyAnomaly: false
});

const pageSize = ref(50);
const currentPage = ref(1);
const poFileInput = ref(null);

const importPreview = reactive({
  open: false,
  fileName: '',
  headerRowIndex: 0,
  meta: { customer: '', period: '' },
  rows: [],
  totalLiters: 0,
  totalAmount: 0,
  uploading: false,
  processedCount: 0,
  progressPct: 0
});

const manualModalOpen = ref(false);
const manualDateInput = ref('');
const manualForm = reactive({
  "Dept": "", "Araç Tipi": "", "Plaka": "", "Tarih": "", "Yakıt Tipi": "Motorin MED",
  "Birim Fiyat": "", "Toplam Litre": "", "Toplam Tutar": "", "KM": "", "Fiş No": "", "Bayi Adı": ""
});

// YARDIMCI DÖNÜŞÜM FONKSİYONLARI
const normalizeKey = (s) => String(s || '').toLowerCase().trim()
  .replace(/ı/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/ü/g, 'u').replace(/ö/g, 'o').replace(/ç/g, 'c')
  .replace(/[^a-z0-9]/g, '');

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

// Crystal Reports Türkçe karakter bozulmalarını temizler (Örn: YÇME SUYU -> İÇME SUYU)
const cleanDeptLabel = (raw) => {
  const s = String(raw || '').trim().replace(/\s+/g, ' ');
  if (!s) return 'BELİRTİLMEMİŞ';
  return s
    .replace(/^YÇME\s+SUYU/i, 'İÇME SUYU')
    .replace(/DAYRESY/gi, 'DAİRESİ')
    .replace(/HYZMETLERY/gi, 'HİZMETLERİ')
    .replace(/KANALYZASYON/gi, 'KANALİZASYON');
};

// "23/09/2026 10:00:00" veya "2026-11-01" -> "2026-09-23" (filtreleme için)
const toIsoDate = (raw) => {
  const s = String(raw || '').trim();
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
  const m = s.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
  if (m) return `${m[3]}-${m[2]}-${m[1]}`;
  return '';
};

const isAnomalyRow = (rec) => {
  const lt = parseTRNumber(rec['Toplam Litre'] ?? rec['Litre']);
  const fis = String(rec['Fiş No'] || '').trim().toUpperCase();
  return lt >= 100 || fis === 'X';
};

// FİLTRE SEÇENEKLERİ
const uniqueDepts = computed(() => [...new Set(props.records.map(r => r['Dept']).filter(Boolean))].sort());
const uniqueFuelTypes = computed(() => [...new Set(props.records.map(r => r['Yakıt Tipi'] || r['Yakıt Türü']).filter(Boolean))].sort());
const uniqueStations = computed(() => [...new Set(props.records.map(r => r['Bayi Adı'] || r['İstasyon']).filter(Boolean))].sort());

const filteredRecords = computed(() => {
  const q = filters.search.trim().toLowerCase();
  return props.records.filter(r => {
    if (filters.dept && (r['Dept'] || '') !== filters.dept) return false;
    if (filters.fuelType && (r['Yakıt Tipi'] || r['Yakıt Türü'] || '') !== filters.fuelType) return false;
    if (filters.station && (r['Bayi Adı'] || r['İstasyon'] || '') !== filters.station) return false;
    if (filters.onlyAnomaly && !isAnomalyRow(r)) return false;

    const iso = toIsoDate(r['Tarih'] || r['İlk Tarih']);
    if (filters.startDate && iso && iso < filters.startDate) return false;
    if (filters.endDate && iso && iso > filters.endDate) return false;

    if (!q) return true;
    return Object.values(r).some(v => String(v || '').toLowerCase().includes(q));
  });
});

watch(filters, () => { currentPage.value = 1; }, { deep: true });

const totalPages = computed(() => Math.max(1, Math.ceil(filteredRecords.value.length / pageSize.value)));
const paginatedRecords = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value;
  return filteredRecords.value.slice(start, start + pageSize.value);
});

// KPI VE DEPARTMAN ÖZETLERİ
const stats = computed(() => {
  const rows = filteredRecords.value;
  let totalAmount = 0, totalLiters = 0, anomalyCount = 0;
  const plates = new Set();
  const depts = new Set();

  rows.forEach(r => {
    const amt = parseTRNumber(r['Toplam Tutar'] ?? r['Toplam']);
    const lt = parseTRNumber(r['Toplam Litre'] ?? r['Litre']);
    totalAmount += amt;
    totalLiters += lt;
    if (r['Plaka']) plates.add(r['Plaka']);
    if (r['Dept']) depts.add(r['Dept']);
    if (isAnomalyRow(r)) anomalyCount++;
  });

  return {
    totalAmount,
    totalLiters,
    avgUnitPrice: totalLiters > 0 ? totalAmount / totalLiters : 0,
    avgLiterPerFill: rows.length > 0 ? totalLiters / rows.length : 0,
    uniquePlates: plates.size,
    uniqueDepts: depts.size,
    anomalyCount
  };
});

const topDepartments = computed(() => {
  const map = {};
  props.records.forEach(r => {
    const d = r['Dept'] || 'DİĞER';
    if (!map[d]) map[d] = { dept: d, total: 0, liters: 0, count: 0 };
    map[d].total += parseTRNumber(r['Toplam Tutar'] ?? r['Toplam']);
    map[d].liters += parseTRNumber(r['Toplam Litre'] ?? r['Litre']);
    map[d].count += 1;
  });
  return Object.values(map).sort((a, b) => b.total - a.total).slice(0, 6);
});

const toggleAnomalyFilter = () => { filters.onlyAnomaly = !filters.onlyAnomaly; };
const resetFilters = () => {
  filters.search = ''; filters.dept = ''; filters.fuelType = '';
  filters.station = ''; filters.startDate = ''; filters.endDate = '';
  filters.onlyAnomaly = false;
};

// ============================================================================
// PETROL OFİSİ AUTOMATIC EXCEL AYRIŞTIRICI (CR_MusteriAlisRaporu UYUMLU)
// ============================================================================
const triggerPoExcel = () => { poFileInput.value?.click(); };

const HEADER_ALIASES = {
  "Dept": ["dept", "departman", "birim", "mudurluk"],
  "Araç Tipi": ["aractipi", "aracturu", "tip"],
  "Plaka": ["plaka", "plakano"],
  "Tarih": ["tarih", "islemtarihi", "ilktarih"],
  "Yakıt Tipi": ["yakittipi", "yakitturu", "urun"],
  "Birim Fiyat": ["birimfiyat", "fiyat"],
  "Toplam Litre": ["toplamlitre", "litre", "miktar"],
  "Toplam Tutar": ["toplamtutar", "tutar", "toplam"],
  "KM": ["km", "sonkm", "kilometre"],
  "Fiş No": ["fisno", "belgeno", "fis"],
  "Bayi Adı": ["bayiadi", "istasyon", "bayi"]
};

const handlePoFileSelect = async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;

  try {
    if (!window.XLSX) {
      emit('notify', '❌ Excel motoru (SheetJS) henüz yüklenmedi, lütfen 2 saniye bekleyip tekrar deneyin.', 'error');
      return;
    }

    const buf = await file.arrayBuffer();
    const wb = window.XLSX.read(buf, { type: 'array' });
    const ws = wb.Sheets[wb.SheetNames[0]];
    const matrix = window.XLSX.utils.sheet_to_json(ws, { header: 1, raw: false, defval: '' });

    // 1. Üst satırlardan faturalama dönemi ve müşteri adını yakala
    let metaCustomer = '';
    let metaPeriod = '';
    let headerIdx = -1;
    let colMap = {};

    const scanLimit = Math.min(matrix.length, 45);
    for (let r = 0; r < scanLimit; r++) {
      const row = matrix[r] || [];
      const joined = row.map(c => String(c || '').trim()).filter(Boolean).join(' ');
      if (/faturalama\s*dönemi/i.test(joined)) metaPeriod = joined.replace(/.*faturalama\s*dönemi\s*:?\s*/i, '').trim();
      if (/müşteri\s*adı/i.test(joined)) metaCustomer = joined.replace(/.*müşteri\s*adı\s*:?\s*/i, '').trim();

      // Başlık satırını tespit et (içinde Plaka + Birim Fiyat veya Toplam Litre olan satır)
      const tempMap = {};
      row.forEach((cell, cIdx) => {
        const nk = normalizeKey(cell);
        if (!nk) return;
        for (const [canonical, aliases] of Object.entries(HEADER_ALIASES)) {
          if (tempMap[canonical] === undefined && aliases.includes(nk)) {
            tempMap[canonical] = cIdx;
          }
        }
      });

      if (tempMap["Plaka"] !== undefined && (tempMap["Toplam Litre"] !== undefined || tempMap["Toplam Tutar"] !== undefined)) {
        headerIdx = r;
        colMap = tempMap;
        break;
      }
    }

    if (headerIdx === -1) {
      emit('notify', '❌ Geçerli Petrol Ofisi / Yakıt başlık satırı (Plaka, Toplam Litre, Toplam Tutar) bulunamadı!', 'error');
      e.target.value = '';
      return;
    }

    // 2. Veri satırlarını ayrıştır ve temizle
    const parsedRows = [];
    let sumLt = 0, sumAmt = 0;

    for (let r = headerIdx + 1; r < matrix.length; r++) {
      const row = matrix[r] || [];
      const rawPlate = String(row[colMap["Plaka"]] ?? '').trim().toUpperCase();
      if (!rawPlate || /toplam|genel|sayfa/i.test(rawPlate)) continue;

      const unitPrice = parseTRNumber(row[colMap["Birim Fiyat"]]);
      const liters = parseTRNumber(row[colMap["Toplam Litre"]]);
      let totalAmt = parseTRNumber(row[colMap["Toplam Tutar"]]);
      if (totalAmt === 0 && unitPrice > 0 && liters > 0) totalAmt = Number((unitPrice * liters).toFixed(2));

      // Litre ve tutar ikisi de sıfırsa geçersiz alt toplam / boş satırdır
      if (liters <= 0 && totalAmt <= 0) continue;

      const rawKm = String(row[colMap["KM"]] ?? '').trim();
      const cleanKm = rawKm && !/^0+$/.test(rawKm) ? String(parseInt(rawKm, 10) || 0) : '0';

      const rec = {
        "Dept": colMap["Dept"] !== undefined ? cleanDeptLabel(row[colMap["Dept"]]) : "GENEL",
        "Araç Tipi": colMap["Araç Tipi"] !== undefined ? String(row[colMap["Araç Tipi"]] ?? '').trim() : "",
        "Plaka": rawPlate.replace(/\s+/g, ' '),
        "Tarih": colMap["Tarih"] !== undefined ? String(row[colMap["Tarih"]] ?? '').trim() : "",
        "Yakıt Tipi": colMap["Yakıt Tipi"] !== undefined ? String(row[colMap["Yakıt Tipi"]] ?? '').trim() : "Motorin",
        "Birim Fiyat": unitPrice.toFixed(2),
        "Toplam Litre": liters.toFixed(2),
        "Toplam Tutar": totalAmt.toFixed(2),
        "KM": cleanKm,
        "Fiş No": colMap["Fiş No"] !== undefined ? String(row[colMap["Fiş No"]] ?? '').trim() : "",
        "Bayi Adı": colMap["Bayi Adı"] !== undefined ? String(row[colMap["Bayi Adı"]] ?? '').trim() : ""
      };

      parsedRows.push(rec);
      sumLt += liters;
      sumAmt += totalAmt;
    }

    if (parsedRows.length === 0) {
      emit('notify', '⚠️ Excel dosyasında aktarılacak geçerli yakıt satırı bulunamadı.', 'error');
      e.target.value = '';
      return;
    }

    importPreview.fileName = file.name;
    importPreview.headerRowIndex = headerIdx;
    importPreview.meta = { customer: metaCustomer, period: metaPeriod };
    importPreview.rows = parsedRows;
    importPreview.totalLiters = sumLt;
    importPreview.totalAmount = sumAmt;
    importPreview.uploading = false;
    importPreview.processedCount = 0;
    importPreview.progressPct = 0;
    importPreview.open = true;
  } catch (err) {
    emit('notify', `❌ Excel okuma hatası: ${err.message}`, 'error');
  }
  e.target.value = '';
};

// 500'ERLİ PARÇALARLA SQL'E AKTARIM (BİN+ SATIRLIK PETROL OFİSİ RAPORLARI İÇİN)
const commitPoImportToSql = async () => {
  importPreview.uploading = true;
  importPreview.processedCount = 0;
  importPreview.progressPct = 0;

  const CHUNK_SIZE = 500;
  let totalAdded = 0, totalSkipped = 0;

  try {
    for (let i = 0; i < importPreview.rows.length; i += CHUNK_SIZE) {
      const chunk = importPreview.rows.slice(i, i + CHUNK_SIZE);
      const res = await props.apiFetch('/modules/bulk-import', {
        method: 'POST',
        body: JSON.stringify({ module_key: 'fuel', rows: chunk })
      });
      totalAdded += res.added || 0;
      totalSkipped += res.skipped || 0;
      importPreview.processedCount = Math.min(importPreview.rows.length, i + chunk.length);
      importPreview.progressPct = Math.round((importPreview.processedCount / importPreview.rows.length) * 100);
    }

    emit('notify', `⛽ Petrol Ofisi Aktarımı Tamamlandı! Yeni: ${totalAdded} | Mükerrer İptal: ${totalSkipped}`);
    importPreview.open = false;
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ SQL aktarım hatası: ${err.message}`, 'error');
  } finally {
    importPreview.uploading = false;
  }
};

// MANUEL KAYIT İŞLEMLERİ
const openManualModal = () => {
  Object.keys(manualForm).forEach(k => { manualForm[k] = k === 'Yakıt Tipi' ? 'Motorin MED' : ''; });
  const now = new Date();
  manualDateInput.value = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  manualModalOpen.value = true;
};

const onManualPlateChange = () => {
  const norm = String(manualForm['Plaka'] || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  const found = props.vehicles.find(v => String(v.plate || '').toUpperCase().replace(/[^A-Z0-9]/g, '') === norm);
  if (found) {
    if (!manualForm['Dept']) manualForm['Dept'] = found.unit || '';
    if (!manualForm['Araç Tipi']) manualForm['Araç Tipi'] = found.type || '';
  }
};

const recalcManualTotal = () => {
  const p = parseTRNumber(manualForm['Birim Fiyat']);
  const l = parseTRNumber(manualForm['Toplam Litre']);
  if (p > 0 && l > 0) manualForm['Toplam Tutar'] = (p * l).toFixed(2);
};

const saveManualFuelRecord = async () => {
  if (!manualForm['Plaka'] || !manualForm['Toplam Litre']) {
    emit('notify', '❌ Plaka ve Toplam Litre alanları zorunludur!', 'error');
    return;
  }
  if (manualDateInput.value) {
    const [dPart, tPart] = manualDateInput.value.split('T');
    const [y, m, d] = dPart.split('-');
    manualForm['Tarih'] = `${d}/${m}/${y} ${tPart || '00:00'}:00`;
  }
  try {
    await props.apiFetch('/modules/create', {
      method: 'POST',
      body: JSON.stringify({ module_key: 'fuel', record: { ...manualForm } })
    });
    emit('notify', '✅ Yakıt fişi SQL veritabanına kaydedildi.');
    manualModalOpen.value = false;
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const deleteRecord = async (id) => {
  try {
    await props.apiFetch(`/modules/${id}`, { method: 'DELETE' });
    emit('notify', '🗑️ Yakıt fişi silindi.');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

// EXCEL (.XLSX) DIŞA AKTARIMLAR
const writeXlsx = (filename, sheetName, headers, rows) => {
  if (window.XLSX) {
    const ws = window.XLSX.utils.aoa_to_sheet([headers, ...rows]);
    ws['!cols'] = headers.map(() => ({ wch: 19 }));
    const wb = window.XLSX.utils.book_new();
    window.XLSX.utils.book_append_sheet(wb, ws, sheetName.slice(0, 31));
    window.XLSX.writeFile(wb, filename);
  }
};

const exportFilteredFuelXLSX = () => {
  const rows = filteredRecords.value.map(r => PO_FIELDS.map(f => r[f] ?? ''));
  writeXlsx(`MUSKI_Yakit_Tuketim_${new Date().toISOString().slice(0, 10)}.xlsx`, 'Yakit_Fisleri', PO_FIELDS, rows);
  emit('notify', '📊 Yakıt tüketim listesi Excel (.xlsx) olarak indirildi.');
};

const exportDeptSummaryXLSX = () => {
  const map = {};
  filteredRecords.value.forEach(r => {
    const d = r['Dept'] || 'DİĞER';
    if (!map[d]) map[d] = { dept: d, count: 0, liters: 0, total: 0 };
    map[d].count++;
    map[d].liters += parseTRNumber(r['Toplam Litre'] ?? r['Litre']);
    map[d].total += parseTRNumber(r['Toplam Tutar'] ?? r['Toplam']);
  });
  const headers = ['Departman (Dept)', 'Fiş Sayısı', 'Toplam Litre (Lt)', 'Toplam Tutar (₺)', 'Ort. Birim Fiyat (₺/Lt)'];
  const rows = Object.values(map)
    .sort((a, b) => b.total - a.total)
    .map(x => [x.dept, x.count, Number(x.liters.toFixed(2)), Number(x.total.toFixed(2)), Number((x.liters > 0 ? x.total / x.liters : 0).toFixed(2))]);
  writeXlsx(`MUSKI_Departman_Yakit_Ozeti_${new Date().toISOString().slice(0, 10)}.xlsx`, 'Departman_Ozeti', headers, rows);
  emit('notify', '📊 Departman bazlı yakıt özeti (.xlsx) indirildi.');
};

// BİÇİMLENDİRME YARDIMCILARI
const fuelTypeClass = (ft) => {
  const s = String(ft || '').toLowerCase();
  if (s.includes('kbn') || s.includes('95') || s.includes('benzin')) return 'fp-gas';
  if (s.includes('ultimate')) return 'fp-ult';
  return 'fp-diesel';
};

const formatKm = (val) => {
  const n = parseInt(val || 0, 10);
  return n > 0 ? `${n.toLocaleString('tr-TR')} km` : '-';
};
const formatDecimal = (val) => parseTRNumber(val).toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const formatNumber = (n) => Number(n || 0).toLocaleString('tr-TR', { maximumFractionDigits: 1 });
const formatCurrency = (n) => Number(n || 0).toLocaleString('tr-TR', { maximumFractionDigits: 2 }) + ' ₺';
</script>

<style scoped>
.dept-summary-bar { display: flex; gap: 10px; overflow-x: auto; padding-bottom: 4px; }
.dept-chip {
  background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 8px;
  padding: 9px 14px; min-width: 175px; cursor: pointer; display: flex; flex-direction: column; gap: 2px; transition: 0.15s;
}
.dept-chip:hover, .dept-chip.active { border-color: var(--brand-accent); background: rgba(47, 117, 181, 0.14); }
.dc-name { font-size: 0.72rem; font-weight: 800; color: var(--text-muted); text-transform: uppercase; }
.dept-chip strong { font-size: 0.98rem; color: var(--text-main); }
.dept-chip small { font-size: 0.72rem; color: var(--text-muted); }

.anomaly-check { display: inline-flex; align-items: center; gap: 6px; font-size: 0.8rem; font-weight: 700; color: #f87171; cursor: pointer; padding: 6px 10px; border: 1px solid rgba(239,68,68,0.35); border-radius: 6px; background: rgba(239,68,68,0.08); }
.row-anomaly { background: rgba(239, 68, 68, 0.08); }
.anom-tag { margin-left: 4px; font-size: 0.8rem; }
.text-amber { color: #f59e0b; }

.fuel-pill { padding: 3px 8px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; }
.fp-diesel { background: rgba(59, 130, 246, 0.18); color: #60a5fa; }
.fp-ult { background: rgba(16, 185, 129, 0.2); color: #34d399; }
.fp-gas { background: rgba(245, 158, 11, 0.22); color: #fbbf24; }
.bayi-cell { max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.po-meta-strip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.po-meta-item { background: var(--bg-muted); border: 1px solid var(--border-col); border-radius: 8px; padding: 10px 12px; display: flex; flex-direction: column; gap: 3px; }
.po-meta-item span { font-size: 0.72rem; color: var(--text-muted); font-weight: 700; }
.po-meta-item strong { font-size: 0.9rem; }
.text-success { color: #10b981; }

.upload-progress-box { background: var(--bg-muted); border: 1px solid var(--brand-accent); border-radius: 8px; padding: 12px; }
.up-label { display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 6px; }
.up-track { width: 100%; height: 10px; background: var(--bg-card); border-radius: 6px; overflow: hidden; }
.up-fill { height: 100%; background: #10b981; transition: width 0.25s ease; }

@media (max-width: 960px) {
  .po-meta-strip { grid-template-columns: 1fr 1fr; }
}
</style>