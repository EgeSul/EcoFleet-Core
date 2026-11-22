<template>
  <header class="topbar">
    <div class="topbar-left">
      <button class="ctrl-btn" @click="$emit('toggle-collapse')" title="Sol Menüyü Aç / Kapat">
        <i class="fas fa-bars"></i>
      </button>
      <button class="hamburger-btn" @click="$emit('open-mobile')">
        <i class="fas fa-bars"></i>
      </button>
      <h1 class="topbar-title">{{ currentPageTitle }}</h1>
    </div>

    <div class="topbar-controls">
      <button class="ctrl-btn-text" @click="$emit('navigate', 'specs_52_query')" title="52 Teknik Bilgi Sorgu Ekranı">
        📋 <span class="hide-sm">52 Bilgi Sorgu</span>
      </button>
      <button class="ctrl-btn-text" @click="$emit('navigate', 'query_center')" title="360° Arıza/Kaza/Yakıt Sorgu Ekranı">
        🔎 <span class="hide-sm">360° Sorgu</span>
      </button>

      <button v-if="canManageVehicles" class="ctrl-btn-text" @click="$emit('navigate', 'notifications')" title="Personel Değişiklik ve Rapor Bildirimleri">
        <i class="fas fa-bell"></i>
        <span class="hide-sm">Bildirimler</span>
        <span v-if="unreadNotificationsCount > 0" class="top-notif-badge">{{ unreadNotificationsCount }}</span>
      </button>

      <div class="account-pill" :class="currentUser.role">
        <i class="fas fa-user-check"></i>
        <span>{{ currentUser.full_name }} ({{ currentUser.role.toUpperCase() }})</span>
      </div>

      <div class="palette-picker" title="Kurumsal Renk Teması">
        <span class="p-dot navy" :class="{ active: colorPalette === 'navy' }" @click="$emit('set-palette', 'navy')"></span>
        <span class="p-dot emerald" :class="{ active: colorPalette === 'emerald' }" @click="$emit('set-palette', 'emerald')"></span>
        <span class="p-dot royal" :class="{ active: colorPalette === 'royal' }" @click="$emit('set-palette', 'royal')"></span>
        <span class="p-dot slate" :class="{ active: colorPalette === 'slate' }" @click="$emit('set-palette', 'slate')"></span>
      </div>

      <button class="ctrl-btn" @click="$emit('toggle-theme')" title="Gece / Gündüz Modu">
        <i :class="themeMode === 'light-mode' ? 'fas fa-moon' : 'fas fa-sun'"></i>
      </button>

      <button class="ctrl-btn logout-top" @click="$emit('logout')" title="Oturumu Kapat">
        <i class="fas fa-power-off"></i>
      </button>
    </div>
  </header>
</template>

<script setup>
defineProps({
  currentPageTitle: { type: String, default: 'MUSKİ Filo ERP' },
  canManageVehicles: { type: Boolean, default: false },
  unreadNotificationsCount: { type: Number, default: 0 },
  currentUser: { type: Object, required: true },
  colorPalette: { type: String, default: 'navy' },
  themeMode: { type: String, default: 'dark-mode' }
});

defineEmits(['toggle-collapse', 'open-mobile', 'navigate', 'set-palette', 'toggle-theme', 'logout']);
</script>