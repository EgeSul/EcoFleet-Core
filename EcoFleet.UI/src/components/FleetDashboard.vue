<template>
  <section class="page-section fade-in">
    <!-- KPI ÖZET KARTLARI -->
    <div class="kpi-grid">
      <div class="kpi-card kpi-blue" @click="resetFilters">
        <div class="kpi-head">TOPLAM FİLO</div>
        <div class="kpi-val">{{ vehicles.length }}</div>
        <div class="kpi-sub">52 Öznitelikli Envanter</div>
      </div>
      <div class="kpi-card kpi-red" @click="filterStatus = 'Arızalı'">
        <div class="kpi-head">ARIZALI / SERVİSTE</div>
        <div class="kpi-val">{{ faultyOrServiceCount }}</div>
        <div class="kpi-sub">{{ (moduleRecords.faults || []).length }} Toplam Arıza Kaydı</div>
      </div>
      <div class="kpi-card kpi-amber" @click="$emit('navigate', 'vize')">
        <div class="kpi-head">KASKO / SİGORTA / VİZE UYARI</div>
        <div class="kpi-val">{{ totalLegalAlertCount }}</div>
        <div class="kpi-sub">30 Günden Az Kalan / Geçen</div>
      </div>
      <div class="kpi-card kpi-green" @click="$emit('navigate', 'daily_km')">
        <div class="kpi-head">BUGÜN YAPILAN KM</div>
        <div class="kpi-val">{{ formatNumber(todayTotalKmDiff) }} km</div>
        <div class="kpi-sub">İlk & Son Düzenleme Farkı</div>
      </div>
      <div class="kpi-card kpi-teal" @click="$emit('navigate', 'financial')">
        <div class="kpi-head">TOPLAM ARIZA & BAKIM GİDERİ</div>
        <div class="kpi-val">{{ formatCurrency(totalFaultAndMaintCost) }}</div>
        <div class="kpi-sub">Detaylı Finansal Analiz</div>
      </div>
      <div class="kpi-card kpi-purple" @click="$emit('navigate', 'financial')">
        <div class="kpi-head">1 YILLIK TAHMİNİ BÜTÇE</div>
        <div class="kpi-val">{{ formatCurrency(projectedOneYearTotal) }}</div>
        <div class="kpi-sub">Gelecek 12 Ay Projeksiyonu</div>
      </div>
    </div>

    <!-- HERKESE AÇIK RESİMLİ ARAÇ FİLOSU VİTRİNİ -->
    <div class="dashboard-photo-strip">
      <div class="dps-header">
        <div>
          <strong>📷 Resimli Araç Filosu Vitrini (Herkese Açık)</strong>
          <span class="text-muted" style="margin-left:10px; font-size:0.8rem;">
            Plakaya veya resme tıkladığınızda aracın <strong>52 Detaylı Bilgi Kartı</strong> açılır.
          </span>
        </div>
        <button class="btn-outline btn-sm" @click="$emit('navigate', 'photos')">
          <i class="fas fa-images"></i> Tam Ekran Resimli Galeriye Git ({{ vehicles.length }} Araç)
        </button>
      </div>
      <div class="dps-cards">
        <div class="dps-card" v-for="v in filteredVehicles.slice(0, 8)" :key="v.id">
          <div class="dps-img-wrap" @click="$emit('open-vehicle-52', v)">
            <img :src="getVehicleImageSrc(v)" :alt="v.plate" />
            <span :class="['photo-status', statusClass(v.status)]">{{ v.status }}</span>
          </div>
          <div class="dps-body">
            <strong class="plate-badge" @click="$emit('open-vehicle-52', v)" title="52 Detaylı Bilgi Kartını Aç">
              {{ v.plate }}
            </strong>
            <div class="dps-model">{{ v.brand }} {{ v.model }} ({{ v.year }})</div>
            <div class="dps-specs">
              <span>⚙️ {{ getSpecVal(v, 'engineSize') }} cc</span>
              <span>🛞 {{ getSpecVal(v, 'tire') }}</span>
              <span>🛣️ {{ formatNumber(v.km) }} km</span>
            </div>
            <div class="dps-actions">
              <button class="btn-primary btn-xs" @click="$emit('open-vehicle-52', v)" title="52 Teknik & Kurumsal Bilgi Kartı">
                📋 52 Bilgi
              </button>
              <button class="btn-teal btn-xs" @click="$emit('open-plate-360', v.plate)" title="360° Arıza, Kaza, Yakıt & KM Geçmişi">
                🔎 360° Sorgu
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- KASKO, SİGORTA VE VİZE ERKEN UYARI ŞERİDİ -->
    <div class="insights-row" v-if="legalAlertVehicles.length > 0">
      <div class="alert-banner">
        <div class="alert-title">
          <i class="fas fa-bell flash-anim"></i>
          <strong>Vize, Kasko veya Trafik Sigortası Bitimine Yaklaşan / Geçen Araçlar ({{ legalAlertVehicles.length }} Araç)</strong>
        </div>
        <div class="alert-chips">
          <span
            v-for="av in legalAlertVehicles.slice(0, 8)"
            :key="av.id"
            :class="['alert-chip', computeLegalAlert(av).level]"
            @click="$emit('open-vehicle-52', av)"
          >
            <strong>{{ av.plate }}</strong> — {{ computeLegalAlert(av).summary }}
          </span>
        </div>
      </div>
    </div>

    <!-- 1000+ ARAÇ İÇİN ARAMA & FİLTRE ÇUBUĞU -->
    <div class="toolbar-card">
      <div class="search-box">
        <i class="fas fa-search"></i>
        <input type="text" v-model="searchQuery" placeholder="1000+ Araç İçinde Plaka, Motor Hacmi, Lastik Ebatı, Şasi, Birim veya Sorumlu Ara..." />
        <button v-if="searchQuery" class="clear-btn" @click="searchQuery = ''"><i class="fas fa-times"></i></button>
      </div>

      <div class="filter-group">
        <select v-model="filterOwnership" class="ctrl-select">
          <option value="">Tüm Mülkiyetler</option>
          <option value="Resmî">Resmî (Öz Mal)</option>
          <option value="Kiralık">Kiralık</option>
        </select>

        <select v-model="filterStatus" class="ctrl-select">
          <option value="">Tüm Durumlar</option>
          <option value="Aktif">Aktif</option>
          <option value="Arızalı">🚨 Arızalı</option>
          <option value="Serviste">🔧 Serviste / Bakımda</option>
          <option value="LEGAL_WARN">🛡️ Kasko/Sigorta/Vize Yaklaşanlar</option>
          <option value="MY_VEHICLES" v-if="currentUser.role === 'personel'">👤 Sorumlu Olduğum Araçlar</option>
        </select>

        <select v-model="filterUnit" class="ctrl-select">
          <option value="">Tüm Birimler</option>
          <option v-for="u in uniqueUnits" :key="u" :value="u">{{ u }}</option>
        </select>

        <select v-model="filterCategory" class="ctrl-select">
          <option value="">Tüm Araç Sınıfları</option>
          <option value="Ağır Vasıta">Ağır Vasıta</option>
          <option value="Kamyon">Kamyon</option>
          <option value="Kepçe">Kepçe / İş Makinesi</option>
          <option value="SUV">SUV</option>
          <option value="Sedan">Sedan</option>
          <option value="Panelvan">Panelvan</option>
          <option value="Kamyonet">Kamyonet</option>
        </select>

        <select v-model="pageSize" class="ctrl-select" title="Sayfa Başına Araç">
          <option :value="25">25 Araç / Sayfa</option>
          <option :value="50">50 Araç / Sayfa</option>
          <option :value="100">100 Araç / Sayfa</option>
          <option :value="1000">1000 Araç (Tümü)</option>
        </select>

        <button class="btn-primary" @click="$emit('open-vehicle-form', null)" v-if="canManageVehicles">
          <i class="fas fa-plus"></i> YENİ ARAÇ EKLE
        </button>
        <button class="btn-success" @click="exportFilteredVehiclesXLSX">
          <i class="fas fa-file-excel"></i> Excel (.xlsx) İndir
        </button>
      </div>
    </div>

    <!-- ANA FİLO TABLOSU -->
    <div class="table-card">
      <div class="table-scroll">
        <table class="muski-table">
          <thead>
            <tr>
              <th>Resim</th>
              <th>Plaka (Tıkla ➔ 52 Bilgi)</th>
              <th>Mülkiyet</th>
              <th>Birim & Sorumlu</th>
              <th>Marka, Model & Motor</th>
              <th>Lastik & Vites</th>
              <th>Güncel KM</th>
              <th>Bugünkü KM (İlk/Son)</th>
              <th>Durum</th>
              <th>Vize / Sigorta / Kasko</th>
              <th>Sorgu & İşlem Butonları</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="v in paginatedVehicles" :key="v.id" @dblclick="$emit('open-vehicle-52', v)">
              <td>
                <img :src="getVehicleImageSrc(v)" class="table-thumb" @click.stop="$emit('open-vehicle-52', v)" title="52 Bilgi Kartını Aç" />
              </td>
              <td>
                <strong class="plate-badge" @click.stop="$emit('open-vehicle-52', v)" title="Tıklayın: 52 Detaylı Araç Bilgi Kartı Açılır">
                  {{ v.plate }}
                </strong>
              </td>
              <td><span :class="['pill', v.ownership === 'Resmî' ? 'pill-official' : 'pill-rent']">{{ v.ownership }}</span></td>
              <td>
                <strong>{{ v.unit || '-' }}</strong>
                <small class="block-sub">👤 {{ v.responsible || 'Atanmamış' }}</small>
              </td>
              <td>
                <strong>{{ v.brand }} {{ v.model }}</strong> ({{ v.year }})
                <small class="block-sub">⚙️ {{ getSpecVal(v, 'engineSize') }} cc • {{ getSpecVal(v, 'power') }}</small>
              </td>
              <td>
                <strong>🛞 {{ getSpecVal(v, 'tire') }}</strong>
                <small class="block-sub">{{ getSpecVal(v, 'transmission') }} • {{ v.fuel }}</small>
              </td>
              <td class="font-mono font-bold">{{ formatNumber(v.km) }} km</td>
              <td>
                <span class="pill pill-official font-mono" v-if="getTodayKmForPlate(v.plate).diff > 0">
                  +{{ formatNumber(getTodayKmForPlate(v.plate).diff) }} km
                </span>
                <span class="text-muted" v-else>0 km</span>
              </td>
              <td><span :class="['status-dot', statusClass(v.status)]">{{ v.status }}</span></td>
              <td>
                <span :class="['vize-badge', computeLegalAlert(v).level]">
                  {{ computeLegalAlert(v).summary }}
                </span>
              </td>
              <td>
                <div class="row-actions">
                  <button class="btn-primary btn-xs" @click.stop="$emit('open-vehicle-52', v)" title="Motor Hacmi, Lastik, Şasi dahil 52 Bilgiyi Aç">
                    📋 52 Bilgi
                  </button>
                  <button class="btn-teal btn-xs" @click.stop="$emit('open-plate-360', v.plate)" title="Arıza, Kaza, Yakıt Fişi ve Günlük KM Geçmişini Aç">
                    🔎 360° Sorgu
                  </button>
                  <button class="act-btn edit" title="Tam Düzenle" v-if="canManageVehicles" @click.stop="$emit('open-vehicle-form', v)">
                    <i class="fas fa-edit"></i>
                  </button>
                  <button
                    v-if="currentUser.role === 'personel' && isUserResponsibleForVehicle(v)"
                    class="btn-amber btn-xs"
                    @click.stop="$emit('open-vehicle-form', v)"
                    title="Sorumlu Olduğunuz Aracın KM/Durum/Not Bilgisini Güncelleyin"
                  >
                    🔧 Zimmet Düzenle
                  </button>
                  <button class="act-btn passive" title="Plaka Doğrulamalı Sil" v-if="canDelete" @click.stop="$emit('open-secure-delete', v)">
                    <i class="fas fa-trash-alt"></i>
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="paginatedVehicles.length === 0">
              <td colspan="11" class="empty-row">Seçilen kriterlere uygun araç bulunamadı.</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="table-footer">
        <span>Toplam <strong>{{ filteredVehicles.length }}</strong> araçtan <strong>{{ paginatedVehicles.length }}</strong> adedi gösteriliyor (Sayfa {{ currentPage }} / {{ totalPages }}).</span>
        <div class="pagination-btns">
          <button class="btn-outline btn-sm" :disabled="currentPage <= 1" @click="currentPage--">◀ Önceki</button>
          <button class="btn-outline btn-sm" :disabled="currentPage >= totalPages" @click="currentPage++">Sonraki ▶</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, watch } from 'vue';
