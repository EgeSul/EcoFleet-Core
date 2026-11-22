<template>
  <aside :class="['sidebar', { 'open': mobileMenuOpen, 'collapsed': sidebarCollapsed }]">
    <div class="sidebar-brand">
      <div class="brand-icon" @click="$emit('toggle-collapse')" title="Menüyü Aç / Kapat" style="cursor:pointer;">
        <i class="fas fa-truck-moving"></i>
      </div>
      <div class="brand-text" v-if="!sidebarCollapsed">
        <h2>MUSKİ FİLO</h2>
        <span>1000+ Araç Kurumsal ERP</span>
      </div>
      <button class="collapse-toggle-btn" @click="$emit('toggle-collapse')" :title="sidebarCollapsed ? 'Menüyü Genişlet' : 'Menüyü Daralt'">
        <i :class="sidebarCollapsed ? 'fas fa-angle-double-right' : 'fas fa-angle-double-left'"></i>
      </button>
      <button class="mobile-close-btn" @click="$emit('close-mobile')"><i class="fas fa-times"></i></button>
    </div>

    <nav class="sidebar-nav">
      <div class="nav-category" v-if="!sidebarCollapsed">ANA KOMUTA MERKEZİ (HERKES GÖRÜR)</div>
      <button :class="['nav-item', activePage === 'dashboard' ? 'active' : '']" @click="$emit('navigate', 'dashboard')" title="Ana Filo Özeti">
        <span class="nav-emoji">📊</span> <span v-if="!sidebarCollapsed">ANA FİLO ÖZETİ</span>
      </button>
      <button :class="['nav-item', activePage === 'photos' ? 'active' : '']" @click="$emit('navigate', 'photos')" title="Araç Resimleri ve Görsel Filo (Herkese Açık)">
        <span class="nav-emoji">📷</span> <span v-if="!sidebarCollapsed">ARAÇ RESİMLERİ (GÖRSEL)</span>
        <span v-if="!sidebarCollapsed" class="nav-badge">{{ vehicles.length }}</span>
      </button>
      <button :class="['nav-item', activePage === 'specs_52_query' ? 'active' : '']" @click="$emit('navigate', 'specs_52_query')" title="52 Bilgi (Motor, Lastik, Şasi vb.) Teknik Sorgu">
        <span class="nav-emoji">📋</span> <span v-if="!sidebarCollapsed">52 BİLGİ TEKNİK SORGU</span>
        <span v-if="!sidebarCollapsed" class="nav-badge">52 Kriter</span>
      </button>
      <button :class="['nav-item', activePage === 'query_center' ? 'active' : '']" @click="$emit('navigate', 'query_center')" title="360° Operasyon, Arıza, Kaza ve Yakıt Sorgu Merkezi">
        <span class="nav-emoji">🔎</span> <span v-if="!sidebarCollapsed">360° OPERASYON SORGU</span>
        <span v-if="!sidebarCollapsed" class="nav-badge">360°</span>
      </button>
      <button :class="['nav-item', activePage === 'vehicles' ? 'active' : '']" @click="$emit('navigate', 'vehicles')" title="Araç Envanteri">
        <span class="nav-emoji">🚗</span> <span v-if="!sidebarCollapsed">ARAÇ YÖNETİMİ</span>
      </button>
      <button :class="['nav-item', activePage === 'daily_km' ? 'active' : '']" @click="$emit('navigate', 'daily_km')" title="Günlük İlk/Son KM Hesaplama">
        <span class="nav-emoji">🛣️</span> <span v-if="!sidebarCollapsed">GÜNLÜK KM HAREKETLERİ</span>
      </button>
      <button :class="['nav-item', activePage === 'vize' ? 'active' : '']" @click="$emit('navigate', 'vize')" title="Vize, Kasko & Sigorta Uyarıları">
        <span class="nav-emoji">🗓️</span> <span v-if="!sidebarCollapsed">VİZE, KASKO & SİGORTA</span>
        <span v-if="totalLegalAlertCount > 0 && !sidebarCollapsed" class="nav-badge danger">{{ totalLegalAlertCount }}</span>
      </button>
      <button :class="['nav-item', activePage === 'financial' ? 'active' : '']" @click="$emit('navigate', 'financial')" title="Finansal Analiz & 1-2 Yıllık Tahmin">
        <span class="nav-emoji">📈</span> <span v-if="!sidebarCollapsed">FİNANSAL ANALİZ & TAHMİN</span>
      </button>

      <!-- SIDEBAR İÇİNDE HERKESİN GÖRECEĞİ RESİMLİ ARAÇ VİTRİNİ -->
      <div class="sidebar-photo-showcase" v-if="!sidebarCollapsed && vehicles.length > 0">
        <div class="sps-head">
          <span>📷 GÖRSEL FİLO VİTRİNİ</span>
          <button @click="$emit('navigate', 'photos')">Tümü ({{ vehicles.length }})</button>
        </div>
        <div class="sps-grid">
          <div
            class="sps-item"
            v-for="sv in vehicles.slice(0, 4)"
            :key="sv.id"
            @click="$emit('open-vehicle-52', sv)"
            :title="`${sv.plate} - 52 Detaylı Bilgi Kartını Aç`"
          >
            <img :src="getVehicleImageSrc(sv)" :alt="sv.plate" />
            <span>{{ sv.plate }}</span>
          </div>
        </div>
      </div>

      <div class="nav-category mt-3" v-if="!sidebarCollapsed">SAHA & ARIZA MODÜLLERİ</div>
      <button
        v-for="(mod, key) in MODULES"
        :key="key"
        :class="['nav-item', activePage === 'module' && currentModuleKey === key ? 'active' : '']"
        @click="$emit('open-module', key)"
        :title="mod.title"
      >
        <span class="nav-emoji">{{ mod.icon }}</span>
        <span v-if="!sidebarCollapsed">{{ mod.title }}</span>
        <span class="nav-badge" v-if="!sidebarCollapsed && moduleRecords[key]?.length">{{ moduleRecords[key].length }}</span>
      </button>

      <div class="nav-category mt-3" v-if="!sidebarCollapsed">YÖNETİM, BİLDİRİM & EXCEL</div>
      <button v-if="canManageVehicles" :class="['nav-item', activePage === 'notifications' ? 'active' : '']" @click="$emit('navigate', 'notifications')" title="Rapor Güncellemeleri (Okundu/Okunmadı)">
        <span class="nav-emoji">🔔</span> <span v-if="!sidebarCollapsed">BİLDİRİMLER (OKUNDU/TİK)</span>
        <span v-if="unreadNotificationsCount > 0 && !sidebarCollapsed" class="nav-badge danger">{{ unreadNotificationsCount }}</span>
      </button>
      <button v-if="canManageVehicles" :class="['nav-item', activePage === 'users' ? 'active' : '']" @click="$emit('navigate', 'users')" title="Kullanıcı Onay & Yetki Yönetimi">
        <span class="nav-emoji">👥</span> <span v-if="!sidebarCollapsed">KULLANICI & ONAY ({{ pendingUsersCount }})</span>
      </button>
      <button :class="['nav-item', activePage === 'reports' ? 'active' : '']" @click="$emit('navigate', 'reports')" title="Excel (.xlsx) Rapor Merkezi">
        <span class="nav-emoji">📤</span> <span v-if="!sidebarCollapsed">TÜM RAPORLAR (.XLSX)</span>
      </button>
      <button v-if="isAdmin" :class="['nav-item', activePage === 'audit' ? 'active' : '']" @click="$emit('navigate', 'audit')" title="Sistem Denetim İzi">
        <span class="nav-emoji">🛡️</span> <span v-if="!sidebarCollapsed">DENETİM İZİ (AUDIT)</span>
      </button>
    </nav>

    <div class="sidebar-user">
      <div :class="['user-avatar', currentUser.role]">{{ userInitials }}</div>
      <div class="user-meta" v-if="!sidebarCollapsed">
        <strong>{{ currentUser.full_name }}</strong>
        <span class="role-badge">{{ currentUser.unit }} • {{ currentUser.role.toUpperCase() }}</span>
      </div>
      <button class="icon-btn" title="Güvenli Çıkış" @click="$emit('logout')">
        <i class="fas fa-sign-out-alt"></i>
      </button>
    </div>
  </aside>
</template>

<script setup>
import { MODULES, getVehicleImageSrc } from '../utils/fleetConfig.js';

defineProps({
  activePage: { type: String, required: true },
  currentModuleKey: { type: String, required: true },
  sidebarCollapsed: { type: Boolean, default: false },
  mobileMenuOpen: { type: Boolean, default: false },
  vehicles: { type: Array, default: () => [] },
  moduleRecords: { type: Object, required: true },
  totalLegalAlertCount: { type: Number, default: 0 },
  unreadNotificationsCount: { type: Number, default: 0 },
  pendingUsersCount: { type: Number, default: 0 },
  canManageVehicles: { type: Boolean, default: false },
  isAdmin: { type: Boolean, default: false },
  currentUser: { type: Object, required: true },
  userInitials: { type: String, default: 'U' }
});

defineEmits(['toggle-collapse', 'close-mobile', 'navigate', 'open-module', 'open-vehicle-52', 'logout']);
</script>