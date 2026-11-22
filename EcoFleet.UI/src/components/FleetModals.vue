<template>
  <div class="fleet-modals-root">

    <!-- ========================================================================= -->
    <!-- MODAL 1: 📋 52 DETAYLI ARAÇ TEKNİK & KURUMSAL BİLGİ FİŞİ                  -->
    <!-- ========================================================================= -->
    <div class="modal-backdrop" v-if="modals.vehicle52Detail && selected52Vehicle" @click.self="$emit('close', 'vehicle52Detail')">
      <div class="modal-window modal-xl fade-in-up">
        <div class="modal-header">
          <div>
            <span class="badge-plate-lg">{{ selected52Vehicle.plate }}</span>
            <h2 style="display:inline-block; margin-left:12px;">
              📋 52 Detaylı Araç Teknik & Kurumsal Bilgi Fişi ({{ selected52Vehicle.brand }} {{ selected52Vehicle.model }})
            </h2>
          </div>
          <div class="header-actions">
            <button class="btn-teal btn-sm" @click="$emit('close', 'vehicle52Detail'); $emit('open-plate-360', selected52Vehicle.plate)">
              🔎 Bu Aracın 360° Arıza/Kaza/KM Geçmişini Aç
            </button>
            <button class="btn-amber btn-sm" v-if="canManageVehicles || isUserResponsible(selected52Vehicle)" @click="$emit('close', 'vehicle52Detail'); $emit('open-vehicle-form', selected52Vehicle)">
              ✏ Bilgileri Düzenle
            </button>
            <button class="btn-success btn-sm" @click="exportSingleVehicle52XLSX(selected52Vehicle)">
              📥 52 Bilgiyi (.xlsx) İndir
            </button>
            <button class="icon-btn" @click="$emit('close', 'vehicle52Detail')"><i class="fas fa-times"></i></button>
          </div>
        </div>

        <div class="modal-body">
          <div class="detail-top-strip">
            <img :src="getVehicleImageSrc(selected52Vehicle)" class="detail-hero-photo" />
            <div class="detail-quick-stats">
              <div class="dq-item"><span>⚙️ Motor Hacmi & Gücü</span><strong>{{ getSpecVal(selected52Vehicle, 'engineSize') }} cc / {{ getSpecVal(selected52Vehicle, 'power') }}</strong></div>
              <div class="dq-item"><span>🛞 Lastik Ebatı & Vites</span><strong>{{ getSpecVal(selected52Vehicle, 'tire') }} ({{ getSpecVal(selected52Vehicle, 'transmission') }})</strong></div>
              <div class="dq-item"><span>🔢 Şasi & Motor No</span><strong>{{ getSpecVal(selected52Vehicle, 'chassis') }} / {{ getSpecVal(selected52Vehicle, 'engine') }}</strong></div>
              <div class="dq-item"><span>🛣️ Güncel KM & Garaj</span><strong>{{ formatNumber(selected52Vehicle.km) }} km ({{ getSpecVal(selected52Vehicle, 'garage') }})</strong></div>
            </div>
          </div>

          <div class="search-box mb-3">
            <i class="fas fa-search"></i>
            <input type="text" v-model="modal52Search" placeholder="52 Bilgi İçinde Ara (Örn: Motor Hacmi, Lastik, Şasi, Kasko, Kira, Ruhsat...)" />
          </div>

          <div v-for="(grp, gIdx) in FIELD_GROUPS" :key="gIdx" class="mb-3">
            <h3 class="spec-group-title">{{ grp.title }}</h3>
            <div class="detail-grid-3 mt-2">
              <div
                class="detail-cell"
                v-for="f in grp.fields.filter(x => !modal52Search || x.label.toLowerCase().includes(modal52Search.toLowerCase()) || String(getSpecVal(selected52Vehicle, x.key)).toLowerCase().includes(modal52Search.toLowerCase()))"
                :key="f.key"
              >
                <span class="d-label">{{ f.label }}</span>
                <strong class="d-val">{{ getSpecVal(selected52Vehicle, f.key) }}</strong>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- ========================================================================= -->
    <!-- MODAL 2: 🔎 360° OPERASYON SORGU KARNESİ                                  -->
    <!-- ========================================================================= -->
    <div class="modal-backdrop" v-if="modals.plate360 && plate360Data" @click.self="$emit('close', 'plate360')">
      <div class="modal-window modal-xl fade-in-up">
        <div class="modal-header">
          <div>
            <span class="badge-plate-lg">{{ plate360Data.plate }}</span>
            <h2 style="display:inline-block; margin-left:12px;">🔎 360° Operasyon, Arıza, Kaza & Günlük KM Karnesi</h2>
          </div>
          <div class="header-actions">
            <button v-if="plate360Data.vehicle" class="btn-primary btn-sm" @click="$emit('close', 'plate360'); $emit('open-vehicle-52', plate360Data.vehicle)">
              📋 Bu Aracın 52 Teknik Bilgisine Geç
            </button>
            <button class="btn-success btn-sm" @click="exportSinglePlateReportXLSX(plate360Data)">
              <i class="fas fa-file-excel"></i> 360° Karneyi (.xlsx) İndir
            </button>
            <button class="icon-btn" @click="$emit('close', 'plate360')"><i class="fas fa-times"></i></button>
          </div>
        </div>

        <div class="modal-body">
          <div class="kpi-grid" v-if="plate360Data.vehicle">
            <div class="kpi-card kpi-blue">
              <div class="kpi-head">GÜNCEL KM & SORUMLU</div>
              <div class="kpi-val">{{ formatNumber(plate360Data.vehicle.km) }} km</div>
              <div class="kpi-sub">{{ plate360Data.vehicle.responsible || 'Atanmamış' }} ({{ plate360Data.vehicle.unit }})</div>
            </div>
            <div class="kpi-card kpi-red">
              <div class="kpi-head">ARIZA GEÇMİŞİ</div>
              <div class="kpi-val">{{ plate360Data.faults.length }} Arıza</div>
              <div class="kpi-sub">Toplam: {{ formatCurrency(plate360Data.totalFaultCost) }}</div>
            </div>
            <div class="kpi-card kpi-amber">
              <div class="kpi-head">KAZA GEÇMİŞİ</div>
              <div class="kpi-val">{{ plate360Data.accidents.length }} Kaza</div>
              <div class="kpi-sub">Hasar: {{ formatCurrency(plate360Data.totalAccidentCost) }}</div>
            </div>
            <div class="kpi-card kpi-green">
              <div class="kpi-head">YAKIT FİŞLERİ</div>
              <div class="kpi-val">{{ plate360Data.fuels.length }} Fiş</div>
              <div class="kpi-sub">Toplam: {{ formatCurrency(plate360Data.totalFuelCost) }}</div>
            </div>
          </div>

          <h3 class="mt-3">🚨 Bu Plakaya Ait Detaylı Arıza Kayıtları (İlk Tarih / Son Tarih)</h3>
          <table class="muski-table mt-2">
            <thead>
              <tr><th>İlk Tarih</th><th>Son Tarih</th><th>Kategori</th><th>Aciliyet</th><th>Arıza KM ➔ Çözüm KM</th><th>Parça & Servis</th><th>Toplam Tutar</th><th>Durum</th></tr>
            </thead>
            <tbody>
              <tr v-for="f in plate360Data.faults" :key="f.id">
                <td>{{ f['İlk Tarih (Arıza Başlangıç)'] }}</td>
                <td>{{ f['Son Tarih (Onarım Bitiş)'] || 'Devam Ediyor' }}</td>
                <td><strong>{{ f['Arıza Kategorisi'] }}</strong></td>
                <td>{{ f['Aciliyet'] }}</td>
                <td class="font-mono">{{ f['Arıza KM'] }} ➔ {{ f['Çözüm KM'] }}</td>
                <td>{{ f['Değişen Parça'] }} ({{ f['Servis / Usta'] }})</td>
                <td class="font-mono font-bold">{{ formatCurrency(parseTRNum(f['Toplam Tutar'])) }}</td>
                <td><span class="pill pill-danger">{{ f['Durum'] }}</span></td>
              </tr>
              <tr v-if="plate360Data.faults.length === 0"><td colspan="8" class="empty-row">Arıza kaydı yok.</td></tr>
            </tbody>
          </table>

          <h3 class="mt-3">⛽ Bu Plakaya Ait Yakıt Fişleri (Son 15 Alım)</h3>
          <table class="muski-table mt-2">
            <thead>
              <tr><th>Tarih</th><th>Dept</th><th>Yakıt Tipi</th><th>Litre</th><th>Birim Fiyat</th><th>Toplam Tutar</th><th>Fiş No</th><th>Bayi</th></tr>
            </thead>
            <tbody>
              <tr v-for="fu in plate360Data.fuels.slice(0, 15)" :key="fu.id">
                <td class="font-mono">{{ fu['Tarih'] || fu['İlk Tarih'] || '-' }}</td>
                <td>{{ fu['Dept'] || '-' }}</td>
                <td>{{ fu['Yakıt Tipi'] || fu['Yakıt Türü'] || '-' }}</td>
                <td class="font-mono">{{ fu['Toplam Litre'] ?? fu['Litre'] ?? '-' }} Lt</td>
                <td class="font-mono">{{ fu['Birim Fiyat'] || '-' }} ₺</td>
                <td class="font-mono font-bold">{{ formatCurrency(parseTRNum(fu['Toplam Tutar'] ?? fu['Toplam'])) }}</td>
                <td class="font-mono">{{ fu['Fiş No'] || '-' }}</td>
                <td>{{ fu['Bayi Adı'] || fu['İstasyon'] || '-' }}</td>
              </tr>
              <tr v-if="plate360Data.fuels.length === 0"><td colspan="8" class="empty-row">Yakıt kaydı yok.</td></tr>
            </tbody>
          </table>

          <h3 class="mt-3">🛣️ Bu Plakaya Ait Günlük İlk/Son KM Hareketleri</h3>
          <table class="muski-table mt-2">
            <thead>
              <tr><th>Tarih</th><th>İlk Saat & İlk KM</th><th>Son Saat & Son KM</th><th>Günlük Yapılan KM</th><th>Düzenleyen</th></tr>
            </thead>
            <tbody>
              <tr v-for="dk in plate360Data.dailyKm" :key="dk.id">
                <td class="font-mono">{{ dk.date_str }}</td>
                <td class="font-mono">{{ dk.first_edit_time }} — {{ formatNumber(dk.first_km) }} km</td>
                <td class="font-mono">{{ dk.last_edit_time }} — {{ formatNumber(dk.last_km) }} km</td>
                <td><strong class="pill pill-official">+{{ formatNumber(dk.daily_km_diff) }} KM</strong></td>
                <td>{{ dk.last_editor }}</td>
              </tr>
              <tr v-if="plate360Data.dailyKm.length === 0"><td colspan="5" class="empty-row">Günlük KM kaydı yok.</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ========================================================================= -->
    <!-- MODAL 3: İSİM DOĞRULAMALI KULLANICI ONAY & YETKİ SEÇİMİ                   -->
    <!-- ========================================================================= -->
    <div class="modal-backdrop" v-if="modals.userApproval && approvalTargetUser" @click.self="$emit('close', 'userApproval')">
      <div class="modal-window modal-sm fade-in-up">
        <div class="modal-header">
          <h2>🛡️ Güvenlik Doğrulamalı Kullanıcı Yetki & Onay</h2>
          <button class="icon-btn" @click="$emit('close', 'userApproval')"><i class="fas fa-times"></i></button>
        </div>
        <div class="modal-body">
          <div class="delete-warning-box">
            <p>
              Kullanıcı: <strong>{{ approvalTargetUser.full_name }}</strong> ({{ approvalTargetUser.unit }})<br/>
              E-Posta: {{ approvalTargetUser.email }} | Tel: {{ approvalTargetUser.phone }}
            </p>
            <p class="mt-2">
              Güvenlik kuralı gereği bu kişinin hesabını onaylamak veya yetkisini değiştirmek için aşağıya kişinin tam adını
              (<strong class="plate-highlight">{{ approvalTargetUser.full_name }}</strong>) eksiksiz yazın:
            </p>
          </div>

          <div class="form-group mt-3">
            <label>Kişinin Ad Soyad Bilgisini Yazın (Zorunlu Doğrulama)</label>
            <input type="text" v-model="approvalConfirmName" :placeholder="approvalTargetUser.full_name" class="plate-confirm-input" />
          </div>

          <div class="form-group mt-2">
            <label>Atanacak Yetki Seviyesi</label>
            <select v-model="approvalTargetRole">
              <option value="personel">Personel (Saha & Sorumlu Araç Düzenleme)</option>
              <option value="yetkili">Yetkili (Filo, Onay & Rapor Yöneticisi)</option>
              <option v-if="isAdmin" value="admin">Admin (IT Geliştirici / Tam Yetki)</option>
            </select>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-danger" @click="submitUserApproval(false)">Başvuruyu Reddet</button>
          <button class="btn-primary" :disabled="!isUserApprovalNameMatched" @click="submitUserApproval(true)">
            <i class="fas fa-check-circle"></i> İsim Doğrulandı — Onayla ve Yetkilendir
          </button>
        </div>
      </div>
    </div>

    <!-- ========================================================================= -->
    <!-- MODAL 4: PLAKA DOĞRULAMALI GÜVENLİ ARAÇ SİLME                             -->
    <!-- ========================================================================= -->
    <div class="modal-backdrop" v-if="modals.secureDelete && deleteTargetVehicle" @click.self="$emit('close', 'secureDelete')">
      <div class="modal-window modal-sm fade-in-up">
        <div class="modal-header danger-header">
          <h2>⚠️ Güvenlik Doğrulamalı Araç Silme</h2>
          <button class="icon-btn" @click="$emit('close', 'secureDelete')"><i class="fas fa-times"></i></button>
        </div>
        <div class="modal-body">
          <div class="delete-warning-box">
            <p>
              <strong>{{ deleteTargetVehicle.plate }}</strong> plakalı aracı silmek için aşağıya
              <strong class="plate-highlight">{{ deleteTargetVehicle.plate }}</strong> yazın:
            </p>
          </div>
          <div class="form-group mt-3">
            <input type="text" v-model="deleteConfirmInput" :placeholder="deleteTargetVehicle.plate" class="plate-confirm-input" @keyup.enter="confirmSecureDeleteVehicle" />
          </div>
          <div class="form-group mt-2">
            <label>Silme Gerekçesi</label>
            <input type="text" v-model="deleteReasonInput" placeholder="Örn: Sözleşme bitti / Hurdaya ayrıldı" />
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-outline" @click="$emit('close', 'secureDelete')">Vazgeç</button>
          <button class="btn-danger" :disabled="!isPlateConfirmationMatched" @click="confirmSecureDeleteVehicle">
            Kalıcı Olarak Sil
          </button>
        </div>
      </div>
    </div>

    <!-- ========================================================================= -->
    <!-- MODAL 5: ARAÇ EKLEME / DÜZENLEME (52 ALANLI VEYA PERSONEL ZİMMET MODU)    -->
    <!-- ========================================================================= -->
    <div class="modal-backdrop" v-if="modals.vehicleForm" @click.self="$emit('close', 'vehicleForm')">
      <div class="modal-window modal-xl fade-in-up">
        <div class="modal-header">
          <h2>
            🚗 {{ currentUser.role === 'personel' ? `Sorumlu Olduğunuz Aracı Güncelleyin (${localVehicleForm.plate})` : (editingVehicle ? '52 Alanlı Araç Bilgi Kartını Düzenle' : 'Yeni 52 Alanlı Araç Bilgi Kartı Oluştur') }}
          </h2>
          <button class="icon-btn" @click="$emit('close', 'vehicleForm')"><i class="fas fa-times"></i></button>
        </div>

        <div class="modal-tabs" v-if="canManageVehicles">
          <button v-for="(grp, idx) in FIELD_GROUPS" :key="idx" :class="['tab-btn', activeFormTab === idx ? 'active' : '']" @click="activeFormTab = idx">
            {{ grp.title }}
          </button>
        </div>

        <div class="modal-body">
          <div v-if="currentUser.role === 'personel'" class="form-grid-3">
            <div class="form-group">
              <label>Plaka (Sabit)</label>
              <input type="text" :value="localVehicleForm.plate" disabled />
            </div>
            <div class="form-group">
              <label>Güncel KM (Günlük İlk/Son KM Hesaplanır) *</label>
              <input type="number" v-model="localVehicleForm.km" />
            </div>
            <div class="form-group">
              <label>Araç Anlık Durumu *</label>
              <select v-model="localVehicleForm.status">
                <option value="Aktif">Aktif</option>
                <option value="Arızalı">Arızalı</option>
                <option value="Serviste">Serviste</option>
              </select>
            </div>
            <div class="form-group">
              <label>Depo / Garaj Konumu</label>
              <input type="text" v-model="localVehicleForm.garage" />
            </div>
            <div class="form-group">
              <label>Lastik Durumu / Ebat</label>
              <input type="text" v-model="localVehicleForm.tire" />
            </div>
            <div class="form-group">
              <label>Saha Açıklaması / Not</label>
              <input type="text" v-model="localVehicleForm.note" />
            </div>
          </div>

          <div v-else class="form-grid-3">
            <div class="form-group" v-for="field in FIELD_GROUPS[activeFormTab].fields" :key="field.key">
              <label>{{ field.label }} <span v-if="field.key === 'plate'" class="text-danger">*</span></label>
              <select v-if="field.key === 'ownership'" v-model="localVehicleForm[field.key]">
                <option value="Resmî">Resmî (MUSKİ Öz Malı)</option>
                <option value="Kiralık">Kiralık (Hizmet Alımı)</option>
              </select>
              <select v-else-if="field.key === 'status'" v-model="localVehicleForm[field.key]">
                <option value="Aktif">Aktif</option>
                <option value="Serviste">Serviste</option>
                <option value="Arızalı">Arızalı</option>
                <option value="Pasif">Pasif</option>
              </select>
              <input v-else-if="isDateField(field.key)" type="date" v-model="localVehicleForm[field.key]" />
              <input v-else type="text" v-model="localVehicleForm[field.key]" :placeholder="field.label" />
            </div>
          </div>

          <div class="photo-uploader-box mt-3">
            <img :src="getVehicleImageSrc(localVehicleForm)" class="preview-img" />
            <div class="uploader-info">
              <strong>📷 Araç Görseli</strong>
              <p>Seçtiğiniz fotoğraf ana sekmede ve sol menüdeki görsel vitrinde tüm kullanıcılara gösterilir.</p>
              <label class="btn-outline btn-sm" style="cursor:pointer; display:inline-block; margin-top:6px;">
                Fotoğraf Seç / Değiştir
                <input type="file" accept="image/*" @change="handleFormPhotoSelect" hidden />
              </label>
            </div>
          </div>
        </div>

        <div class="modal-footer">
          <button class="btn-outline" @click="$emit('close', 'vehicleForm')">İptal</button>
          <button class="btn-primary" @click="saveVehicleForm"><i class="fas fa-save"></i> KAYDET VE BİLDİR</button>
        </div>
      </div>
    </div>

    <!-- ========================================================================= -->
    <!-- MODAL 6: 9 OPERASYONEL MODÜL İÇİN DETAYLI KAYIT EKLEME                    -->
    <!-- ========================================================================= -->
    <div class="modal-backdrop" v-if="modals.moduleForm && currentModule" @click.self="$emit('close', 'moduleForm')">
      <div class="modal-window modal-xl fade-in-up">
        <div class="modal-header">
          <h2>{{ currentModule.icon }} {{ currentModule.title }} — Detaylı Kayıt Formu</h2>
          <button class="icon-btn" @click="$emit('close', 'moduleForm')"><i class="fas fa-times"></i></button>
        </div>
        <div class="modal-body">
          <div class="form-grid-3">
            <div class="form-group" v-for="field in currentModule.fields" :key="field">
              <label>{{ field }}</label>
              <select v-if="field === 'Plaka'" v-model="localModuleForm[field]">
                <option value="">-- Plaka Seçin --</option>
                <option v-for="v in vehicles" :key="v.id" :value="v.plate">{{ v.plate }} ({{ v.brand }} {{ v.model }})</option>
              </select>
              <select v-else-if="field === 'Arıza Kategorisi'" v-model="localModuleForm[field]">
                <option v-for="fc in FAULT_CATEGORIES" :key="fc" :value="fc">{{ fc }}</option>
              </select>
              <select v-else-if="field === 'Aciliyet'" v-model="localModuleForm[field]">
                <option value="Kritik (Yolda Kaldı)">🚨 Kritik (Yolda Kaldı)</option>
                <option value="Yüksek">⚠️ Yüksek</option>
                <option value="Orta">Orta</option>
                <option value="Düşük">Düşük</option>
              </select>
              <select v-else-if="field === 'Durum' && currentModuleKey === 'faults'" v-model="localModuleForm[field]">
                <option value="Arıza Bildirildi">Arıza Bildirildi</option>
                <option value="Serviste İnceleniyor">Serviste İnceleniyor</option>
                <option value="Parça Bekliyor">Parça Bekliyor</option>
                <option value="Onarıldı / Aktif">Onarıldı / Aktif</option>
              </select>
              <input v-else-if="field.includes('Tarih') || field.includes('Başlangıç') || field.includes('Bitiş') || field.includes('Muayene')" type="date" v-model="localModuleForm[field]" />
              <input v-else type="text" v-model="localModuleForm[field]" :placeholder="field" @input="autoComputeModuleFields" />
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-outline" @click="$emit('close', 'moduleForm')">İptal</button>
          <button class="btn-primary" @click="saveModuleRecord">💾 KAYDET VE YETKİLİYE BİLDİR</button>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue';
