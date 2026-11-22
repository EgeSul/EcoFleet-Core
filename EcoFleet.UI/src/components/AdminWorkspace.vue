<template>
  <div class="admin-workspace">

    <!-- ======================================================================= -->
    <!-- 1. ARAÇ RESİMLERİ VE GÖRSEL FİLO (HERKESE AÇIK)                         -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'photos'" class="page-section fade-in">
      <div class="toolbar-card justify-between">
        <div class="photo-upload-bar" v-if="canEditOperations">
          <label><strong>📷 Plaka Seçerek Araç Fotoğrafı Yükle / Güncelle:</strong></label>
          <select v-model="photoUploadPlate" class="ctrl-select" style="min-width: 220px;">
            <option value="">-- Araç Plakası Seçin --</option>
            <option v-for="v in vehicles" :key="v.id" :value="v.plate">{{ v.plate }} ({{ v.brand }} {{ v.model }})</option>
          </select>
          <label class="btn-primary" style="cursor:pointer;">
            <i class="fas fa-upload"></i> Bilgisayardan / Telefondan Fotoğraf Seç
            <input type="file" accept="image/*" @change="handleQuickPhotoUpload" hidden />
          </label>
        </div>
        <div class="search-box" style="max-width:340px;">
          <i class="fas fa-search"></i>
          <input type="text" v-model="photoSearch" placeholder="Resimli galeride plaka, marka veya birim ara..." />
        </div>
      </div>

      <div class="photo-grid">
        <div class="photo-card" v-for="v in filteredPhotoVehicles" :key="v.id">
          <div class="photo-frame" @click="$emit('open-vehicle-52', v)">
            <img :src="getVehicleImageSrc(v)" :alt="v.plate" />
            <span class="photo-status" :class="statusClass(v.status)">{{ v.status }}</span>
          </div>
          <div class="photo-meta">
            <strong class="plate-badge" @click="$emit('open-vehicle-52', v)" title="52 Bilgi Kartını Aç">
              {{ v.plate }}
            </strong>
            <p class="mt-2"><strong>{{ v.brand }} {{ v.model }}</strong> ({{ v.year }})</p>
            <small class="block-sub">{{ v.unit }} • {{ v.responsible || 'Atanmamış' }}</small>
            <small class="block-sub">⚙️ {{ getSpecVal(v, 'engineSize') }} cc | 🛞 {{ getSpecVal(v, 'tire') }}</small>
            <div class="dps-actions mt-2">
              <button class="btn-primary btn-xs" @click="$emit('open-vehicle-52', v)">📋 52 Bilgi</button>
              <button class="btn-teal btn-xs" @click="$emit('open-plate-360', v.plate)">🔎 360° Sorgu</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 2. GÜNLÜK İLK VE SON DÜZENLEME KM HESAPLAMA MERKEZİ                     -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'daily_km'" class="page-section fade-in">
      <div class="toolbar-card justify-between">
        <div>
          <h3>🛣️ Gün İçi İlk Düzenleme ve Son Düzenleme ile Günlük Alınan KM Hesaplama</h3>
          <p class="text-muted" style="font-size:0.84rem;">
            Plakaya tıkladığınızda 52 Bilgi Kartı, 360° butonuna tıkladığınızda tüm operasyon geçmişi açılır.
          </p>
        </div>
        <div class="action-buttons">
          <input type="text" v-model="dailyKmPlateFilter" placeholder="Plaka veya Tarih ara..." class="ctrl-select" />
          <button class="btn-success" @click="exportDailyKmXLSX">
            <i class="fas fa-file-excel"></i> Günlük KM Raporunu (.xlsx) İndir
          </button>
        </div>
      </div>

      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr>
                <th>Tarih</th>
                <th>Plaka (Tıkla ➔ 52 Bilgi)</th>
                <th>İlk Düzenleme Saati</th>
                <th>İlk KM</th>
                <th>İlk Düzenleyen</th>
                <th>Son Düzenleme Saati</th>
                <th>Son KM</th>
                <th>Son Düzenleyen</th>
                <th>Günlük Alınan KM (Fark)</th>
                <th>Ayrı Butonlar</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="log in filteredDailyKmLogs" :key="log.id">
                <td class="font-mono font-bold">{{ log.date_str }}</td>
                <td><strong class="plate-badge" @click="$emit('open-plate-52', log.plate)">{{ log.plate }}</strong></td>
                <td class="font-mono">{{ log.first_edit_time }}</td>
                <td class="font-mono">{{ formatNumber(log.first_km) }} km</td>
                <td>{{ log.first_editor }}</td>
                <td class="font-mono">{{ log.last_edit_time }}</td>
                <td class="font-mono font-bold">{{ formatNumber(log.last_km) }} km</td>
                <td>{{ log.last_editor }}</td>
                <td>
                  <span class="pill pill-official font-mono" style="font-size:0.88rem;">
                    +{{ formatNumber(log.daily_km_diff) }} KM
                  </span>
                </td>
                <td>
                  <div class="row-actions">
                    <button class="btn-primary btn-xs" @click="$emit('open-plate-52', log.plate)">📋 52 Bilgi</button>
                    <button class="btn-teal btn-xs" @click="$emit('open-plate-360', log.plate)">🔎 360°</button>
                  </div>
                </td>
              </tr>
              <tr v-if="filteredDailyKmLogs.length === 0">
                <td colspan="10" class="empty-row">Günlük KM hareketi bulunamadı.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 3. VİZE, KASKO VE SİGORTA ERKEN UYARI MERKEZİ                           -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'vize'" class="page-section fade-in">
      <div class="kpi-grid">
        <div class="kpi-card kpi-red">
          <div class="kpi-head">VİZE / MUAYENE UYARISI</div>
          <div class="kpi-val">{{ vizeAlertCount }}</div>
          <div class="kpi-sub">30 Günden Az / Süresi Geçmiş</div>
        </div>
        <div class="kpi-card kpi-amber">
          <div class="kpi-head">TRAFİK SİGORTASI UYARISI</div>
          <div class="kpi-val">{{ insuranceAlertCount }}</div>
          <div class="kpi-sub">Bitimine Yaklaşan / Geçen</div>
        </div>
        <div class="kpi-card kpi-purple">
          <div class="kpi-head">KASKO BİTİŞ UYARISI</div>
          <div class="kpi-val">{{ cascoAlertCount }}</div>
          <div class="kpi-sub">Bitimine Yaklaşan / Geçen</div>
        </div>
      </div>

      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr>
                <th>Plaka (Tıkla ➔ 52 Bilgi)</th>
                <th>Marka / Model</th>
                <th>Birim & Sorumlu</th>
                <th>Vize Bitiş Tarihi & Kalan</th>
                <th>Trafik Sigortası Bitiş & Kalan</th>
                <th>Kasko Bitiş & Kalan</th>
                <th v-if="canManageVehicles">Hızlı Vize Yenile</th>
                <th>Ayrı Sorgu</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="v in vehiclesSortedByVize" :key="v.id">
                <td><strong class="plate-badge" @click="$emit('open-vehicle-52', v)">{{ v.plate }}</strong></td>
                <td>{{ v.brand }} {{ v.model }}</td>
                <td>{{ v.unit }} ({{ v.responsible || '-' }})</td>
                <td>
                  <span class="font-mono">{{ v.vizeDate || v.inspection || '-' }}</span>
                  <span :class="['vize-badge', getDateAlertInfo(v.vizeDate || v.inspection).level]" style="margin-left:6px;">
                    {{ getDateAlertInfo(v.vizeDate || v.inspection).text }}
                  </span>
                </td>
                <td>
                  <span class="font-mono">{{ v.insurance || '-' }}</span>
                  <span :class="['vize-badge', getDateAlertInfo(v.insurance).level]" style="margin-left:6px;">
                    {{ getDateAlertInfo(v.insurance).text }}
                  </span>
                </td>
                <td>
                  <span class="font-mono">{{ v.casco || '-' }}</span>
                  <span :class="['vize-badge', getDateAlertInfo(v.casco).level]" style="margin-left:6px;">
                    {{ getDateAlertInfo(v.casco).text }}
                  </span>
                </td>
                <td v-if="canManageVehicles">
                  <div class="vize-quick-update">
                    <input type="date" :value="v.vizeDate || v.inspection" @change="quickUpdateVize(v, $event.target.value)" class="date-mini" />
                    <button class="btn-teal btn-sm" @click="extendVizeOneYear(v)">+1 Yıl</button>
                  </div>
                </td>
                <td>
                  <div class="row-actions">
                    <button class="btn-primary btn-xs" @click="$emit('open-vehicle-52', v)">📋 52 Bilgi</button>
                    <button class="btn-teal btn-xs" @click="$emit('open-plate-360', v.plate)">🔎 360°</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 4. YETKİLİ BİLDİRİM & RAPOR GÜNCELLEME (OKUNDU / OKUNMADI TİKLİ)        -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'notifications' && canManageVehicles" class="page-section fade-in">
      <div class="toolbar-card justify-between">
        <div>
          <h3>🔔 Rapor ve Saha Değişiklik Bildirimleri (Okundu / Okunmadı Kontrolü)</h3>
        </div>
        <div class="action-buttons">
          <select v-model="notifFilter" class="ctrl-select">
            <option value="ALL">Tüm Bildirimler ({{ notifications.length }})</option>
            <option value="UNREAD">🔴 Sadece Okunmamışlar ({{ unreadNotificationsCount }})</option>
            <option value="READ">✅ Okunmuşlar</option>
          </select>
          <button class="btn-primary" @click="markAllNotificationsRead">
            <i class="fas fa-check-double"></i> Tümünü Okundu İşaretle
          </button>
        </div>
      </div>

      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr>
                <th>Okundu / Okunmadı Tiki</th>
                <th>Tarih / Saat</th>
                <th>İşlemi Yapan Kullanıcı</th>
                <th>Kategori</th>
                <th>İlgili Plaka</th>
                <th>Değişiklik Başlığı & Detayı</th>
                <th>Okuyan Yetkili</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="n in filteredNotifications" :key="n.id" :class="{ 'row-unread': !n.is_read }">
                <td>
                  <button :class="['tick-btn', n.is_read ? 'read' : 'unread']" @click="toggleNotificationRead(n)">
                    <i :class="n.is_read ? 'fas fa-check-square' : 'far fa-square'"></i>
                    {{ n.is_read ? 'Okundu' : 'Okunmadı' }}
                  </button>
                </td>
                <td class="font-mono">{{ n.timestamp }}</td>
                <td><strong>{{ n.actor_user }}</strong> <small class="block-sub">{{ n.actor_role }}</small></td>
                <td><span class="pill pill-rent">{{ n.category }}</span></td>
                <td>
                  <strong v-if="n.plate" class="plate-badge" @click="$emit('open-plate-52', n.plate)">{{ n.plate }}</strong>
                  <span v-else>-</span>
                </td>
                <td>
                  <strong>{{ n.title }}</strong>
                  <small class="block-sub">{{ n.details }}</small>
                </td>
                <td>
                  <span v-if="n.is_read" class="text-muted">✅ {{ n.read_by }} ({{ n.read_at }})</span>
                  <span v-else class="warn-badge warning">İnceleme Bekliyor</span>
                </td>
              </tr>
              <tr v-if="filteredNotifications.length === 0">
                <td colspan="7" class="empty-row">Gösterilecek bildirim bulunmuyor.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 5. KULLANICI ONAY & İSİM DOĞRULAMALI YETKİ YÖNETİMİ                     -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'users' && canManageVehicles" class="page-section fade-in">
      <div class="toolbar-card">
        <div style="width: 100%;">
          <h3 style="margin-bottom: 8px;">👥 Doğrudan Yeni Kullanıcı Ekle (İsim Doğrulama Güvenlikli)</h3>
          <div class="form-grid-4">
            <div class="form-group">
              <label>Ad Soyad *</label>
              <input type="text" v-model="directUserForm.full_name" placeholder="Örn: Hakan Çetin" />
            </div>
            <div class="form-group">
              <label>Güvenlik: Kişinin Adını Tekrar Yazın *</label>
              <input type="text" v-model="directUserForm.confirm_full_name" placeholder="Onay için Ad Soyad tekrar" />
            </div>
            <div class="form-group">
              <label>Kullanıcı Adı *</label>
              <input type="text" v-model="directUserForm.username" placeholder="hakan.cetin" />
            </div>
            <div class="form-group">
              <label>Şifre *</label>
              <input type="password" v-model="directUserForm.password" placeholder="En az 4 karakter" />
            </div>
            <div class="form-group">
              <label>E-Posta Adresi</label>
              <input type="email" v-model="directUserForm.email" placeholder="hakan@muski.gov.tr" />
            </div>
            <div class="form-group">
              <label>Telefon Numarası</label>
              <input type="text" v-model="directUserForm.phone" placeholder="0532..." />
            </div>
            <div class="form-group">
              <label>Birim / Müdürlük</label>
              <input type="text" v-model="directUserForm.unit" placeholder="Örn: Fethiye Şube" />
            </div>
            <div class="form-group">
              <label>Yetki Seviyesi</label>
              <select v-model="directUserForm.role">
                <option value="personel">Personel (Saha & Zimmetli Araç)</option>
                <option value="yetkili">Yetkili (Filo & Onay Yöneticisi)</option>
                <option v-if="isAdmin" value="admin">Admin (Geliştirici / Tam Yetki)</option>
              </select>
            </div>
          </div>
          <div class="mt-2" style="display:flex; justify-content:flex-end;">
            <button class="btn-primary" @click="handleCreateDirectUser">
              <i class="fas fa-user-shield"></i> İsim Doğrulaması İle Hesabı Oluştur
            </button>
          </div>
        </div>
      </div>

      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr>
                <th>Fotoğraf</th>
                <th>Ad Soyad & Unvan</th>
                <th>Kullanıcı Adı</th>
                <th>E-Posta (Yetkili Görür)</th>
                <th>Telefon (Yetkili Görür)</th>
                <th>Birim</th>
                <th>Onay Durumu</th>
                <th>Yetki Grubu</th>
                <th>Güvenlikli Onay / Yetki Değiştir</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="u in usersList" :key="u.id">
                <td>
                  <img v-if="u.photo" :src="u.photo" class="table-thumb" />
                  <div v-else class="user-avatar" :class="u.role">{{ (u.full_name || 'U').slice(0,2).toUpperCase() }}</div>
                </td>
                <td><strong>{{ u.full_name }}</strong><small class="block-sub">{{ u.title }}</small></td>
                <td class="font-mono">{{ u.username }}</td>
                <td class="font-mono">{{ u.email || '-' }}</td>
                <td class="font-mono font-bold">{{ u.phone || '-' }}</td>
                <td>{{ u.unit }}</td>
                <td>
                  <span :class="['warn-badge', u.approval_status === 'Approved' ? 'normal' : (u.approval_status === 'Pending' ? 'warning' : 'danger')]">
                    {{ u.approval_status === 'Approved' ? 'ONAYLI (' + u.approved_by + ')' : (u.approval_status === 'Pending' ? 'ONAY BEKLİYOR' : 'REDDEDİLDİ') }}
                  </span>
                </td>
                <td><span class="pill pill-rent">{{ u.role.toUpperCase() }}</span></td>
                <td>
                  <button class="btn-amber btn-sm" @click="$emit('open-user-approval', u)">
                    <i class="fas fa-user-check"></i> {{ u.approval_status === 'Pending' ? 'Onayla / Yetki Ver' : 'Yetki Değiştir' }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 6. ARAÇ YÖNETİMİ & TOPLU EXCEL AKTARIMI                                 -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'vehicles'" class="page-section fade-in">
      <div class="toolbar-card justify-between">
        <div class="search-box" style="max-width: 420px;">
          <i class="fas fa-search"></i>
          <input type="text" v-model="vehicleSearch" placeholder="Plaka, Şasi No, Motor No, Lastik, Sorumlu Personel ara..." />
        </div>
        <div class="action-buttons">
          <button class="btn-primary" v-if="canManageVehicles" @click="$emit('open-vehicle-form', null)">+ YENİ ARAÇ KARTI</button>
          <button class="btn-success" v-if="canManageVehicles" @click="bulkVehicleInput?.click()">📥 EXCEL (.XLSX / .CSV) TOPLU YÜKLE</button>
          <button class="btn-teal" v-if="canManageVehicles" @click="downloadVehicleTemplateXLSX">📄 ÖRNEK ŞABLON (.XLSX)</button>
          <button class="btn-outline" @click="exportAllVehiclesXLSX">📤 TÜMÜNÜ EXCEL (.XLSX) İNDİR</button>
        </div>
      </div>

      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr>
                <th>Resim</th>
                <th>Plaka (Tıkla ➔ 52 Bilgi)</th>
                <th>Mülkiyet</th>
                <th>Birim & Sorumlu</th>
                <th>Marka / Model / Yıl</th>
                <th>Motor Hacmi & Güç</th>
                <th>Lastik & Vites</th>
                <th>Güncel KM</th>
                <th>Durum</th>
                <th>Ayrı Sorgu & İşlem Butonları</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="v in filteredInventoryVehicles" :key="v.id" @dblclick="$emit('open-vehicle-52', v)">
                <td><img :src="getVehicleImageSrc(v)" class="table-thumb" @click.stop="$emit('open-vehicle-52', v)" /></td>
                <td><strong class="plate-badge" @click.stop="$emit('open-vehicle-52', v)">{{ v.plate }}</strong></td>
                <td><span :class="['pill', v.ownership === 'Resmî' ? 'pill-official' : 'pill-rent']">{{ v.ownership }}</span></td>
                <td><strong>{{ v.unit }}</strong> <small class="block-sub">{{ v.responsible || '-' }}</small></td>
                <td>{{ v.brand }} {{ v.model }} ({{ v.year }})</td>
                <td>{{ getSpecVal(v, 'engineSize') }} cc • {{ getSpecVal(v, 'power') }}</td>
                <td>{{ getSpecVal(v, 'tire') }} • {{ getSpecVal(v, 'transmission') }}</td>
                <td class="font-mono font-bold">{{ formatNumber(v.km) }} km</td>
                <td><span :class="['status-dot', statusClass(v.status)]">{{ v.status }}</span></td>
                <td>
                  <div class="row-actions">
                    <button class="btn-primary btn-xs" @click.stop="$emit('open-vehicle-52', v)">📋 52 Bilgi</button>
                    <button class="btn-teal btn-xs" @click.stop="$emit('open-plate-360', v.plate)">🔎 360° Sorgu</button>
                    <button class="act-btn edit" v-if="canManageVehicles || isUserResponsible(v)" @click.stop="$emit('open-vehicle-form', v)" title="Düzenle"><i class="fas fa-pen"></i></button>
                    <button class="act-btn passive" v-if="canDelete" @click.stop="$emit('open-secure-delete', v)" title="Plaka Doğrulamalı Sil"><i class="fas fa-trash-alt"></i></button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 7. DİĞER 9 OPERASYONEL MODÜL (ARIZA, KAZA, MUAYENE, BAKIM VB.)          -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'module' && currentModule && currentModuleKey !== 'fuel'" class="page-section fade-in">
      <div class="toolbar-card justify-between">
        <div class="search-box" style="max-width: 380px;">
          <i class="fas fa-search"></i>
          <input type="text" v-model="moduleSearch" :placeholder="`${currentModule.title} içinde plaka, tarih veya detay ara...`" />
        </div>
        <div class="action-buttons">
          <button class="btn-teal" v-if="canEditOperations" @click="$emit('open-module-form')">
            ➕ YENİ {{ currentModule.title.toUpperCase() }} KAYDI EKLE
          </button>
          <button class="btn-success" v-if="canManageVehicles" @click="moduleFileInput?.click()">
            📥 EXCEL (.XLSX) YÜKLE
          </button>
          <button class="btn-primary" @click="exportModuleXLSX(currentModuleKey)">
            📤 EXCEL (.XLSX) RAPORU İNDİR
          </button>
        </div>
      </div>

      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr>
                <th>#ID</th>
                <th v-for="f in currentModule.fields" :key="f">{{ f }}</th>
                <th>Kaydeden</th>
                <th>Ayrı Sorgu / İşlem</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rec in filteredModuleRecords" :key="rec.id">
                <td class="font-mono">#{{ rec.id }}</td>
                <td v-for="f in currentModule.fields" :key="f">
                  <strong v-if="f === 'Plaka'" class="plate-badge" @click="$emit('open-plate-52', rec[f])" title="52 Bilgi Kartını Aç">
                    {{ rec[f] }}
                  </strong>
                  <span v-else>{{ rec[f] || '-' }}</span>
                </td>
                <td><small>{{ rec._created_by || 'Sistem' }}</small></td>
                <td>
                  <div class="row-actions">
                    <button v-if="rec['Plaka']" class="btn-primary btn-xs" @click="$emit('open-plate-52', rec['Plaka'])">📋 52 Bilgi</button>
                    <button v-if="rec['Plaka']" class="btn-teal btn-xs" @click="$emit('open-plate-360', rec['Plaka'])">🔎 360°</button>
                    <button v-if="canDelete" class="act-btn passive" @click="deleteModuleRecord(rec.id)" title="Kaydı Sil"><i class="fas fa-trash"></i></button>
                  </div>
                </td>
              </tr>
              <tr v-if="filteredModuleRecords.length === 0">
                <td :colspan="currentModule.fields.length + 3" class="empty-row">Bu modülde henüz kayıt bulunmuyor.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 8. TÜM RAPORLAR MERKEZİ (.XLSX)                                         -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'reports'" class="page-section fade-in">
      <div class="reports-grid">
        <div class="report-box master">
          <div class="r-icon">📋</div>
          <h3>52 Sütunlu Ana Filo Teknik Raporu (.xlsx)</h3>
          <p>Motor hacmi, lastik ebatı, şasi no, vize, kasko ve sigorta dahil 52 bilginin tamamını içeren Excel çalışma kitabı.</p>
          <button class="btn-primary w-full" @click="exportAllVehiclesXLSX">📥 52 Bilgi Excel (.xlsx) İndir</button>
        </div>
        <div class="report-box master">
          <div class="r-icon">🛣️</div>
          <h3>Günlük İlk/Son KM Hareket Raporu (.xlsx)</h3>
          <p>Araçların gün içerisinde aldığı ilk ve son KM düzenlemelerini ve günlük KM farklarını içeren Excel raporu.</p>
          <button class="btn-success w-full" @click="exportDailyKmXLSX">📥 Günlük KM Excel (.xlsx) İndir</button>
        </div>
        <div class="report-box master">
          <div class="r-icon">📈</div>
          <h3>Finansal Analiz & 1-2 Yıllık Tahmin Raporu (.xlsx)</h3>
          <p>Arıza kategorileri, yakıt, kira ve önümüzdeki 1-2 yıllık tahmini bütçe projeksiyonlarını içeren Excel raporu.</p>
          <button class="btn-teal w-full" @click="$emit('export-financial')">📥 Finansal Analiz (.xlsx) İndir</button>
        </div>
        <div class="report-box" v-for="(mod, key) in MODULES" :key="key">
          <div class="r-icon">{{ mod.icon }}</div>
          <h3>{{ mod.title }} Raporu (.xlsx)</h3>
          <p>Sistemde kayıtlı {{ (moduleRecords[key] || []).length }} adet işlemin detaylı Excel (.xlsx) tablosu.</p>
          <button class="btn-outline w-full" @click="exportModuleXLSX(key)">📤 {{ mod.title }} (.xlsx) İndir</button>
        </div>
      </div>
    </section>

    <!-- ======================================================================= -->
    <!-- 9. SİSTEM DENETİM İZİ (SADECE ADMİN)                                    -->
    <!-- ======================================================================= -->
    <section v-if="activePage === 'audit' && isAdmin" class="page-section fade-in">
      <div class="table-card">
        <div class="table-scroll">
          <table class="muski-table">
            <thead>
              <tr><th>Tarih / Saat</th><th>Kullanıcı</th><th>İşlem Türü</th><th>Detay</th></tr>
            </thead>
            <tbody>
              <tr v-for="(log, idx) in auditLogs" :key="idx">
                <td class="font-mono">{{ log.timestamp }}</td>
                <td><strong>{{ log.user }}</strong></td>
                <td><span class="pill pill-official">{{ log.action }}</span></td>
                <td>{{ log.details }}</td>
              </tr>
              <tr v-if="auditLogs.length === 0">
                <td colspan="4" class="empty-row">Denetim kaydı bulunmuyor.</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- GİZLİ EXCEL DOSYA YÜKLEYİCİLERİ -->
    <input type="file" ref="bulkVehicleInput" accept=".xlsx,.xls,.csv" @change="handleBulkVehicleFile" hidden />
    <input type="file" ref="moduleFileInput" accept=".xlsx,.xls,.csv" @change="handleModuleFile" hidden />
  </div>
</template>

<script setup>
import { ref, reactive, computed } from 'vue';
import {
  VEHICLE_FIELDS,
  MODULES,
  normalizeKey,
  normalizeNameStr,
  getSpecVal,
  getVehicleImageSrc,
  getDateAlertInfo,
  statusClass,
  formatNumber,
  downloadRealXLSX,
  parseUploadedSpreadsheet
} from '../utils/fleetConfig.js';

const props = defineProps({
  activePage: { type: String, required: true },
  currentModuleKey: { type: String, required: true },
  vehicles: { type: Array, default: () => [] },
  moduleRecords: { type: Object, required: true },
  dailyKmLogs: { type: Array, default: () => [] },
  notifications: { type: Array, default: () => [] },
  usersList: { type: Array, default: () => [] },
  auditLogs: { type: Array, default: () => [] },
  currentUser: { type: Object, required: true },
  isAdmin: { type: Boolean, default: false },
  canManageVehicles: { type: Boolean, default: false },
  canEditOperations: { type: Boolean, default: false },
  canDelete: { type: Boolean, default: false },
  apiFetch: { type: Function, required: true }
});

const emit = defineEmits([
  'refresh-data',
  'notify',
  'open-vehicle-52',
  'open-plate-52',
  'open-plate-360',
  'open-vehicle-form',
  'open-secure-delete',
  'open-user-approval',
  'open-module-form',
  'export-financial'
]);

const photoUploadPlate = ref('');
const photoSearch = ref('');
const dailyKmPlateFilter = ref('');
const notifFilter = ref('ALL');
const vehicleSearch = ref('');
const moduleSearch = ref('');

const bulkVehicleInput = ref(null);
const moduleFileInput = ref(null);

const directUserForm = reactive({
  full_name: '',
  confirm_full_name: '',
  username: '',
  password: '',
  email: '',
  phone: '',
  unit: 'Merkez',
  role: 'personel'
});

const currentModule = computed(() => MODULES[props.currentModuleKey]);

const isUserResponsible = (v) => {
  return (
    normalizeNameStr(v.responsible) === normalizeNameStr(props.currentUser.full_name) ||
    normalizeNameStr(v.responsible) === normalizeNameStr(props.currentUser.username) ||
    normalizeNameStr(v.unit) === normalizeNameStr(props.currentUser.unit)
  );
};

// FOTOĞRAF GALERİSİ
const filteredPhotoVehicles = computed(() => {
  const q = photoSearch.value.trim().toLowerCase();
  if (!q) return props.vehicles;
  return props.vehicles.filter(v =>
    [v.plate, v.brand, v.model, v.unit, v.responsible].some(val => String(val || '').toLowerCase().includes(q))
  );
});

const handleQuickPhotoUpload = (e) => {
  const file = e.target.files?.[0];
  if (!file || !photoUploadPlate.value) {
    emit('notify', '❌ Lütfen önce listeden bir plaka seçin!', 'error');
    return;
  }
  const reader = new FileReader();
  reader.onload = async () => {
    const target = props.vehicles.find(v => v.plate === photoUploadPlate.value);
    if (target) {
      try {
        await props.apiFetch('/vehicles/save', {
          method: 'POST',
          body: JSON.stringify({ ...target, photo: reader.result })
        });
        emit('notify', `📷 ${target.plate} fotoğrafı güncellendi!`);
        emit('refresh-data');
      } catch (err) {
        emit('notify', `❌ ${err.message}`, 'error');
      }
    }
  };
  reader.readAsDataURL(file);
  e.target.value = '';
};

// GÜNLÜK KM
const filteredDailyKmLogs = computed(() => {
  const q = dailyKmPlateFilter.value.trim().toLowerCase();
  if (!q) return props.dailyKmLogs;
  return props.dailyKmLogs.filter(l =>
    l.plate.toLowerCase().includes(q) || l.date_str.includes(q) || String(l.last_editor || '').toLowerCase().includes(q)
  );
});

const exportDailyKmXLSX = () => {
  const headers = ["Tarih", "Plaka", "İlk Saat", "İlk KM", "İlk Düzenleyen", "Son Saat", "Son KM", "Son Düzenleyen", "Günlük Alınan KM"];
  const rows = filteredDailyKmLogs.value.map(l => [
    l.date_str, l.plate, l.first_edit_time, l.first_km, l.first_editor, l.last_edit_time, l.last_km, l.last_editor, l.daily_km_diff
  ]);
  downloadRealXLSX(`MUSKI_Gunluk_KM_Raporu_${new Date().toISOString().slice(0, 10)}.xlsx`, "Gunluk_KM", headers, rows);
  emit('notify', '🛣️ Günlük KM raporu Excel (.xlsx) olarak indirildi.');
};

// VİZE / KASKO / SİGORTA
const vizeAlertCount = computed(() => props.vehicles.filter(v => { const d = getDateAlertInfo(v.vizeDate || v.inspection).days; return d !== null && d <= 30; }).length);
const insuranceAlertCount = computed(() => props.vehicles.filter(v => { const d = getDateAlertInfo(v.insurance).days; return d !== null && d <= 30; }).length);
const cascoAlertCount = computed(() => props.vehicles.filter(v => { const d = getDateAlertInfo(v.casco).days; return d !== null && d <= 30; }).length);

const vehiclesSortedByVize = computed(() => {
  return [...props.vehicles].sort((a, b) =>
    (getDateAlertInfo(a.vizeDate || a.inspection).days ?? 9999) - (getDateAlertInfo(b.vizeDate || b.inspection).days ?? 9999)
  );
});

const quickUpdateVize = async (v, newDate) => {
  if (!newDate) return;
  try {
    await props.apiFetch('/vehicles/save', {
      method: 'POST',
      body: JSON.stringify({ ...v, vizeDate: newDate, inspection: newDate })
    });
    emit('notify', `🗓️ ${v.plate} vize tarihi güncellendi.`);
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const extendVizeOneYear = (v) => {
  const base = v.vizeDate || v.inspection || new Date().toISOString().slice(0, 10);
  const d = new Date(base);
  const now = new Date();
  if (isNaN(d.getTime()) || d < now) {
    now.setFullYear(now.getFullYear() + 1);
    quickUpdateVize(v, now.toISOString().slice(0, 10));
  } else {
    d.setFullYear(d.getFullYear() + 1);
    quickUpdateVize(v, d.toISOString().slice(0, 10));
  }
};

// BİLDİRİMLER
const unreadNotificationsCount = computed(() => props.notifications.filter(n => !n.is_read).length);
const filteredNotifications = computed(() => {
  if (notifFilter.value === 'UNREAD') return props.notifications.filter(n => !n.is_read);
  if (notifFilter.value === 'READ') return props.notifications.filter(n => n.is_read);
  return props.notifications;
});

const toggleNotificationRead = async (n) => {
  try {
    await props.apiFetch(`/notifications/${n.id}/toggle-read`, { method: 'POST' });
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const markAllNotificationsRead = async () => {
  try {
    await props.apiFetch('/notifications/mark-all-read', { method: 'POST' });
    emit('notify', '✅ Tüm bildirimler okundu olarak işaretlendi.');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

// KULLANICI DOĞRUDAN EKLEME
const handleCreateDirectUser = async () => {
  try {
    const res = await props.apiFetch('/users/create-direct', {
      method: 'POST',
      body: JSON.stringify(directUserForm)
    });
    emit('notify', `✅ ${res.message}`);
    Object.keys(directUserForm).forEach(k => { if (k !== 'role' && k !== 'unit') directUserForm[k] = ''; });
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

// ARAÇ ENVANTERİ & TOPLU EXCEL
const filteredInventoryVehicles = computed(() => {
  const q = vehicleSearch.value.trim().toLowerCase();
  if (!q) return props.vehicles;
  return props.vehicles.filter(v =>
    VEHICLE_FIELDS.some(f => String(getSpecVal(v, f.key)).toLowerCase().includes(q))
  );
});

const exportAllVehiclesXLSX = () => {
  const headers = VEHICLE_FIELDS.map(f => f.label);
  const rows = props.vehicles.map(v =>
    VEHICLE_FIELDS.map(f => f.key === 'photo' ? (v.photo ? 'VAR' : '') : getSpecVal(v, f.key))
  );
  downloadRealXLSX(`MUSKI_52_Bilgi_Filo_Envanter_${new Date().toISOString().slice(0, 10)}.xlsx`, "52_Bilgi_Envanter", headers, rows);
  emit('notify', '📊 52 Sütunlu Araç Envanteri Excel (.xlsx) olarak indirildi.');
};

const downloadVehicleTemplateXLSX = () => {
  const headers = VEHICLE_FIELDS.map(f => f.label);
  const sample = props.vehicles[0] || { plate: "48 MUS 001", ownership: "Resmî", unit: "Merkez", status: "Aktif" };
  const rows = [VEHICLE_FIELDS.map(f => getSpecVal(sample, f.key))];
  downloadRealXLSX("MUSKI_1000_Arac_52_Bilgi_Sablonu.xlsx", "Sablon", headers, rows);
  emit('notify', '📄 52 Sütunlu Örnek Araç Excel (.xlsx) Şablonu indirildi.');
};

const handleBulkVehicleFile = async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    const rawRows = await parseUploadedSpreadsheet(file);
    const mappedRows = rawRows.map(row => {
      const normRow = {};
      Object.entries(row).forEach(([k, v]) => { normRow[normalizeKey(k)] = v; });
      const mapped = {};
      VEHICLE_FIELDS.forEach(f => {
        mapped[f.key] = normRow[normalizeKey(f.label)] || normRow[normalizeKey(f.key)] || '';
      });
      return mapped;
    });
    const res = await props.apiFetch('/vehicles/bulk-upsert', {
      method: 'POST',
      body: JSON.stringify({ rows: mappedRows })
    });
    emit('notify', `📥 Aktarım Tamam! Yeni: ${res.added} | Güncellenen: ${res.updated} | Çift Kayıt İptal: ${res.skipped}`);
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
  e.target.value = '';
};

// DİĞER 9 OPERASYONEL MODÜL
const filteredModuleRecords = computed(() => {
  const list = props.moduleRecords[props.currentModuleKey] || [];
  const q = moduleSearch.value.trim().toLowerCase();
  if (!q) return list;
  return list.filter(r => Object.values(r).some(val => String(val || '').toLowerCase().includes(q)));
});

const deleteModuleRecord = async (id) => {
  try {
    await props.apiFetch(`/modules/${id}`, { method: 'DELETE' });
    emit('notify', '🗑️ Kayıt silindi.');
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
};

const handleModuleFile = async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    const rows = await parseUploadedSpreadsheet(file);
    const res = await props.apiFetch('/modules/bulk-import', {
      method: 'POST',
      body: JSON.stringify({ module_key: props.currentModuleKey, rows })
    });
    emit('notify', `📥 Modül Aktarımı -> Yeni: ${res.added} | Çift Kayıt İptal: ${res.skipped}`);
    emit('refresh-data');
  } catch (err) {
    emit('notify', `❌ ${err.message}`, 'error');
  }
  e.target.value = '';
};

const exportModuleXLSX = (key) => {
  const mod = MODULES[key];
  const rows = (props.moduleRecords[key] || []).map(r => mod.fields.map(f => r[f] || ''));
  downloadRealXLSX(`MUSKI_${key}_Raporu.xlsx`, mod.title, mod.fields, rows);
  emit('notify', `📤 ${mod.title} raporu (.xlsx) indirildi.`);
};
</script>