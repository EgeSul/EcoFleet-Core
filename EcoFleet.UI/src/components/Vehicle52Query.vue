<template>
  <section class="page-section fade-in">
    <div class="toolbar-card">
      <div style="width:100%;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; flex-wrap:wrap; gap:8px;">
          <div>
            <h3>📋 52 Kriterli Araç Teknik, Donanım ve Sözleşme Sorgu Merkezi</h3>
            <p class="text-muted" style="font-size:0.82rem;">
              Motor hacmi, beygir gücü, lastik ebatı, şasi no, motor no, vites, garaj, ruhsat ve kira bilgilerine göre filtreleyin.
            </p>
          </div>
          <div class="action-buttons">
            <button class="btn-outline btn-sm" @click="resetSpec52Filters">
              <i class="fas fa-undo"></i> Filtreyi Sıfırla
            </button>
            <button class="btn-success btn-sm" @click="exportFiltered52XLSX">
              <i class="fas fa-file-excel"></i> 52 Sütunlu Excel (.xlsx) İndir ({{ filteredSpec52Vehicles.length }})
            </button>
          </div>
        </div>

        <div class="form-grid-4">
          <div class="form-group">
            <label>Plaka / Araç Kodu / Ruhsat No</label>
            <input type="text" v-model="spec52Filter.plate" placeholder="Örn: 48 MUS 001..." />
          </div>
          <div class="form-group">
            <label>Motor Hacmi / Gücü (cc / HP)</label>
            <input type="text" v-model="spec52Filter.engineSize" placeholder="Örn: 1996, 2184, 170 HP..." />
          </div>
          <div class="form-group">
            <label>Lastik Ebatı</label>
            <input type="text" v-model="spec52Filter.tire" placeholder="Örn: 255/70 R16, 215/70..." />
          </div>
          <div class="form-group">
            <label>Şasi No / Motor No / GPS No</label>
            <input type="text" v-model="spec52Filter.chassis" placeholder="Şasi, Motor veya GPS ara..." />
          </div>
          <div class="form-group">
            <label>Vites Türü</label>
            <select v-model="spec52Filter.transmission">
              <option value="">Tümü</option>
              <option value="Otomatik">Otomatik</option>
              <option value="Manuel">Manuel</option>
            </select>
          </div>
          <div class="form-group">
            <label>Yakıt Türü</label>
            <select v-model="spec52Filter.fuel">
              <option value="">Tümü</option>
              <option value="Dizel">Dizel</option>
              <option value="Benzin">Benzin</option>
              <option value="Elektrik">Elektrik</option>
              <option value="Hibrit">Hibrit</option>
            </select>
          </div>
          <div class="form-group">
            <label>Depo / Garaj / Şube</label>
            <input type="text" v-model="spec52Filter.garage" placeholder="Örn: Menteşe Garaj, Bodrum..." />
          </div>
          <div class="form-group">
            <label>Araç Sınıfı</label>
            <select v-model="spec52Filter.category">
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
          <div class="form-group">
            <label>Tablo Görünüm Modu</label>
            <select v-model="spec52Filter.showAll52Cols">
              <option :value="false">Özet Teknik Sütunlar (Hızlı)</option>
              <option :value="true">52 Sütunun Tamamını Yan Yana Göster</option>
            </select>
          </div>
        </div>
      </div>
    </div>

    <div class="table-card">
      <div class="table-scroll">
        <!-- 52 Sütunun Tamamı Modu -->
        <table v-if="spec52Filter.showAll52Cols" class="muski-table">
          <thead>
            <tr>
              <th>İşlem</th>
              <th v-for="f in nonPhotoFields" :key="f.key">{{ f.label }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="v in filteredSpec52Vehicles" :key="v.id" @dblclick="$emit('open-vehicle-52', v)">
              <td>
                <div class="row-actions">
                  <button class="btn-primary btn-xs" @click="$emit('open-vehicle-52', v)">📋 52 Kart</button>
                  <button class="btn-teal btn-xs" @click="$emit('open-plate-360', v.plate)">🔎 360°</button>
                </div>
              </td>
              <td v-for="f in nonPhotoFields" :key="f.key">
                <strong v-if="f.key === 'plate'" class="plate-badge" @click="$emit('open-vehicle-52', v)">{{ v.plate }}</strong>
                <span v-else>{{ getSpecVal(v, f.key) }}</span>
              </td>
            </tr>
            <tr v-if="filteredSpec52Vehicles.length === 0">
              <td :colspan="nonPhotoFields.length + 1" class="empty-row">Kriterlere uygun teknik kayıt bulunamadı.</td>
            </tr>
          </tbody>
        </table>

        <!-- Özet Teknik Sütunlar Modu -->
        <table v-else class="muski-table">
          <thead>
            <tr>
              <th>Resim</th>
              <th>Plaka (Tıkla ➔ 52 Bilgi)</th>
              <th>Araç Kodu</th>
              <th>Marka / Model / Yıl</th>
              <th>Motor Hacmi</th>
              <th>Motor Gücü</th>
              <th>Vites & Yakıt</th>
              <th>Lastik Ebatı</th>
              <th>Şasi No</th>
              <th>Motor No</th>
              <th>Renk</th>
              <th>Depo / Garaj</th>
              <th>GPS No</th>
              <th>Ruhsat No</th>
              <th>Ayrı Sorgu Butonları</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="v in filteredSpec52Vehicles" :key="v.id" @dblclick="$emit('open-vehicle-52', v)">
              <td><img :src="getVehicleImageSrc(v)" class="table-thumb" @click="$emit('open-vehicle-52', v)" /></td>
              <td><strong class="plate-badge" @click="$emit('open-vehicle-52', v)">{{ v.plate }}</strong></td>
              <td class="font-mono">{{ getSpecVal(v, 'code') }}</td>
              <td><strong>{{ v.brand }} {{ v.model }}</strong> ({{ v.year }})</td>
              <td class="font-mono font-bold">{{ getSpecVal(v, 'engineSize') }} cc</td>
              <td class="font-mono">{{ getSpecVal(v, 'power') }}</td>
              <td>{{ getSpecVal(v, 'transmission') }} / {{ v.fuel }}</td>
              <td class="font-mono font-bold">{{ getSpecVal(v, 'tire') }}</td>
              <td class="font-mono">{{ getSpecVal(v, 'chassis') }}</td>
              <td class="font-mono">{{ getSpecVal(v, 'engine') }}</td>
              <td>{{ getSpecVal(v, 'color') }}</td>
              <td>{{ getSpecVal(v, 'garage') }}</td>
              <td class="font-mono">{{ getSpecVal(v, 'gps') }}</td>
              <td class="font-mono">{{ getSpecVal(v, 'license') }}</td>
              <td>
                <div class="row-actions">
                  <button class="btn-primary btn-xs" @click="$emit('open-vehicle-52', v)">📋 52 Bilgi Kartı</button>
                  <button class="btn-teal btn-xs" @click="$emit('open-plate-360', v.plate)">🔎 360° Operasyon</button>
                </div>
              </td>
            </tr>
            <tr v-if="filteredSpec52Vehicles.length === 0">
              <td colspan="15" class="empty-row">Kriterlere uygun araç bulunamadı.</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<script setup>
import { reactive, computed } from 'vue';
import {
  VEHICLE_FIELDS,
  getSpecVal,
  getVehicleImageSrc,
  downloadRealXLSX
} from '../utils/fleetConfig.js';

const props = defineProps({
  vehicles: { type: Array, default: () => [] }
});

const emit = defineEmits(['open-vehicle-52', 'open-plate-360', 'notify']);

const nonPhotoFields = VEHICLE_FIELDS.filter(x => x.key !== 'photo');

const spec52Filter = reactive({
  plate: '',
  engineSize: '',
  tire: '',
  chassis: '',
  transmission: '',
  fuel: '',
  garage: '',
  category: '',
  showAll52Cols: false
});

const resetSpec52Filters = () => {
  spec52Filter.plate = '';
  spec52Filter.engineSize = '';
  spec52Filter.tire = '';
  spec52Filter.chassis = '';
  spec52Filter.transmission = '';
  spec52Filter.fuel = '';
  spec52Filter.garage = '';
  spec52Filter.category = '';
};

const filteredSpec52Vehicles = computed(() => {
  return props.vehicles.filter(v => {
    if (spec52Filter.plate) {
      const q = spec52Filter.plate.toLowerCase();
      if (
        !String(v.plate).toLowerCase().includes(q) &&
        !String(v.code).toLowerCase().includes(q) &&
        !String(v.license).toLowerCase().includes(q)
      ) return false;
    }
    if (spec52Filter.engineSize) {
      const q = spec52Filter.engineSize.toLowerCase();
      const es = String(getSpecVal(v, 'engineSize')).toLowerCase();
      const pw = String(getSpecVal(v, 'power')).toLowerCase();
      if (!es.includes(q) && !pw.includes(q)) return false;
    }
    if (spec52Filter.tire && !String(getSpecVal(v, 'tire')).toLowerCase().includes(spec52Filter.tire.toLowerCase())) return false;
    if (spec52Filter.chassis) {
      const q = spec52Filter.chassis.toLowerCase();
      if (
        !String(getSpecVal(v, 'chassis')).toLowerCase().includes(q) &&
        !String(getSpecVal(v, 'engine')).toLowerCase().includes(q) &&
        !String(getSpecVal(v, 'gps')).toLowerCase().includes(q)
      ) return false;
    }
    if (spec52Filter.transmission && getSpecVal(v, 'transmission') !== spec52Filter.transmission) return false;
    if (spec52Filter.fuel && v.fuel !== spec52Filter.fuel) return false;
    if (spec52Filter.garage && !String(getSpecVal(v, 'garage')).toLowerCase().includes(spec52Filter.garage.toLowerCase())) return false;
    if (spec52Filter.category && String(v.vehicle_category || '').toLowerCase() !== spec52Filter.category.toLowerCase()) return false;
    return true;
  });
});

const exportFiltered52XLSX = () => {
  const headers = VEHICLE_FIELDS.map(f => f.label);
  const rows = filteredSpec52Vehicles.value.map(v =>
    VEHICLE_FIELDS.map(f => f.key === 'photo' ? (v.photo ? 'VAR' : '') : getSpecVal(v, f.key))
  );
  downloadRealXLSX(`MUSKI_52_Teknik_Sorgu_${new Date().toISOString().slice(0, 10)}.xlsx`, "52_Teknik_Sorgu", headers, rows);
  emit('notify', `📋 ${filteredSpec52Vehicles.value.length} aracın 52 teknik bilgisi Excel (.xlsx) olarak indirildi.`);
};
</script>