import {
  FAULT_CATEGORIES,
  VEHICLE_FIELDS,
  FIELD_GROUPS,
  DEFAULT_TECH_FALLBACKS,
  MODULES,
  normalizePlateStr,
  normalizeNameStr,
  parseTRNum,
  isDateField,
  getSpecVal,
  getVehicleImageSrc,
  formatNumber,
  formatCurrency,
  downloadRealXLSX
} from '../utils/fleetConfig.js';

const props = defineProps({
  modals: { type: Object, required: true },
  selected52Vehicle: { type: Object, default: null },
  plate360Data: { type: Object, default: null },
  approvalTargetUser: { type: Object, default: null },
  deleteTargetVehicle: { type: Object, default: null },
  editingVehicle: { type: Object, default: null },
  currentModuleKey: { type: String, default: 'faults' },
  vehicles: { type: Array, default: () => [] },
  currentUser: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
  canManageVehicles: { type: Boolean, default: false },
  apiFetch: { type: Function, required: true }
});

const emit = defineEmits(['close', 'refresh-data', 'notify', 'open-plate-360', 'open-vehicle-52', 'open-vehicle-form']);

const modal52Search = ref('');
const activeFormTab = ref(0);
const localVehicleForm = reactive({});
const localModuleForm = reactive({});

