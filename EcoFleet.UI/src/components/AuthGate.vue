<template>
  <div class="login-screen">
    <div class="login-card fade-in-up">
      <div class="login-brand">
        <div class="brand-logo"><i class="fas fa-water"></i></div>
        <div>
          <h1>MUSKİ <span>KURUMSAL FİLO ERP</span></h1>
          <p>Muğla Su ve Kanalizasyon İdaresi Genel Müdürlüğü</p>
        </div>
      </div>

      <p class="login-intro">
        EcoFleet, kurumunuzun araçlarını tek ekrandan izlemenizi sağlar: araç kartları, arıza ve bakım kayıtları,
        yakıt tüketimi, sigorta ve muayene süreleri ile ihale kayıtları. Hesabınız yoksa kurum yöneticinizden
        davet isteyin ya da yeni hesap başvurusu yapın.
      </p>

      <div class="auth-mode-tabs">
        <button :class="{ active: authTab === 'login' }" @click="authTab = 'login'; loginError = ''; regSuccess = ''">
          <i class="fas fa-sign-in-alt"></i> Kurumsal Giriş
        </button>
        <button :class="{ active: authTab === 'register' }" @click="authTab = 'register'; loginError = ''; regSuccess = ''">
          <i class="fas fa-user-plus"></i> Yeni Hesap Başvurusu (Onaylı)
        </button>
      </div>

      <div v-if="authTab === 'login'" class="login-form">
        <div class="form-group">
          <label><i class="fas fa-id-card"></i> Kullanıcı Adı, E-Posta veya Telefon Numarası</label>
          <input
            type="text"
            v-model="loginForm.identifier"
            placeholder="ornek@muski.gov.tr veya 0532..."
            @keyup.enter="handleLogin"
          />
        </div>
        <div class="form-group mt-2">
          <label><i class="fas fa-building"></i> Kurum Kodu (birden fazla kurum varsa zorunlu)</label>
          <input
            type="text"
            v-model="loginForm.tenant_slug"
            placeholder="Örn: muski"
            @keyup.enter="handleLogin"
          />
        </div>
        <div class="form-group mt-2">
          <label><i class="fas fa-lock"></i> Kurumsal Şifre</label>
          <input
            type="password"
            v-model="loginForm.password"
            placeholder="••••••••••••"
            @keyup.enter="handleLogin"
          />
        </div>
        <div v-if="otpRequired" class="form-group mt-2">
          <label><i class="fas fa-envelope-open-text"></i> E-posta Doğrulama Kodu</label>
          <input type="text" inputmode="numeric" v-model="loginForm.otp" placeholder="6 haneli kod" @keyup.enter="handleLogin" />
        </div>

        <p v-if="loginError" class="login-error"><i class="fas fa-exclamation-triangle"></i> {{ loginError }}</p>

        <button class="btn-primary w-full mt-3" @click="handleLogin" :disabled="authLoading">
          <i class="fas fa-shield-alt"></i> {{ authLoading ? 'Kimlik Doğrulanıyor...' : 'Güvenli Giriş Yap' }}
        </button>
      </div>

      <div v-else class="login-form">
        <div class="form-grid-2">
          <div class="form-group">
            <label>Kurum Kodu *</label>
            <input type="text" v-model="regForm.tenant_slug" placeholder="Kurum yöneticinizin verdiği kod" />
          </div>
          <div class="form-group">
            <label>Ad Soyad *</label>
            <input type="text" v-model="regForm.full_name" placeholder="Örn: Kemalettin Yılmaz" />
          </div>
          <div class="form-group">
            <label>Kullanıcı Adı *</label>
            <input type="text" v-model="regForm.username" placeholder="Örn: kemal.yilmaz" />
          </div>
          <div class="form-group">
            <label>Kurumsal E-Posta *</label>
            <input type="email" v-model="regForm.email" placeholder="isim@muski.gov.tr" />
          </div>
          <div class="form-group">
            <label>Cep Telefonu *</label>
            <input type="text" v-model="regForm.phone" placeholder="0532 000 00 00" />
          </div>
          <div class="form-group">
            <label>Birim / Şube Müdürlüğü *</label>
            <input type="text" v-model="regForm.unit" placeholder="Örn: Bodrum Su ve Kanal İşletme" />
          </div>
          <div class="form-group">
            <label>Görev / Unvan</label>
            <input type="text" v-model="regForm.title" placeholder="Örn: Saha Sorumlusu / Şoför" />
          </div>
          <div class="form-group">
            <label>Şifre Belirleyin *</label>
            <input type="password" v-model="regForm.password" placeholder="En az 4 karakter" />
          </div>
          <div class="form-group">
            <label>Profil Fotoğrafı (Sadece Yetkili Görür)</label>
            <input type="file" accept="image/*" @change="handleRegPhoto" />
          </div>
        </div>

        <p v-if="loginError" class="login-error"><i class="fas fa-exclamation-triangle"></i> {{ loginError }}</p>
        <p v-if="regSuccess" class="reg-success"><i class="fas fa-check-circle"></i> {{ regSuccess }}</p>

        <button class="btn-success w-full mt-3" @click="handleRegister" :disabled="authLoading">
          <i class="fas fa-paper-plane"></i> Kayıt Başvurusunu Yetkili Onayına Gönder
        </button>
      </div>

      <footer class="login-footer">
        <span>Geliştirici: <strong>Ege Sül</strong></span> ·
        <a href="mailto:egesul1881@gmail.com">egesul1881@gmail.com</a>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue';

const props = defineProps({
  apiFetch: { type: Function, required: true }
});

const emit = defineEmits(['login-success']);

const authTab = ref('login');
const authLoading = ref(false);
const loginError = ref('');
const regSuccess = ref('');
const otpRequired = ref(false);

const loginForm = reactive({ identifier: '', password: '', otp: '', tenant_slug: '' });
const regForm = reactive({ tenant_slug: '', full_name: '', username: '', email: '', phone: '', unit: '', title: '', password: '', photo: '' });

const handleLogin = async () => {
  loginError.value = '';
  authLoading.value = true;
  try {
    const res = await props.apiFetch('/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        identifier: loginForm.identifier,
        password: loginForm.password,
        ...(loginForm.tenant_slug.trim() ? { tenant_slug: loginForm.tenant_slug.trim() } : {})
      })
    });
    if (res.otp_required) {
      otpRequired.value = true;
      loginError.value = res.message;
      return;
    }
    emit('login-success', res);
  } catch (err) {
    loginError.value = err.message;
  } finally {
    authLoading.value = false;
  }
};

const handleRegPhoto = (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => { regForm.photo = reader.result; };
  reader.readAsDataURL(file);
};

const handleRegister = async () => {
  loginError.value = '';
  regSuccess.value = '';
  authLoading.value = true;
  try {
    const res = await props.apiFetch('/auth/register', {
      method: 'POST',
      body: JSON.stringify(regForm)
    });
    regSuccess.value = res.message;
    // Kurum kodu kalır; diğer alanlar temizlenir
    Object.keys(regForm).forEach(k => { if (k !== 'tenant_slug') regForm[k] = ''; });
  } catch (err) {
    loginError.value = err.message;
  } finally {
    authLoading.value = false;
  }
};
</script>