import {
  VEHICLE_FIELDS,
  normalizePlateStr,
  normalizeNameStr,
  getSpecVal,
  getVehicleImageSrc,
  computeLegalAlert,
  statusClass,
  formatNumber,
  formatCurrency,
  downloadRealXLSX
} from '../utils/fleetConfig.js';

const props = defineProps({
  vehicles: { type: Array, default: () => [] },
  moduleRecords: { type: Object, required: true },
  dailyKmLogs: { type: Array, default: () => [] },
  currentUser: { type: Object, required: true },
  canManageVehicles: { type: Boolean, default: false },
  canDelete: { type: Boolean, default: false },
  totalFaultAndMaintCost: { type: Number, default: 0 },
  projectedOneYearTotal: { type: Number, default: 0 }
});

const emit = defineEmits([
  'navigate',
  'open-vehicle-52',
  'open-plate-360',
  'open-vehicle-form',
  'open-secure-delete',
  'notify'
]);

const searchQuery = ref('');
const filterOwnership = ref('');
const filterStatus = ref('');
const filterUnit = ref('');
const filterCategory = ref('');
const pageSize = ref(50);
const currentPage = ref(1);

watch([searchQuery, filterOwnership, filterStatus, filterUnit, filterCategory, pageSize], () => {
  currentPage.value = 1;
});