const approvalConfirmName = ref('');
const approvalTargetRole = ref('personel');

const deleteConfirmInput = ref('');
const deleteReasonInput = ref('');

const currentModule = computed(() => MODULES[props.currentModuleKey]);

const isUserResponsible = (v) => {
  if (!v) return false;
  return (
    normalizeNameStr(v.responsible) === normalizeNameStr(props.currentUser.full_name) ||
    normalizeNameStr(v.responsible) === normalizeNameStr(props.currentUser.username) ||
    normalizeNameStr(v.unit) === normalizeNameStr(props.currentUser.unit)
  );
};

// Modallar açıldığında local formları tazele
watch(() => props.modals.vehicle52Detail, (isOpen) => {
  if (isOpen) modal52Search.value = '';
});

watch(() => props.modals.userApproval, (isOpen) => {
  if (isOpen && props.approvalTargetUser) {
    approvalConfirmName.value = '';
    approvalTargetRole.value = props.approvalTargetUser.role || 'personel';
  }
});

watch(() => props.modals.secureDelete, (isOpen) => {
  if (isOpen) {
    deleteConfirmInput.value = '';
    deleteReasonInput.value = '';
  }
});

watch(() => props.modals.vehicleForm, (isOpen) => {
  if (!isOpen) return;
  activeFormTab.value = 0;
  const v = props.editingVehicle;
  VEHICLE_FIELDS.forEach(f => {
    localVehicleForm[f.key] = v ? (v[f.key] || DEFAULT_TECH_FALLBACKS[f.key] || '') : (DEFAULT_TECH_FALLBACKS[f.key] || '');
  });
  if (!v) {
    localVehicleForm.plate = '';
    localVehicleForm.ownership = 'Resmî';
    localVehicleForm.status = 'Aktif';
    localVehicleForm.fuel = 'Dizel';
  }
});

