<template>
  <div :class="['muski-erp-root', themeMode, `palette-${colorPalette}`]">

    <!-- 1. GİRİŞ & KAYIT BAŞVURU EKRANI -->
    <AuthGate
      v-if="!isAuthenticated"
      :apiFetch="apiFetch"
      @login-success="onLoginSuccess"
    />

    <!-- 2. ANA UYGULAMA KABUĞU -->
    <div v-else class="app-shell">
      <div v-if="mobileMenuOpen" class="mobile-backdrop" @click="mobileMenuOpen = false"></div>

      <!-- SOL MENÜ -->
      <SidebarNav
        :activePage="activePage"
        :currentModuleKey="currentModuleKey"
        :sidebarCollapsed="sidebarCollapsed"
        :mobileMenuOpen="mobileMenuOpen"
        :vehicles="vehicles"
        :moduleRecords="moduleRecords"
        :totalLegalAlertCount="totalLegalAlertCount"
        :unreadNotificationsCount="unreadNotificationsCount"
        :pendingUsersCount="pendingUsersCount"
        :canManageVehicles="canManageVehicles"
        :isAdmin="isAdmin"
        :currentUser="currentUser"
        :userInitials="userInitials"
        @toggle-collapse="sidebarCollapsed = !sidebarCollapsed"
        @close-mobile="mobileMenuOpen = false"
        @navigate="navigate"
        @open-module="openModule"
        @open-vehicle-52="openVehicle52DetailModal"
        @logout="logout"
      />

      <!-- SAĞ ANA EKRAN -->
      <div class="main-area">
        <TopHeader
          :currentPageTitle="currentPageTitle"
          :canManageVehicles="canManageVehicles"
          :unreadNotificationsCount="unreadNotificationsCount"
          :currentUser="currentUser"
          :colorPalette="colorPalette"
          :themeMode="themeMode"
          @toggle-collapse="sidebarCollapsed = !sidebarCollapsed"
          @open-mobile="mobileMenuOpen = true"
          @navigate="navigate"
          @set-palette="colorPalette = $event"
          @toggle-theme="toggleThemeMode"
          @logout="logout"
        />

        <main class="content-body">
          <!-- ANA FİLO -->
          <FleetDashboard
            v-if="activePage === 'dashboard'"
            :vehicles="vehicles"
            :moduleRecords="moduleRecords"
            :dailyKmLogs="dailyKmLogs"
            :currentUser="currentUser"
            :canManageVehicles="canManageVehicles"
            :canDelete="canDelete"
            :totalFaultAndMaintCost="financialOverview.totalFaultAndMaintCost"
            :projectedOneYearTotal="financialOverview.projectedTotal"
            @navigate="navigate"
            @open-vehicle-52="openVehicle52DetailModal"
            @open-plate-360="openPlate360Modal"
            @open-vehicle-form="openVehicleFormModal"
            @open-secure-delete="openSecureDeleteModal"
            @notify="notify"
          />

          <!-- 52 BİLGİ TEKNİK SORGU -->
          <Vehicle52Query
            v-if="activePage === 'specs_52_query'"
            :vehicles="vehicles"
            @open-vehicle-52="openVehicle52DetailModal"
            @open-plate-360="openPlate360Modal"
            @notify="notify"
          />

          <!-- 360° OPERASYON SORGU -->
          <Query360Center
            v-if="activePage === 'query_center'"
            :vehicles="vehicles"
            :moduleRecords="moduleRecords"
            :dailyKmLogs="dailyKmLogs"
            @open-plate-52="openVehicle52DetailModalByPlate"
            @open-plate-360="openPlate360Modal"
            @notify="notify"
          />

          <!-- FİNANSAL ANALİZ & 5 AKADEMİK GRAFİK -->
          <FinancialDashboard
            v-if="activePage === 'financial'"
            :vehicles="vehicles"
            :moduleRecords="moduleRecords"
            :themeMode="themeMode"
            :finFilter="finFilter"
            @export-xlsx="exportFinancialReportXLSX"
            @update-filter="updateFinFilter"
          />

          <!-- PETROL OFİSİ UYUMLU YAKIT MODÜLÜ -->
          <FuelModule
            v-if="activePage === 'module' && currentModuleKey === 'fuel'"
            :records="moduleRecords.fuel"
            :vehicles="vehicles"
            :canEditOperations="canEditOperations"
            :canManageVehicles="canManageVehicles"
            :canDelete="canDelete"
            :apiFetch="apiFetch"
            @refresh-data="loadAllBackendData"
            @notify="notify"
            @open-plate-52="openVehicle52DetailModalByPlate"
            @open-plate-360="openPlate360Modal"
          />

          <!-- YÖNETİM, GALERİ, VİZE, GÜNLÜK KM, BİLDİRİM, KULLANICI, RAPOR & DİĞER 9 MODÜL -->
          <AdminWorkspace
            v-if="isAdminWorkspacePage"
            :activePage="activePage"
            :currentModuleKey="currentModuleKey"
            :vehicles="vehicles"
            :moduleRecords="moduleRecords"
            :dailyKmLogs="dailyKmLogs"
            :notifications="notifications"
            :usersList="usersList"
            :auditLogs="auditLogs"
            :currentUser="currentUser"
            :isAdmin="isAdmin"
            :canManageVehicles="canManageVehicles"
            :canEditOperations="canEditOperations"
            :canDelete="canDelete"
            :apiFetch="apiFetch"
            @refresh-data="loadAllBackendData"
            @notify="notify"
            @open-vehicle-52="openVehicle52DetailModal"
            @open-plate-52="openVehicle52DetailModalByPlate"
            @open-plate-360="openPlate360Modal"
            @open-vehicle-form="openVehicleFormModal"
            @open-secure-delete="openSecureDeleteModal"
            @open-user-approval="openUserApprovalModal"
            @open-module-form="modals.moduleForm = true"
            @export-financial="exportFinancialReportXLSX"
          />
        </main>
      </div>

      <!-- 6 KURUMSAL MODAL -->
      <FleetModals
        :modals="modals"
        :selected52Vehicle="selected52Vehicle"
        :plate360Data="plate360Data"
        :approvalTargetUser="approvalTargetUser"
        :deleteTargetVehicle="deleteTargetVehicle"
        :editingVehicle="editingVehicle"
        :currentModuleKey="currentModuleKey"
        :vehicles="vehicles"
        :currentUser="currentUser"
        :isAdmin="isAdmin"
        :canManageVehicles="canManageVehicles"
        :apiFetch="apiFetch"
        @close="closeModal"
        @refresh-data="loadAllBackendData"
        @notify="notify"
        @open-plate-360="openPlate360Modal"
        @open-vehicle-52="openVehicle52DetailModal"
        @open-vehicle-form="openVehicleFormModal"
      />

      <!-- BİLDİRİM (TOAST) SİSTEMİ -->
      <div class="toast-stack">
        <div v-for="tItem in toasts" :key="tItem.id" :class="['toast-item', tItem.type]">
          <span>{{ tItem.text }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue';
import {
  API_BASE,
  FAULT_CATEGORIES,
  MODULES,
  describeApiError,
  normalizePlateStr,
  parseTRNum,
  toIsoDateStr,
  computeLegalAlert,
  downloadRealXLSX
} from './utils/fleetConfig.js';

import AuthGate from './components/AuthGate.vue';
import SidebarNav from './components/SidebarNav.vue';
import TopHeader from './components/TopHeader.vue';
import FleetDashboard from './components/FleetDashboard.vue';
import Vehicle52Query from './components/Vehicle52Query.vue';
import Query360Center from './components/Query360Center.vue';
import FinancialDashboard from './components/FinancialDashboard.vue';
import FuelModule from './components/FuelModule.vue';
import AdminWorkspace from './components/AdminWorkspace.vue';
import FleetModals from './components/FleetModals.vue';

// TEMA VE NAVİGASYON STATE
const themeMode = ref('dark-mode');
const colorPalette = ref('navy');
const sidebarCollapsed = ref(false);
const mobileMenuOpen = ref(false);
const activePage = ref('dashboard');
const currentModuleKey = ref('faults');

// OTURUM VE VERİ STATE
const isAuthenticated = ref(false);
const authToken = ref('');
const currentUser = reactive({ id: 0, username: '', email: '', phone: '', full_name: '', role: 'personel', unit: '', title: '' });

const vehicles = ref([]);
const dailyKmLogs = ref([]);
const notifications = ref([]);
const usersList = ref([]);
const auditLogs = ref([]);
const moduleRecords = reactive({
  faults: [], maintenance: [], tires_battery: [], insurance: [], inspection: [],
  accidents: [], assignments: [], usage: [], fuel: [], purchases: []
});

const finFilter = reactive({ year: 'ALL', month: 'ALL', horizonMonths: 12 });
// Alt bileşen filtreyi emit ile ister; sahipliği App'te kalır (prop doğrudan değiştirilmez)
const FIN_FILTER_KEYS = ['year', 'month', 'horizonMonths'];
const updateFinFilter = (key, value) => {
  if (FIN_FILTER_KEYS.includes(key)) finFilter[key] = value;
};

// MODAL STATE
const modals = reactive({
  vehicleForm: false,
  vehicle52Detail: false,
  moduleForm: false,
  secureDelete: false,
  userApproval: false,
  plate360: false
});
const selected52Vehicle = ref(null);
const plate360Data = ref(null);
const approvalTargetUser = ref(null);
const deleteTargetVehicle = ref(null);
const editingVehicle = ref(null);

// TOAST BİLDİRİMLERİ
const toasts = ref([]);
const notify = (text, type = 'success') => {
  const id = Date.now() + Math.random();
  toasts.value.push({ id, text, type });
  setTimeout(() => { toasts.value = toasts.value.filter(x => x.id !== id); }, 4200);
};

// YETKİ VE ÖZET HESAPLAMALARI
const isAdmin = computed(() => currentUser.role === 'admin');
const canManageVehicles = computed(() => ['admin', 'yetkili'].includes(currentUser.role));
const canEditOperations = computed(() => ['admin', 'yetkili', 'personel'].includes(currentUser.role));
const canDelete = computed(() => ['admin', 'yetkili'].includes(currentUser.role));
const userInitials = computed(() => (currentUser.full_name || 'U').split(' ').map(x => x[0]).join('').slice(0, 2).toUpperCase());

const totalLegalAlertCount = computed(() => vehicles.value.filter(v => computeLegalAlert(v).level !== 'normal').length);
const unreadNotificationsCount = computed(() => notifications.value.filter(n => !n.is_read).length);
const pendingUsersCount = computed(() => usersList.value.filter(u => u.approval_status === 'Pending').length);

const isAdminWorkspacePage = computed(() => {
  const pages = ['photos', 'daily_km', 'vize', 'notifications', 'users', 'vehicles', 'reports', 'audit'];
  return pages.includes(activePage.value) || (activePage.value === 'module' && currentModuleKey.value !== 'fuel');
});

const currentPageTitle = computed(() => {
  const map = {
    dashboard: 'ANA FİLO YÖNETİMİ (RESİMLİ VİTRİN & ENVANTER)',
    specs_52_query: '📋 52 KRİTERLİ ARAÇ TEKNİK BİLGİ SORGU MERKEZİ',
    query_center: '🔎 360° OPERASYON, ARIZA & KAZA SORGU MERKEZİ',
    vehicles: 'ARAÇ YÖNETİMİ (1000+ ENVANTER)',
    daily_km: 'GÜNLÜK İLK & SON DÜZENLEME KM HESAPLAMA',
    vize: 'VİZE, KASKO & SİGORTA ERKEN UYARI MERKEZİ',
    financial: 'FİNANSAL ANALİZ & 5 AKADEMİK GRAFİK',
    notifications: 'BİLDİRİM & RAPOR GÜNCELLEME MERKEZİ',
    users: 'KULLANICI ONAY & YETKİ YÖNETİMİ',
    photos: '📷 ARAÇ RESİMLERİ GALERİSİ (HERKESE AÇIK)',
    reports: 'KURUMSAL EXCEL (.XLSX) RAPOR MERKEZİ',
    audit: 'SİSTEM DENETİM İZİ'
  };
  if (activePage.value === 'module') return MODULES[currentModuleKey.value]?.title || 'Modül';
  return map[activePage.value] || 'MUSKİ Filo ERP';
});

// MERKEZİ API İSTEK YARDIMCISI (401 OTURUM KORUMALI)
const apiFetch = async (path, options = {}) => {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const headers = {
    'Content-Type': 'application/json',
    ...(authToken.value ? { 'Authorization': `Bearer ${authToken.value}` } : {}),
    ...(options.headers || {})
  };
  const response = await fetch(`${API_BASE}${normalizedPath}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && isAuthenticated.value && !normalizedPath.includes('/auth/login')) {
      logout();
      notify('🔒 Oturum süresi doldu, lütfen tekrar giriş yapın.', 'error');
    }
    throw new Error(describeApiError(response.status, data.detail ?? data.message, response.headers.get('Retry-After')));
  }
  return data;
};

const loadAllBackendData = async () => {
  if (!authToken.value) return;
  try {
    const [vData, mData, kmData] = await Promise.all([
      apiFetch('/vehicles'),
      apiFetch('/modules'),
      apiFetch('/daily-km')
    ]);
    vehicles.value = vData;
    dailyKmLogs.value = kmData;
    Object.keys(MODULES).forEach(k => { moduleRecords[k] = mData[k] || []; });

    if (canManageVehicles.value) {
      const [uData, nData] = await Promise.all([
        apiFetch('/users'),
        apiFetch('/notifications')
      ]);
      usersList.value = uData;
      notifications.value = nData;
    }
    if (isAdmin.value) {
      auditLogs.value = await apiFetch('/logs/audit');
    }
  } catch (err) {
    notify(`❌ Veri senkronizasyon hatası: ${err.message}`, 'error');
  }
};

// OTURUM VE NAVİGASYON
const onLoginSuccess = async (res) => {
  authToken.value = res.token;
  Object.assign(currentUser, res.user);
  isAuthenticated.value = true;
  localStorage.setItem('muski_active_session_v7', JSON.stringify({ token: res.token, user: res.user }));
  await loadAllBackendData();
  notify(`✅ Hoş geldiniz, ${currentUser.full_name}`);
};

const logout = () => {
  isAuthenticated.value = false;
  authToken.value = '';
  localStorage.removeItem('muski_active_session_v7');
  mobileMenuOpen.value = false;
};

const navigate = async (page) => {
  activePage.value = page;
  mobileMenuOpen.value = false;
  await loadAllBackendData();
};

const openModule = (key) => {
  currentModuleKey.value = key;
  activePage.value = 'module';
  mobileMenuOpen.value = false;
};

const toggleThemeMode = () => {
  themeMode.value = themeMode.value === 'light-mode' ? 'dark-mode' : 'light-mode';
};

// MODAL TETİKLEYİCİLERİ
const closeModal = (key) => { modals[key] = false; };

const openVehicle52DetailModal = (vehicle) => {
  if (!vehicle) return;
  selected52Vehicle.value = vehicle;
  modals.vehicle52Detail = true;
};

const openVehicle52DetailModalByPlate = (plate) => {
  const pNorm = normalizePlateStr(plate);
  const target = vehicles.value.find(v => normalizePlateStr(v.plate) === pNorm);
  if (target) openVehicle52DetailModal(target);
  else {
    notify(`⚠️ ${plate} ana envanterde bulunamadı, 360° kayıtları açılıyor.`, 'error');
    openPlate360Modal(plate);
  }
};

const openPlate360Modal = (plate) => {
  const pNorm = normalizePlateStr(plate);
  const v = vehicles.value.find(x => normalizePlateStr(x.plate) === pNorm) || null;
  const faults = (moduleRecords.faults || []).filter(x => normalizePlateStr(x['Plaka']) === pNorm);
  const accidents = (moduleRecords.accidents || []).filter(x => normalizePlateStr(x['Plaka']) === pNorm);
  const fuels = (moduleRecords.fuel || []).filter(x => normalizePlateStr(x['Plaka']) === pNorm);
  const dailyKm = dailyKmLogs.value.filter(x => normalizePlateStr(x.plate) === pNorm);

  plate360Data.value = {
    plate,
    vehicle: v,
    faults,
    accidents,
    fuels,
    dailyKm,
    totalFaultCost: faults.reduce((s, r) => s + parseTRNum(r['Toplam Tutar']), 0),
    totalAccidentCost: accidents.reduce((s, r) => s + parseTRNum(r['Hasar Tutarı']), 0),
    totalFuelCost: fuels.reduce((s, r) => s + parseTRNum(r['Toplam Tutar'] ?? r['Toplam']), 0)
  };
  modals.plate360 = true;
};

const openVehicleFormModal = (vehicle = null) => {
  editingVehicle.value = vehicle;
  modals.vehicleForm = true;
};

const openSecureDeleteModal = (vehicle) => {
  deleteTargetVehicle.value = vehicle;
  modals.secureDelete = true;
};

const openUserApprovalModal = (u) => {
  approvalTargetUser.value = u;
  modals.userApproval = true;
};

// DASHBOARD KPI & FİNANSAL EXCEL DIŞA AKTARIM ÖZETİ
const financialOverview = computed(() => {
  const matchDate = (raw) => {
    const d = toIsoDateStr(raw);
    if (!d) return true;
    if (finFilter.year !== 'ALL' && !d.startsWith(finFilter.year)) return false;
    if (finFilter.month !== 'ALL' && d.slice(5, 7) !== finFilter.month) return false;
    return true;
  };

  const faults = (moduleRecords.faults || []).filter(r => matchDate(r['İlk Tarih (Arıza Başlangıç)'] || r['Tarih']));
  const fuels = (moduleRecords.fuel || []).filter(r => matchDate(r['Tarih'] || r['İlk Tarih']));
  const maints = (moduleRecords.maintenance || []).filter(r => matchDate(r['Tarih']));
  const tires = (moduleRecords.tires_battery || []).filter(r => matchDate(r['Tarih']));
  const accidents = (moduleRecords.accidents || []).filter(r => matchDate(r['Tarih']));
  const inspections = (moduleRecords.inspection || []).filter(r => matchDate(r['İlk Tarih (Muayene Giriş)'] || r['Tarih']));

  const faultCost = faults.reduce((s, r) => s + parseTRNum(r['Toplam Tutar']), 0);
  const fuelCost = fuels.reduce((s, r) => s + parseTRNum(r['Toplam Tutar'] ?? r['Toplam']), 0);
  const maintCost = maints.reduce((s, r) => s + parseTRNum(r['Tutar']), 0) + tires.reduce((s, r) => s + parseTRNum(r['Tutar']), 0);
  const accidentCost = accidents.reduce((s, r) => s + parseTRNum(r['Hasar Tutarı']), 0);
  const inspCost = inspections.reduce((s, r) => s + parseTRNum(r['Muayene Ücreti']) + parseTRNum(r['MTV Tutarı']), 0);
  const rentMonthly = vehicles.value.reduce((s, v) => s + parseTRNum(v.monthlyRent), 0);

  const horizon = finFilter.horizonMonths || 12;
  const scaleFactor = (horizon / 3) * 1.15;

  const rawItems = [
    { name: "Araç Kiralama & Sözleşme Giderleri", amount: rentMonthly * 3, projected: rentMonthly * horizon },
    { name: "Arıza & Onarım Tamir Harcamaları", amount: faultCost, projected: Math.round(faultCost * scaleFactor) },
    { name: "Yakıt Tüketim Giderleri", amount: fuelCost, projected: Math.round(fuelCost * scaleFactor) },
    { name: "Periyodik Bakım, Lastik & Akü", amount: maintCost, projected: Math.round(maintCost * scaleFactor) },
    { name: "Kaza & Hasar Onarım Giderleri", amount: accidentCost, projected: Math.round(accidentCost * scaleFactor) },
    { name: "Muayene, Vize & MTV Vergileri", amount: inspCost, projected: Math.round(inspCost * (horizon / 12)) }
  ];

  const totalCurrent = Math.max(1, rawItems.reduce((s, x) => s + x.amount, 0));
  const expenseBreakdown = rawItems.map(x => ({
    ...x,
    percent: Math.min(100, Math.round((x.amount / totalCurrent) * 100))
  })).sort((a, b) => b.amount - a.amount);

  const catMap = {};
  FAULT_CATEGORIES.forEach(c => { catMap[c] = { category: c, count: 0, cost: 0 }; });
  faults.forEach(f => {
    const c = f['Arıza Kategorisi'] || 'Diğer';
    if (!catMap[c]) catMap[c] = { category: c, count: 0, cost: 0 };
    catMap[c].count++;
    catMap[c].cost += parseTRNum(f['Toplam Tutar']);
  });
  const maxCat = Math.max(1, ...Object.values(catMap).map(x => x.cost));
  const faultCategoryStats = Object.values(catMap)
    .filter(x => x.count > 0 || x.cost > 0)
    .map(x => ({ ...x, projectedCost: Math.round(x.cost * scaleFactor), percent: Math.round((x.cost / maxCat) * 100) }))
    .sort((a, b) => b.cost - a.cost);

  return {
    totalFaultAndMaintCost: faultCost + maintCost + accidentCost,
    projectedTotal: expenseBreakdown.reduce((s, x) => s + x.projected, 0),
    expenseBreakdown,
    faultCategoryStats
  };
});

const exportFinancialReportXLSX = () => {
  const ov = financialOverview.value;
  const headers = ["Gider Kalemi / Arıza Kategorisi", "Mevcut Harcama (TL)", `Önümüzdeki ${finFilter.horizonMonths} Ay Tahmini (TL)`, "Oran (%)"];
  const rows = [
    ...ov.expenseBreakdown.map(x => [x.name, x.amount, x.projected, x.percent]),
    ["--- ARIZA KATEGORİ DETAYLARI ---", "", "", ""],
    ...ov.faultCategoryStats.map(f => [`Arıza: ${f.category} (${f.count} Adet)`, f.cost, f.projectedCost, f.percent])
  ];
  downloadRealXLSX(`MUSKI_Finansal_Analiz_ve_Tahmin_${new Date().toISOString().slice(0, 10)}.xlsx`, "Finansal_Analiz", headers, rows);
  notify('📈 Finansal analiz ve tahmin raporu (.xlsx) indirildi.');
};

onMounted(() => {
  if (!window.XLSX) {
    const s = document.createElement('script');
    s.src = 'https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js';
    document.head.appendChild(s);
  }
  const savedSession = localStorage.getItem('muski_active_session_v7');
  if (savedSession) {
    try {
      const parsed = JSON.parse(savedSession);
      if (parsed.token && parsed.user) {
        authToken.value = parsed.token;
        Object.assign(currentUser, parsed.user);
        isAuthenticated.value = true;
        loadAllBackendData();
      }
    } catch {
      // Bir kaynak yüklenemezse diğerleri yüklenmeye devam eder
    }
  }
});
</script>

<style>
@import url('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css');
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, #app {
  width: 100vw !important;
  max-width: 100vw !important;
  min-height: 100vh !important;
  margin: 0 !important;
  padding: 0 !important;
  display: block !important;
  text-align: left !important;
  overflow-x: hidden !important;
}

* { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Inter', 'Segoe UI', sans-serif; }

.light-mode { --bg-page: #eef3f8; --bg-card: #ffffff; --bg-muted: #f8fafc; --text-main: #0f172a; --text-muted: #64748b; --border-col: #cbd5e1; }
.dark-mode { --bg-page: #0b1120; --bg-card: #1e293b; --bg-muted: #0f172a; --text-main: #f8fafc; --text-muted: #94a3b8; --border-col: #334155; }

.palette-navy { --brand-dark: #102a43; --brand-main: #17365d; --brand-accent: #2f75b5; }
.palette-emerald { --brand-dark: #064e3b; --brand-main: #0f6b78; --brand-accent: #10b981; }
.palette-royal { --brand-dark: #1e1b4b; --brand-main: #1e3a8a; --brand-accent: #2563eb; }
.palette-slate { --brand-dark: #18181b; --brand-main: #27272a; --brand-accent: #d97706; }

.muski-erp-root { background: var(--bg-page); color: var(--text-main); width: 100vw; min-height: 100vh; }

/* GİRİŞ & KAYIT BAŞVURU */
.login-screen { width: 100%; min-height: 100vh; background: linear-gradient(135deg, var(--brand-dark), var(--brand-main)); display: flex; align-items: center; justify-content: center; padding: 20px; }
.login-card { background: var(--bg-card); width: 100%; max-width: 560px; border-radius: 16px; padding: 30px; box-shadow: 0 25px 50px rgba(0,0,0,0.45); }
.login-brand { display: flex; align-items: center; gap: 15px; margin-bottom: 18px; border-bottom: 1px solid var(--border-col); padding-bottom: 14px; }
.brand-logo { width: 50px; height: 50px; border-radius: 12px; background: var(--brand-main); color: white; display: flex; align-items: center; justify-content: center; font-size: 1.5rem; }
.login-brand h1 { font-size: 1.3rem; color: var(--text-main); }
.login-brand h1 span { color: var(--brand-accent); }
.login-intro { font-size: .92rem; line-height: 1.55; color: var(--text-muted); margin: 0 0 16px; }
.login-footer { margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--border-col); font-size: .8rem; color: var(--text-muted); text-align: center; }
.login-footer a { color: var(--brand-accent); }
.login-brand p { font-size: 0.78rem; color: var(--text-muted); }

.auth-mode-tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 18px; }
.auth-mode-tabs button { padding: 10px; border-radius: 8px; border: 1px solid var(--border-col); background: var(--bg-muted); color: var(--text-muted); font-weight: 700; cursor: pointer; }
.auth-mode-tabs button.active { background: var(--brand-accent); color: white; border-color: var(--brand-accent); }
.login-error { color: #ef4444; font-size: 0.84rem; font-weight: 700; margin-top: 10px; }
.reg-success { color: #10b981; font-size: 0.86rem; font-weight: 700; margin-top: 10px; }

/* SIDEBAR & RESİMLİ FİLO VİTRİNİ */
.app-shell { display: flex; width: 100%; height: 100vh; overflow: hidden; }
.sidebar { width: 270px; background: var(--brand-dark); color: white; display: flex; flex-direction: column; flex-shrink: 0; z-index: 120; transition: width 0.22s ease, transform 0.25s ease; }
.sidebar.collapsed { width: 72px; }
.sidebar-brand { background: var(--brand-main); padding: 14px; display: flex; align-items: center; gap: 10px; border-bottom: 1px solid rgba(255,255,255,0.1); }
.brand-icon { width: 38px; height: 38px; border-radius: 8px; background: var(--brand-accent); display: flex; align-items: center; justify-content: center; font-size: 1.15rem; flex-shrink: 0; }
.brand-text h2 { font-size: 1rem; font-weight: 800; white-space: nowrap; }
.brand-text span { font-size: 0.68rem; opacity: 0.8; white-space: nowrap; }
.collapse-toggle-btn { margin-left: auto; background: rgba(255,255,255,0.12); border: none; color: white; width: 28px; height: 28px; border-radius: 6px; cursor: pointer; }
.mobile-close-btn { display: none; margin-left: auto; background: none; border: none; color: white; font-size: 1.2rem; cursor: pointer; }

.sidebar-nav { flex: 1; overflow-y: auto; padding: 10px 8px; display: flex; flex-direction: column; gap: 3px; }
.nav-category { font-size: 0.66rem; font-weight: 700; color: rgba(255,255,255,0.5); padding: 6px 10px 4px; letter-spacing: 0.8px; }
.nav-item { background: rgba(255,255,255,0.05); color: rgba(255,255,255,0.9); border: none; border-radius: 6px; padding: 8px 11px; text-align: left; font-size: 0.8rem; font-weight: 600; display: flex; align-items: center; gap: 10px; cursor: pointer; transition: 0.15s; white-space: nowrap; }
.sidebar.collapsed .nav-item { justify-content: center; padding: 11px 6px; }
.nav-item:hover, .nav-item.active { background: var(--brand-accent); color: white; }
.nav-emoji { width: 20px; text-align: center; font-size: 1rem; flex-shrink: 0; }
.nav-badge { margin-left: auto; background: rgba(255,255,255,0.2); padding: 2px 7px; border-radius: 10px; font-size: 0.66rem; }
.nav-badge.danger { background: #ef4444; color: white; }

.sidebar-photo-showcase { margin: 8px 4px 4px; padding: 8px; background: rgba(0,0,0,0.28); border-radius: 8px; border: 1px solid rgba(255,255,255,0.1); }
.sps-head { display: flex; justify-content: space-between; align-items: center; font-size: 0.66rem; font-weight: 800; color: #93c5fd; margin-bottom: 6px; }
.sps-head button { background: none; border: none; color: #38bdf8; font-size: 0.68rem; font-weight: 700; cursor: pointer; text-decoration: underline; }
.sps-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.sps-item { background: rgba(255,255,255,0.06); border-radius: 6px; overflow: hidden; cursor: pointer; text-align: center; border: 1px solid rgba(255,255,255,0.12); transition: 0.15s; }
.sps-item:hover { border-color: #38bdf8; transform: translateY(-1px); }
.sps-item img { width: 100%; height: 48px; object-fit: cover; display: block; }
.sps-item span { display: block; font-size: 0.66rem; font-family: monospace; font-weight: 800; padding: 3px 2px; color: #fff; }

.sidebar-user { padding: 12px; background: rgba(0,0,0,0.28); display: flex; align-items: center; gap: 10px; border-top: 1px solid rgba(255,255,255,0.08); }
.user-avatar { width: 36px; height: 36px; border-radius: 50%; background: var(--brand-accent); display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 0.78rem; color: white; flex-shrink: 0; }
.user-avatar.admin { background: #dc2626; } .user-avatar.yetkili { background: #2563eb; } .user-avatar.personel { background: #059669; }
.user-meta { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.user-meta strong { font-size: 0.8rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.role-badge { font-size: 0.66rem; color: #93c5fd; }

/* TOPBAR */
.main-area { flex: 1; display: flex; flex-direction: column; overflow: hidden; width: 100%; }
.topbar { height: 60px; background: var(--brand-main); color: white; padding: 0 20px; display: flex; align-items: center; justify-content: space-between; flex-shrink: 0; }
.topbar-left { display: flex; align-items: center; gap: 12px; }
.hamburger-btn { display: none; background: rgba(255,255,255,0.15); border: none; color: white; width: 36px; height: 36px; border-radius: 8px; cursor: pointer; }
.topbar-title { font-size: 1.05rem; font-weight: 800; }
.topbar-controls { display: flex; align-items: center; gap: 8px; }
.top-notif-badge { background: #ef4444; color: white; padding: 1px 7px; border-radius: 10px; font-size: 0.72rem; font-weight: 800; }

.account-pill { padding: 5px 12px; border-radius: 20px; font-size: 0.74rem; font-weight: 700; display: flex; align-items: center; gap: 6px; background: rgba(255,255,255,0.15); }
.ctrl-btn-text { background: rgba(255,255,255,0.14); color: white; border: 1px solid rgba(255,255,255,0.25); padding: 6px 10px; border-radius: 8px; font-size: 0.74rem; font-weight: 700; cursor: pointer; display: flex; align-items: center; gap: 6px; }
.ctrl-btn-text:hover { background: var(--brand-accent); }
.palette-picker { display: flex; gap: 6px; background: rgba(0,0,0,0.25); padding: 5px 8px; border-radius: 20px; }
.p-dot { width: 16px; height: 16px; border-radius: 50%; cursor: pointer; border: 2px solid transparent; }
.p-dot.active { border-color: white; transform: scale(1.15); }
.p-dot.navy { background: #2f75b5; } .p-dot.emerald { background: #10b981; } .p-dot.royal { background: #3b82f6; } .p-dot.slate { background: #f59e0b; }
.ctrl-btn { background: rgba(255,255,255,0.15); color: white; border: none; width: 34px; height: 34px; border-radius: 8px; cursor: pointer; }
.logout-top { background: rgba(239, 68, 68, 0.35); }

/* DASHBOARD RESİMLİ VİTRİN */
.dashboard-photo-strip { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 10px; padding: 14px; margin-bottom: 14px; }
.dps-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; flex-wrap: wrap; gap: 8px; }
.dps-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; }
.dps-card { background: var(--bg-muted); border: 1px solid var(--border-col); border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; transition: 0.2s; }
.dps-card:hover { transform: translateY(-2px); border-color: var(--brand-accent); }
.dps-img-wrap { height: 125px; position: relative; cursor: pointer; background: #0f172a; }
.dps-img-wrap img { width: 100%; height: 100%; object-fit: cover; }
.dps-body { padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.dps-model { font-size: 0.82rem; font-weight: 700; }
.dps-specs { display: flex; flex-wrap: wrap; gap: 6px; font-size: 0.72rem; color: var(--text-muted); }
.dps-actions { display: flex; gap: 6px; width: 100%; margin-top: 4px; }
.dps-actions button { flex: 1; justify-content: center; }

/* İÇERİK, KPI & GRAFİK KARTLARI */
.content-body { flex: 1; overflow-y: auto; padding: 16px 20px; width: 100%; }
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 14px; }
.kpi-card { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 8px; overflow: hidden; text-align: center; cursor: pointer; transition: 0.15s; }
.kpi-card:hover { transform: translateY(-2px); }
.kpi-head { padding: 7px; color: white; font-size: 0.75rem; font-weight: 800; }
.kpi-blue .kpi-head { background: #2f75b5; } .kpi-green .kpi-head { background: #548235; } .kpi-teal .kpi-head { background: #0f6b78; }
.kpi-amber .kpi-head { background: #bf9000; } .kpi-red .kpi-head { background: #c00000; } .kpi-purple .kpi-head { background: #17365d; }
.kpi-val { font-size: 1.55rem; font-weight: 800; padding: 10px 6px 2px; color: var(--text-main); }
.kpi-sub { font-size: 0.71rem; color: var(--text-muted); padding-bottom: 8px; }

.charts-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 12px; }
.chart-card { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 10px; padding: 18px; }
.chart-card h3 { font-size: 0.95rem; margin-bottom: 10px; }

.tick-btn { border: none; padding: 6px 12px; border-radius: 6px; font-weight: 800; font-size: 0.78rem; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.tick-btn.unread { background: rgba(239, 68, 68, 0.2); color: #f87171; border: 1px solid #ef4444; }
.tick-btn.read { background: rgba(16, 185, 129, 0.2); color: #10b981; border: 1px solid #10b981; }
.row-unread { background: rgba(239, 68, 68, 0.06); }

.vize-badge { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 5px; font-weight: 800; font-size: 0.73rem; }
.vize-badge.normal { background: rgba(16, 185, 129, 0.18); color: #10b981; }
.vize-badge.warning { background: rgba(245, 158, 11, 0.22); color: #f59e0b; }
.vize-badge.danger { background: rgba(239, 68, 68, 0.25); color: #f87171; }
.vize-quick-update { display: flex; align-items: center; gap: 6px; }
.date-mini { padding: 4px 6px; border-radius: 5px; border: 1px solid var(--border-col); background: var(--bg-muted); color: var(--text-main); font-size: 0.78rem; }

.alert-banner { background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.35); border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.alert-title { color: #f87171; font-size: 0.85rem; display: flex; align-items: center; gap: 8px; }
.alert-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.alert-chip { background: var(--bg-card); border: 1px solid var(--border-col); padding: 4px 10px; border-radius: 6px; font-size: 0.75rem; cursor: pointer; }
.alert-chip.danger { border-color: #ef4444; color: #f87171; }
.alert-chip.warning { border-color: #f59e0b; color: #fbbf24; }

/* ARAÇ ÇUBUĞU VE TABLOLAR */
.toolbar-card { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 8px; padding: 12px 14px; margin-bottom: 12px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between; }
.search-box { flex: 1; min-width: 240px; position: relative; display: flex; align-items: center; }
.search-box i { position: absolute; left: 12px; color: var(--text-muted); }
.search-box input { width: 100%; padding: 9px 32px 9px 36px; border: 1px solid var(--border-col); border-radius: 6px; background: var(--bg-muted); color: var(--text-main); font-size: 0.86rem; }
.clear-btn { position: absolute; right: 10px; background: none; border: none; color: var(--text-muted); cursor: pointer; }
.filter-group, .action-buttons, .pagination-btns { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.ctrl-select { padding: 8px 10px; border: 1px solid var(--border-col); border-radius: 6px; background: var(--bg-card); color: var(--text-main); font-size: 0.82rem; font-weight: 600; }

.table-card { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 8px; overflow: hidden; width: 100%; }
.table-scroll { overflow-x: auto; max-height: calc(100vh - 300px); width: 100%; }
.muski-table { width: 100%; border-collapse: collapse; font-size: 0.81rem; white-space: nowrap; }
.muski-table th { position: sticky; top: 0; background: var(--brand-main); color: white; padding: 10px 12px; text-align: left; font-weight: 700; z-index: 2; }
.muski-table td { padding: 8px 12px; border-bottom: 1px solid var(--border-col); vertical-align: middle; }
.muski-table tbody tr:hover { background: rgba(47, 117, 181, 0.1); cursor: pointer; }
.table-footer { padding: 10px 14px; background: var(--bg-muted); display: flex; justify-content: space-between; align-items: center; font-size: 0.8rem; }

.table-thumb { width: 52px; height: 36px; object-fit: cover; border-radius: 5px; border: 1px solid var(--border-col); cursor: pointer; }
.plate-badge { background: #f8fafc; color: #0f172a; border: 2px solid #1e293b; border-left: 7px solid #2563eb; padding: 3px 8px; border-radius: 4px; font-family: monospace; font-size: 0.86rem; cursor: pointer; display: inline-block; transition: 0.15s; }
.plate-badge:hover { transform: scale(1.04); box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35); }
.block-sub { display: block; font-size: 0.71rem; color: var(--text-muted); }
.pill { padding: 3px 8px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; }
.pill-official { background: #dcfce7; color: #166534; }
.pill-rent { background: #e0f2fe; color: #075985; }
.pill-danger { background: #fee2e2; color: #991b1b; }

.status-dot { font-weight: 700; font-size: 0.75rem; padding: 3px 8px; border-radius: 12px; }
.st-active { background: #dcfce7; color: #15803d; }
.st-service { background: #fef3c7; color: #b45309; }
.st-danger { background: #fee2e2; color: #b91c1c; }
.st-passive { background: #e2e8f0; color: #475569; }

.warn-badge { padding: 4px 8px; border-radius: 4px; font-weight: 800; font-size: 0.72rem; }
.warn-badge.normal { background: #dcfce7; color: #166534; }
.warn-badge.warning { background: #fef08a; color: #854d0e; }
.warn-badge.danger { background: #ef4444; color: white; }

.row-actions { display: flex; gap: 5px; align-items: center; }
.act-btn { border: none; width: 28px; height: 28px; border-radius: 5px; cursor: pointer; color: white; font-size: 0.78rem; }
.act-btn.view { background: #2f75b5; } .act-btn.edit { background: #bf9000; } .act-btn.passive { background: #c00000; }

/* BUTONLAR */
.btn-primary { background: var(--brand-accent); color: white; border: none; padding: 9px 14px; border-radius: 6px; font-weight: 700; font-size: 0.82rem; cursor: pointer; }
.btn-success { background: #548235; color: white; border: none; padding: 9px 14px; border-radius: 6px; font-weight: 700; font-size: 0.82rem; cursor: pointer; }
.btn-teal { background: #0f6b78; color: white; border: none; padding: 9px 14px; border-radius: 6px; font-weight: 700; font-size: 0.82rem; cursor: pointer; }
.btn-amber { background: #bf9000; color: white; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 700; cursor: pointer; }
.btn-danger { background: #dc2626; color: white; border: none; padding: 9px 16px; border-radius: 6px; font-weight: 800; font-size: 0.82rem; cursor: pointer; }
.btn-danger:disabled, .btn-primary:disabled { background: #64748b; opacity: 0.5; cursor: not-allowed; }
.btn-outline { background: var(--bg-card); color: var(--text-main); border: 1px solid var(--border-col); padding: 8px 14px; border-radius: 6px; font-weight: 600; font-size: 0.82rem; cursor: pointer; }
.btn-sm { padding: 5px 10px; font-size: 0.75rem; }
.btn-xs { padding: 4px 8px; font-size: 0.72rem; border-radius: 5px; font-weight: 700; display: inline-flex; align-items: center; gap: 4px; }
.w-full { width: 100%; } .mt-2 { margin-top: 8px; } .mt-3 { margin-top: 14px; } .mb-2 { margin-bottom: 8px; } .mb-3 { margin-bottom: 14px; }
.text-muted { color: var(--text-muted); } .text-danger { color: #ef4444; } .text-primary { color: var(--brand-accent); }

/* 52 BİLGİ KARTI & MODALLAR */
.detail-top-strip { display: flex; gap: 16px; align-items: center; margin-bottom: 16px; padding: 12px; background: var(--bg-muted); border-radius: 10px; border: 1px solid var(--border-col); flex-wrap: wrap; }
.detail-hero-photo { width: 210px; height: 130px; object-fit: cover; border-radius: 8px; border: 2px solid var(--brand-accent); }
.detail-quick-stats { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; flex: 1; min-width: 260px; }
.dq-item { background: var(--bg-card); padding: 10px 12px; border-radius: 8px; border: 1px solid var(--border-col); display: flex; flex-direction: column; gap: 3px; }
.dq-item span { font-size: 0.72rem; color: var(--text-muted); font-weight: 700; }
.spec-group-title { font-size: 0.9rem; color: var(--brand-accent); border-bottom: 2px solid var(--border-col); padding-bottom: 5px; }
.detail-grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.detail-cell { background: var(--bg-muted); border: 1px solid var(--border-col); padding: 8px 11px; border-radius: 6px; display: flex; flex-direction: column; }
.d-label { font-size: 0.71rem; color: var(--text-muted); font-weight: 700; }
.d-val { font-size: 0.86rem; margin-top: 2px; color: var(--text-main); }

.photo-uploader-box { display: flex; align-items: center; gap: 16px; padding: 14px; border: 1px dashed var(--border-col); border-radius: 8px; background: var(--bg-muted); }
.preview-img { width: 120px; height: 80px; object-fit: cover; border-radius: 6px; }

.modal-backdrop { position: fixed; inset: 0; background: rgba(15, 23, 42, 0.68); z-index: 200; display: flex; align-items: center; justify-content: center; padding: 16px; backdrop-filter: blur(3px); }
.modal-window { background: var(--bg-card); width: 100%; max-width: 820px; max-height: 92vh; border-radius: 12px; display: flex; flex-direction: column; overflow: hidden; }
.modal-xl { max-width: 1180px; }
.modal-sm { max-width: 530px !important; }
.modal-header { background: var(--brand-main); color: white; padding: 14px 20px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
.danger-header { background: #991b1b !important; }
.modal-tabs { display: flex; background: var(--bg-muted); border-bottom: 1px solid var(--border-col); overflow-x: auto; }
.tab-btn { padding: 11px 16px; border: none; background: transparent; color: var(--text-muted); font-weight: 700; font-size: 0.82rem; cursor: pointer; border-bottom: 3px solid transparent; }
.tab-btn.active { color: var(--brand-accent); border-bottom-color: var(--brand-accent); background: var(--bg-card); }
.modal-body { padding: 18px; overflow-y: auto; flex: 1; }
.modal-footer { padding: 12px 20px; background: var(--bg-muted); border-top: 1px solid var(--border-col); display: flex; justify-content: flex-end; gap: 10px; }

.form-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.form-grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.form-grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.form-group { display: flex; flex-direction: column; gap: 4px; }
.form-group label { font-size: 0.75rem; font-weight: 700; color: var(--text-muted); }
.form-group input, .form-group select { padding: 8px 10px; border: 1px solid var(--border-col); border-radius: 6px; background: var(--bg-card); color: var(--text-main); font-size: 0.85rem; }

.delete-warning-box { background: rgba(239, 68, 68, 0.12); border: 1px solid rgba(239, 68, 68, 0.4); padding: 14px; border-radius: 8px; font-size: 0.86rem; line-height: 1.5; }
.plate-highlight { background: #ffffff; color: #0f172a; padding: 2px 8px; border-radius: 4px; font-family: monospace; font-size: 0.92rem; border: 1px solid #ef4444; }
.plate-confirm-input { font-family: monospace !important; font-size: 1.05rem !important; font-weight: 800 !important; text-align: center; border: 2px solid #ef4444 !important; }
.badge-plate-lg { background: white; color: #0f172a; padding: 4px 10px; border-radius: 6px; font-family: monospace; font-weight: 800; font-size: 1.1rem; border-left: 7px solid #2563eb; }
.header-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.icon-btn { background: none; border: none; color: white; font-size: 1.1rem; cursor: pointer; }

.photo-upload-bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.photo-grid, .reports-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px; }
.photo-card, .report-box { background: var(--bg-card); border: 1px solid var(--border-col); border-radius: 10px; overflow: hidden; padding: 14px; display: flex; flex-direction: column; gap: 8px; }
.report-box.master { border: 2px solid var(--brand-accent); }
.r-icon { font-size: 1.9rem; }
.photo-frame { height: 145px; background: var(--bg-muted); position: relative; display: flex; align-items: center; justify-content: center; border-radius: 8px; overflow: hidden; cursor: pointer; }
.photo-frame img { width: 100%; height: 100%; object-fit: cover; }
.photo-status { position: absolute; top: 8px; right: 8px; padding: 3px 8px; border-radius: 10px; font-size: 0.7rem; font-weight: 700; }
.photo-meta { text-align: center; display: flex; flex-direction: column; align-items: center; }

.toast-stack { position: fixed; bottom: 22px; left: 24px; z-index: 300; display: flex; flex-direction: column; gap: 8px; }
.toast-item { background: #0f172a; color: white; padding: 11px 16px; border-radius: 8px; font-size: 0.83rem; font-weight: 600; border-left: 5px solid #10b981; box-shadow: 0 10px 20px rgba(0,0,0,0.25); }
.toast-item.error { border-left-color: #ef4444; }
.empty-row { text-align: center; padding: 24px !important; color: var(--text-muted); }
.font-mono { font-family: monospace; } .font-bold { font-weight: 700; }

.mobile-backdrop { position: fixed; inset: 0; background: rgba(0,0,0,0.55); z-index: 110; }
@media (max-width: 960px) {
  .sidebar { position: fixed; top: 0; left: 0; bottom: 0; transform: translateX(-100%); width: 270px !important; }
  .sidebar.open { transform: translateX(0); }
  .mobile-close-btn, .hamburger-btn { display: inline-flex; align-items: center; justify-content: center; }
  .charts-grid-2, .form-grid-2, .form-grid-3, .form-grid-4, .detail-grid-3 { grid-template-columns: 1fr; }
}
</style>