const uniqueUnits = computed(() => [...new Set(props.vehicles.map(v => v.unit).filter(Boolean))]);
const faultyOrServiceCount = computed(() => props.vehicles.filter(v => v.status === 'Arızalı' || v.status === 'Serviste').length);
const legalAlertVehicles = computed(() => props.vehicles.filter(v => computeLegalAlert(v).level !== 'normal'));
const totalLegalAlertCount = computed(() => legalAlertVehicles.value.length);
const todayTotalKmDiff = computed(() => props.dailyKmLogs.reduce((acc, l) => acc + (parseFloat(l.daily_km_diff) || 0), 0));

const isUserResponsibleForVehicle = (v) => {
  return (
    normalizeNameStr(v.responsible) === normalizeNameStr(props.currentUser.full_name) ||
    normalizeNameStr(v.responsible) === normalizeNameStr(props.currentUser.username) ||
    normalizeNameStr(v.unit) === normalizeNameStr(props.currentUser.unit)
  );
};

const getTodayKmForPlate = (plate) => {
  const log = props.dailyKmLogs.find(l => normalizePlateStr(l.plate) === normalizePlateStr(plate));
  if (!log) return { first: 0, last: 0, diff: 0 };
  return { first: log.first_km, last: log.last_km, diff: log.daily_km_diff };
};