watch(() => props.modals.moduleForm, (isOpen) => {
  if (!isOpen || !currentModule.value) return;
  Object.keys(localModuleForm).forEach(k => delete localModuleForm[k]);
  const today = new Date().toISOString().slice(0, 10);
  currentModule.value.fields.forEach(f => {
    localModuleForm[f] = (f.includes('İlk Tarih') || f === 'Tarih') ? today : '';
  });
  if (props.currentModuleKey === 'faults') {
    localModuleForm['Arıza Kategorisi'] = FAULT_CATEGORIES[0];
    localModuleForm['Aciliyet'] = 'Yüksek';
    localModuleForm['Durum'] = 'Arıza Bildirildi';
    localModuleForm['Bildiren Personel'] = props.currentUser.full_name;
  }
});

// DOĞRULAMA HESAPLAMALARI
const isUserApprovalNameMatched = computed(() => {
  if (!props.approvalTargetUser) return false;
  return normalizeNameStr(approvalConfirmName.value) === normalizeNameStr(props.approvalTargetUser.full_name);
});

const isPlateConfirmationMatched = computed(() => {
  if (!props.deleteTargetVehicle) return false;
  return normalizePlateStr(deleteConfirmInput.value) === normalizePlateStr(props.deleteTargetVehicle.plate);
});

// AKSİYONLAR
const submitUserApproval = async (approveFlag) => {
  if (approveFlag && !isUserApprovalNameMatched.value) {
    emit('notify', '❌ Kişinin adını eksiksiz doğrulamalısınız!', 'error');
    return;
  }
  try {
    const res = await props.apiFetch(`/users/${props.approvalTargetUser.id}/approve-or-role`, {
      method: 'POST',
      body: JSON.stringify({
        confirm_full_name: approvalConfirmName.value || props.approvalTargetUser.full_name,
        target_role: approvalTargetRole.value,
        approve: approveFlag
      })
    });
    emit('notify', `✅ ${res.message}`);
    emit('close', 'userApproval');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const confirmSecureDeleteVehicle = async () => {
  if (!props.deleteTargetVehicle || !isPlateConfirmationMatched.value) return;
  try {
    const params = new URLSearchParams({
      confirm_plate: deleteConfirmInput.value,
      reason: deleteReasonInput.value
    });
    const res = await props.apiFetch(`/vehicles/${props.deleteTargetVehicle.id}?${params.toString()}`, { method: 'DELETE' });
    emit('notify', `🗑️ ${res.message}`);
    emit('close', 'secureDelete');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const handleFormPhotoSelect = (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => { localVehicleForm.photo = reader.result; };
  reader.readAsDataURL(file);
};

const saveVehicleForm = async () => {
  try {
    const payload = { ...localVehicleForm, id: props.editingVehicle ? props.editingVehicle.id : null };
    const res = await props.apiFetch('/vehicles/save', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
    emit('notify', `✅ ${res.message}`);
    emit('close', 'vehicleForm');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const autoComputeModuleFields = () => {
  if (props.currentModuleKey === 'faults') {
    const lCost = parseTRNum(localModuleForm['İşçilik Tutarı']);
    const pCost = parseTRNum(localModuleForm['Parça Tutarı']);
    if (lCost > 0 || pCost > 0) localModuleForm['Toplam Tutar'] = (lCost + pCost).toFixed(2);
  }
};

const saveModuleRecord = async () => {
  try {
    await props.apiFetch('/modules/create', {
      method: 'POST',
      body: JSON.stringify({ module_key: props.currentModuleKey, record: { ...localModuleForm } })
    });
    emit('notify', `✅ ${currentModule.value.title} kaydı eklendi ve yetkililere bildirim gönderildi.`);
    emit('close', 'moduleForm');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

// EXCEL ÇIKTILARI
const exportSingleVehicle52XLSX = (v) => {
  const headers = ["Bilgi Başlığı (52 Kriter)", "Araç Değeri"];
  const rows = VEHICLE_FIELDS.filter(f => f.key !== 'photo').map(f => [f.label, getSpecVal(v, f.key)]);
  downloadRealXLSX(`MUSKI_${normalizePlateStr(v.plate)}_52_Teknik_Bilgi.xlsx`, v.plate, headers, rows);
  emit('notify', `📋 ${v.plate} 52 Bilgi Kartı (.xlsx) olarak indirildi.`);
};

const exportSinglePlateReportXLSX = (data) => {
  const headers = ["Kategori", "İlk Tarih", "Son Tarih", "Açıklama / İşlem", "KM Bilgisi", "Tutar (TL)"];
  const rows = [
    ...data.faults.map(f => ["ARIZA", f['İlk Tarih (Arıza Başlangıç)'], f['Son Tarih (Onarım Bitiş)'], `${f['Arıza Kategorisi']} - ${f['Değişen Parça']}`, `${f['Arıza KM']} -> ${f['Çözüm KM']}`, f['Toplam Tutar']]),
    ...data.accidents.map(a => ["KAZA", a['Tarih'], a['Tarih'], `${a['Yer']} - Sürücü: ${a['Sürücü']}`, "-", a['Hasar Tutarı']]),
    ...data.fuels.map(fu => ["YAKIT", fu['Tarih'] || fu['İlk Tarih'] || '', fu['Tarih'] || fu['Son Tarih'] || '', `${fu['Dept'] || ''} | Fiş: ${fu['Fiş No'] || '-'} (${fu['Toplam Litre'] ?? fu['Litre'] ?? 0} Lt)`, fu['KM'] || '-', fu['Toplam Tutar'] ?? fu['Toplam'] ?? 0])
  ];
  downloadRealXLSX(`MUSKI_${normalizePlateStr(data.plate)}_360_Karne.xlsx`, data.plate, headers, rows);
  emit('notify', `📋 ${data.plate} 360° karne raporu (.xlsx) indirildi.`);
};
</script>