const resetFilters = () => {
  searchQuery.value = '';
  filterOwnership.value = '';
  filterStatus.value = '';
  filterUnit.value = '';
  filterCategory.value = '';
  currentPage.value = 1;
};

const filteredVehicles = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  return props.vehicles.filter(v => {
    if (filterOwnership.value && v.ownership !== filterOwnership.value) return false;
    if (filterUnit.value && v.unit !== filterUnit.value) return false;
    if (filterCategory.value && String(v.vehicle_category || '').toLowerCase() !== filterCategory.value.toLowerCase()) return false;
    if (filterStatus.value === 'LEGAL_WARN') {
      if (computeLegalAlert(v).level === 'normal') return false;
    } else if (filterStatus.value === 'MY_VEHICLES') {
      if (!isUserResponsibleForVehicle(v)) return false;
    } else if (filterStatus.value && v.status !== filterStatus.value) {
      return false;
    }
    if (!q) return true;
    return VEHICLE_FIELDS.some(f => String(getSpecVal(v, f.key)).toLowerCase().includes(q));
  });
});

const totalPages = computed(() => Math.max(1, Math.ceil(filteredVehicles.value.length / pageSize.value)));
const paginatedVehicles = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value;
  return filteredVehicles.value.slice(start, start + pageSize.value);
});

const exportFilteredVehiclesXLSX = () => {
  const headers = VEHICLE_FIELDS.map(f => f.label);
  const rows = filteredVehicles.value.map(v =>
    VEHICLE_FIELDS.map(f => f.key === 'photo' ? (v.photo ? 'VAR' : '') : getSpecVal(v, f.key))
  );
  downloadRealXLSX(`MUSKI_52_Bilgi_Filo_Envanter_${new Date().toISOString().slice(0, 10)}.xlsx`, "52_Bilgi_Envanter", headers, rows);
  emit('notify', '📊 52 Sütunlu Araç Envanteri Excel (.xlsx) olarak indirildi.');
};
</script>