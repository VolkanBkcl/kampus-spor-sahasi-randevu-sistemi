/* Fırat Üniversitesi · Kampüs Spor Sahası Randevu Sistemi — istemci */
'use strict';

const API = '/api';
const TZ = 'Europe/Istanbul';

const state = {
  token: localStorage.getItem('token'),
  user: null,
  fields: [],
  pendingEmail: null,
  config: { demo_mode: false, max_active_per_week: 2, cancel_min_hours: 6, max_days_ahead: 14 },
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const esc = (s) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const hhmm = (t) => (t || '').slice(0, 5);

function todayISO() {
  // Türkiye saatine göre bugünün tarihi (YYYY-MM-DD)
  return new Intl.DateTimeFormat('en-CA', { timeZone: TZ }).format(new Date());
}

function addDays(iso, n) {
  const d = new Date(iso + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

function fmtDate(iso, opts = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) {
  return new Date(iso + 'T12:00:00Z').toLocaleDateString('tr-TR', { ...opts, timeZone: 'UTC' });
}

const FIELD_TYPE = { basketbol: 'Basketbol', futbol: 'Futbol', tenis: 'Tenis', voleybol: 'Voleybol', plaj_voleybolu: 'Plaj Voleybolu', halisaha: 'Halı Saha' };
const STATUS = {
  pending: { label: 'Onay Bekliyor', cls: 'bg-amber-100 text-amber-800' },
  approved: { label: 'Onaylandı', cls: 'bg-emerald-100 text-emerald-800' },
  rejected: { label: 'Reddedildi', cls: 'bg-rose-100 text-rose-800' },
  cancelled: { label: 'İptal Edildi', cls: 'bg-stone-200 text-stone-700' },
};
const badge = (s) => `<span class="badge ${STATUS[s]?.cls || ''}">${STATUS[s]?.label || s}</span>`;

/* ---------------- API ---------------- */
async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let res;
  try {
    res = await fetch(API + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error('Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin.');
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && state.token) {
      logout(false);
    }
    const msg = typeof data.detail === 'string' ? data.detail : defaultError(res.status);
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

function defaultError(status) {
  return (
    { 400: 'İstek geçersiz.', 401: 'Oturum açmanız gerekiyor.', 403: 'Bu işlem için yetkiniz yok.', 404: 'Kayıt bulunamadı.', 409: 'Çakışma: işlem gerçekleştirilemedi.' }[status] ||
    'Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.'
  );
}

/* ---------------- Toast ---------------- */
function toast(message, type = 'success') {
  const styles = {
    success: 'bg-emerald-600',
    error: 'bg-rose-600',
    warning: 'bg-amber-500',
    info: 'bg-bordo-700',
  };
  const el = document.createElement('div');
  el.className = `toast-enter ${styles[type]} text-white text-sm rounded-lg shadow-lg px-4 py-3 flex items-start gap-3`;
  el.innerHTML = `<span class="flex-1">${esc(message)}</span><button class="opacity-70 hover:opacity-100">✕</button>`;
  el.querySelector('button').onclick = () => el.remove();
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), type === 'error' ? 6000 : 4000);
}

/* ---------------- Modal ---------------- */
function openModal({ title, body, okText = 'Onayla', okClass = '', onOk, showCancel = true }) {
  $('#modalCancel').hidden = !showCancel;
  $('#modalTitle').textContent = title;
  $('#modalBody').innerHTML = body;
  const ok = $('#modalOk');
  ok.textContent = okText;
  ok.className = 'btn-primary ' + okClass;
  ok.disabled = false;
  ok.onclick = async () => {
    ok.disabled = true;
    try {
      const close = await onOk();
      if (close !== false) closeModal();
    } finally {
      ok.disabled = false;
    }
  };
  $('#modal').hidden = false;
  setTimeout(() => $('#modalBody input, #modalBody textarea')?.focus(), 50);
}
function closeModal() {
  $('#modal').hidden = true;
}
$('#modalCancel').onclick = closeModal;
$('#modal').addEventListener('click', (e) => e.target.id === 'modal' && closeModal());
document.addEventListener('keydown', (e) => e.key === 'Escape' && closeModal());

/* ---------------- Görünümler ---------------- */
function showView(name) {
  $$('.view').forEach((v) => (v.hidden = v.id !== `view-${name}`));
  $$('.tab').forEach((t) => t.classList.toggle('tab-active', t.dataset.view === name));
  if (name === 'calendar') loadSlots();
  if (name === 'my') loadMy();
  if (name === 'admin') loadAdmin();
  if (name !== 'auth') location.hash = name;
}

$$('.tab').forEach((t) => (t.onclick = () => showView(t.dataset.view)));

function renderShell() {
  const logged = !!state.user;
  $('#userBox').hidden = !logged;
  $('#tabs').hidden = !logged;
  if (!logged) return showView('auth');
  $('#userName').textContent = state.user.full_name;
  $('#userRole').textContent = state.user.role === 'admin' ? 'SKS Yetkilisi' : `Öğrenci · ${state.user.student_number}`;
  $$('.tab[data-role]').forEach((t) => (t.hidden = t.dataset.role !== state.user.role));
  const wanted = location.hash.slice(1);
  const allowed = ['calendar', state.user.role === 'admin' ? 'admin' : 'my'];
  showView(allowed.includes(wanted) ? wanted : state.user.role === 'admin' ? 'admin' : 'calendar');
}

/* ---------------- Auth ---------------- */
function setAuthTab(which) {
  $$('.auth-tab').forEach((b) => b.classList.toggle('active', b.dataset.auth === which));
  $('#loginForm').hidden = which !== 'login';
  $('#registerForm').hidden = which !== 'register';
  $('#verifyForm').hidden = which !== 'verify';
}
$$('.auth-tab').forEach((b) => (b.onclick = () => setAuthTab(b.dataset.auth)));

function formData(form) {
  return Object.fromEntries(new FormData(form).entries());
}

async function withBusy(form, fn) {
  const btn = form.querySelector('button[type=submit], button:not([type])');
  btn.disabled = true;
  try {
    await fn();
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

function onLoggedIn(data) {
  state.token = data.access_token;
  state.user = data.user;
  localStorage.setItem('token', state.token);
  toast(`Hoş geldiniz, ${data.user.full_name}!`);
  init();
}

$('#loginForm').onsubmit = (e) => {
  e.preventDefault();
  const form = e.target;
  withBusy(form, async () => {
    const body = formData(form);
    try {
      onLoggedIn(await api('/auth/login', { method: 'POST', body }));
      form.reset();
    } catch (err) {
      if (err.status === 403) {
        state.pendingEmail = body.email.toLowerCase();
        $('#verifyEmail').textContent = state.pendingEmail;
        $('#demoCode').textContent = 'Kodunuzu bulamıyorsanız "Kayıt Ol" sekmesinden aynı bilgilerle tekrar kayıt olarak yeni kod alabilirsiniz.';
        setAuthTab('verify');
      }
      throw err;
    }
  });
};

$('#registerForm').onsubmit = (e) => {
  e.preventDefault();
  const form = e.target;
  withBusy(form, async () => {
    const body = formData(form);
    body.kvkk_accepted = form.kvkk_accepted.checked;
    const data = await api('/auth/register', { method: 'POST', body });
    state.pendingEmail = data.email;
    $('#verifyEmail').textContent = data.email;
    $('#demoCode').innerHTML = data.verification_code
      ? `<b>Demo modu:</b> Gerçek e-posta gönderilmez. Doğrulama kodunuz: <b class="text-base tracking-widest">${esc(data.verification_code)}</b>`
      : 'Kod birkaç dakika içinde ulaşmazsa gereksiz (spam) klasörünü kontrol edin veya aynı bilgilerle tekrar kayıt olarak yeni kod isteyin.';
    form.reset();
    setAuthTab('verify');
    toast(data.message, 'info');
  });
};

$('#verifyForm').onsubmit = (e) => {
  e.preventDefault();
  const form = e.target;
  withBusy(form, async () => {
    const data = await api('/auth/verify', { method: 'POST', body: { email: state.pendingEmail, code: formData(form).code.trim() } });
    form.reset();
    onLoggedIn(data);
  });
};

function logout(showMsg = true) {
  state.token = null;
  state.user = null;
  localStorage.removeItem('token');
  location.hash = '';
  if (showMsg) toast('Oturum kapatıldı.', 'info');
  else toast('Oturumunuz sona erdi, lütfen tekrar giriş yapın.', 'warning');
  setAuthTab('login');
  renderShell();
}
$('#logoutBtn').onclick = () => logout();

/* ---------------- Saha takvimi ---------------- */
const SLOT_STYLE = {
  available: { cls: 'slot-available bg-emerald-50 border-emerald-300 text-emerald-900 cursor-pointer', dot: 'bg-emerald-500', label: 'Müsait' },
  pending: { cls: 'bg-amber-50 border-amber-300 text-amber-900', dot: 'bg-amber-400', label: 'Onay Bekliyor' },
  approved: { cls: 'bg-rose-50 border-rose-300 text-rose-900', dot: 'bg-rose-500', label: 'Dolu' },
  blocked: { cls: 'bg-stone-100 border-stone-300 text-stone-500', dot: 'bg-stone-400', label: 'Kapalı' },
  past: { cls: 'bg-stone-100 border-stone-200 text-stone-400', dot: 'bg-stone-300', label: 'Geçmiş' },
};

async function loadFields() {
  state.fields = await api('/fields');
  // Sahalar spor türüne göre gruplanır (ör. Basketbol: 8 saha)
  const opts = Object.keys(FIELD_TYPE)
    .map((type) => {
      const list = state.fields.filter((f) => f.type === type);
      if (!list.length) return '';
      return `<optgroup label="${FIELD_TYPE[type]}">${list.map((f) => `<option value="${f.id}">${esc(f.name)}</option>`).join('')}</optgroup>`;
    })
    .join('');
  const prev = $('#fieldSelect').value;
  $('#fieldSelect').innerHTML = opts;
  if (prev) $('#fieldSelect').value = prev;
  $('#blockField').innerHTML = opts;
  fillHourSelects();
}

function fillHourSelects() {
  const f = state.fields.find((x) => String(x.id) === $('#blockField').value) || state.fields[0];
  if (!f) return;
  const open = parseInt(f.open_hour), close = parseInt(f.close_hour);
  const [startSel, endSel] = $$('.hour-select');
  const h = (n) => `${String(n).padStart(2, '0')}:00`;
  startSel.innerHTML = Array.from({ length: close - open }, (_, i) => `<option>${h(open + i)}</option>`).join('');
  endSel.innerHTML = Array.from({ length: close - open }, (_, i) => `<option>${h(open + i + 1)}</option>`).join('');
  endSel.selectedIndex = Math.min(3, endSel.options.length - 1);
}
$('#blockField').onchange = fillHourSelects;

let slotReq = 0;
async function loadSlots() {
  const fieldId = $('#fieldSelect').value;
  const date = $('#dateInput').value;
  if (!fieldId || !date) return;
  const reqId = ++slotReq;
  $('#slotGrid').innerHTML = `<div class="col-span-full text-sm text-stone-400 py-10 text-center">Yükleniyor…</div>`;
  try {
    const data = await api(`/fields/${fieldId}/slots?date=${date}`);
    if (reqId !== slotReq) return;
    const f = data.field;
    $('#fieldInfo').innerHTML = `<b class="text-stone-700">${esc(f.name)}</b> · ${fmtDate(date)} · Çalışma saatleri ${hhmm(f.open_hour)}–${hhmm(f.close_hour)} · Kapasite ${f.capacity} kişi`;
    $('#slotGrid').innerHTML = data.slots.map((s) => slotCard(s)).join('');
    $$('#slotGrid [data-start]').forEach((el) => {
      el.onclick = () => askReservation(f, date, el.dataset.start);
      el.onkeydown = (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          askReservation(f, date, el.dataset.start);
        }
      };
    });
  } catch (e) {
    $('#slotGrid').innerHTML = '';
    toast(e.message, 'error');
  }
}

function slotCard(s) {
  const st = SLOT_STYLE[s.status];
  const clickable = s.status === 'available' && state.user?.role === 'student';
  const mine = s.is_mine ? 'ring-2 ring-bordo-600 ring-offset-1' : '';
  const sub = s.is_mine ? 'Sizin randevunuz' : s.reason ? esc(s.reason) : st.label;
  return `
    <div class="slot border rounded-xl p-3 ${st.cls} ${mine} ${clickable ? '' : 'cursor-default'}" ${clickable ? `data-start="${s.start_time}" role="button" tabindex="0"` : ''}>
      <div class="flex items-center justify-between">
        <span class="font-semibold text-base">${hhmm(s.start_time)}</span>
        <i class="w-2.5 h-2.5 rounded-full ${st.dot}"></i>
      </div>
      <div class="text-xs opacity-80">${hhmm(s.start_time)} – ${hhmm(s.end_time)}</div>
      <div class="text-xs font-medium mt-1 truncate" title="${sub}">${sub}</div>
    </div>`;
}

function askReservation(field, date, start) {
  const end = `${String(parseInt(start) + 1).padStart(2, '0')}:00`;
  openModal({
    title: 'Randevu talebi oluştur',
    body: `
      <div class="rounded-lg bg-bordo-50 border border-bordo-100 p-3 text-stone-700">
        <div class="font-semibold">${esc(field.name)}</div>
        <div>${fmtDate(date)}</div>
        <div class="font-medium">${hhmm(start)} – ${end}</div>
      </div>
      <label class="block">
        <span class="text-xs font-medium text-stone-600">Not (isteğe bağlı)</span>
        <input id="resNote" maxlength="500" class="input mt-1" placeholder="ör. Bölüm maçı, takım adı…" />
      </label>
      <p class="text-xs text-stone-500">Talebiniz SKS onayından sonra kesinleşir.</p>`,
    okText: 'Talebi Gönder',
    onOk: async () => {
      try {
        await api('/reservations', { method: 'POST', body: { field_id: field.id, date, start_time: start, note: $('#resNote').value || null } });
        toast('Randevu talebiniz alındı. SKS onayı bekleniyor.');
        loadSlots();
      } catch (e) {
        toast(e.message, e.status === 409 ? 'warning' : 'error');
        if (e.status === 409) loadSlots();
      }
    },
  });
}

$('#fieldSelect').onchange = loadSlots;
$('#dateInput').onchange = loadSlots;
$('#prevDay').onclick = () => shiftDay(-1);
$('#nextDay').onclick = () => shiftDay(1);
function shiftDay(n) {
  const next = addDays($('#dateInput').value || todayISO(), n);
  if (next < todayISO()) return toast('Geçmiş günler için randevu alınamaz.', 'warning');
  if (next > $('#dateInput').max) return toast(`En fazla ${state.config.max_days_ahead} gün sonrası için randevu alınabilir.`, 'warning');
  $('#dateInput').value = next;
  loadSlots();
}

/* ---------------- Randevularım ---------------- */
async function loadMy() {
  try {
    const rows = await api('/reservations/my');
    const now = new Date();
    const isUpcoming = (r) => ['pending', 'approved'].includes(r.status) && new Date(`${r.date}T${r.end_time}+03:00`) > now;
    const active = rows.filter(isUpcoming).reverse();
    const past = rows.filter((r) => !isUpcoming(r));
    const empty = (t) => `<div class="text-sm text-stone-400 bg-white border border-dashed border-stone-300 rounded-xl p-6 text-center">${t}</div>`;
    $('#myActive').innerHTML = active.length ? active.map(myCard).join('') : empty('Aktif randevunuz yok. <a href="#calendar" class="text-bordo-700 underline" onclick="showView(\'calendar\')">Saha takvimine göz atın.</a>');
    $('#myPast').innerHTML = past.length ? past.map(myCard).join('') : empty('Henüz geçmiş randevunuz yok.');
    $$('[data-cancel]').forEach((b) => (b.onclick = () => askCancel(rows.find((r) => r.id == b.dataset.cancel))));
  } catch (e) {
    toast(e.message, 'error');
  }
}

function myCard(r) {
  const active = ['pending', 'approved'].includes(r.status);
  let action = '';
  if (active) {
    action = r.can_cancel
      ? `<button data-cancel="${r.id}" class="btn-ghost btn-sm text-rose-700 border-rose-200 hover:bg-rose-50">İptal Et</button>`
      : `<span class="text-xs text-stone-400" title="Maça 6 saatten az kaldı">İptal süresi doldu</span>`;
  }
  return `
    <div class="bg-white border border-stone-200 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center gap-3">
      <div class="w-14 h-14 shrink-0 rounded-lg bg-bordo-50 text-bordo-700 grid place-items-center text-center leading-tight">
        <div><div class="text-lg font-bold">${new Date(r.date + 'T12:00:00Z').getUTCDate()}</div><div class="text-[10px] uppercase">${fmtDate(r.date, { month: 'short' })}</div></div>
      </div>
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap"><span class="font-semibold">${esc(r.field_name)}</span>${badge(r.status)}</div>
        <div class="text-sm text-stone-600">${fmtDate(r.date)} · ${hhmm(r.start_time)}–${hhmm(r.end_time)}</div>
        ${r.note ? `<div class="text-xs text-stone-500 mt-1">Not: ${esc(r.note)}</div>` : ''}
        ${r.admin_note ? `<div class="text-xs text-rose-700 mt-1">SKS açıklaması: ${esc(r.admin_note)}</div>` : ''}
      </div>
      <div>${action}</div>
    </div>`;
}

function askCancel(r) {
  openModal({
    title: 'Randevuyu iptal et',
    body: `<p><b>${esc(r.field_name)}</b> · ${fmtDate(r.date)} ${hhmm(r.start_time)} randevunuzu iptal etmek istediğinize emin misiniz?</p>`,
    okText: 'Evet, iptal et',
    okClass: '!bg-rose-600 hover:!bg-rose-700',
    onOk: async () => {
      try {
        await api(`/reservations/${r.id}/cancel`, { method: 'PATCH' });
        toast('Randevunuz iptal edildi.');
      } catch (e) {
        toast(e.message, 'error');
      }
      loadMy();
    },
  });
}

/* ---------------- SKS Yönetim ---------------- */
async function loadAdmin() {
  loadStats();
  loadAdminRows();
  loadBlocked();
}

async function loadStats() {
  try {
    const s = await api('/admin/stats');
    $('#weekRange').textContent = `${fmtDate(s.week_start, { day: 'numeric', month: 'long' })} – ${fmtDate(s.week_end, { day: 'numeric', month: 'long', year: 'numeric' })}`;
    $('#stTotal').textContent = s.total_active_reservations;
    $('#stPending').textContent = s.pending_count;
    $('#stApproved').textContent = s.approved_upcoming;
    $('#stRate').textContent = `%${s.week_occupancy_rate.toLocaleString('tr-TR')}`;
    $('#fieldStats').innerHTML = s.fields
      .map((f) => {
        const usable = Math.max(f.total_slots - f.blocked_slots, 1);
        const ap = (f.approved / usable) * 100, pe = (f.pending / usable) * 100, bl = (f.blocked_slots / f.total_slots) * 100;
        return `
        <div>
          <div class="flex justify-between text-xs mb-1">
            <span class="font-medium text-stone-700">${esc(f.field_name)}</span>
            <span class="text-stone-500">${f.approved} onaylı · ${f.pending} bekleyen · ${f.blocked_slots} kapalı · <b class="text-stone-700">%${f.occupancy_rate.toLocaleString('tr-TR')}</b></span>
          </div>
          <div class="h-2.5 rounded-full bg-stone-100 overflow-hidden flex">
            <div class="bg-rose-500" style="width:${ap}%"></div>
            <div class="bg-amber-400" style="width:${pe}%"></div>
            <div class="bg-stone-300 ml-auto" style="width:${bl}%"></div>
          </div>
        </div>`;
      })
      .join('');
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function loadAdminRows() {
  const st = $('#adminStatus').value;
  try {
    const rows = await api(`/admin/reservations${st ? `?status=${st}` : ''}`);
    $('#adminRows').innerHTML = rows.length
      ? rows.map(adminRow).join('')
      : `<tr><td colspan="6" class="px-4 py-8 text-center text-stone-400">Kayıt bulunamadı.</td></tr>`;
    $$('[data-approve]').forEach((b) => (b.onclick = () => approve(b.dataset.approve)));
    $$('[data-reject]').forEach((b) => (b.onclick = () => askReject(rows.find((r) => r.id == b.dataset.reject))));
  } catch (e) {
    toast(e.message, 'error');
  }
}
$('#adminStatus').onchange = loadAdminRows;

function adminRow(r) {
  const actions = [];
  if (r.status === 'pending') actions.push(`<button data-approve="${r.id}" class="btn-sm bg-emerald-600 text-white hover:bg-emerald-700">Onayla</button>`);
  if (['pending', 'approved'].includes(r.status)) actions.push(`<button data-reject="${r.id}" class="btn-sm bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100">Reddet</button>`);
  return `
    <tr class="hover:bg-stone-50">
      <td class="px-4 py-3"><div class="font-medium">${esc(r.user_full_name)}</div><div class="text-xs text-stone-500">${esc(r.student_number || '')} · ${esc(r.user_email)}</div></td>
      <td class="px-4 py-3">${esc(r.field_name)}</td>
      <td class="px-4 py-3 whitespace-nowrap">${fmtDate(r.date, { day: '2-digit', month: 'short', weekday: 'short' })}<div class="text-xs text-stone-500">${hhmm(r.start_time)}–${hhmm(r.end_time)}</div></td>
      <td class="px-4 py-3 text-xs text-stone-600 max-w-[16rem]">${esc(r.note || '—')}${r.admin_note ? `<div class="text-rose-700 mt-1">${esc(r.admin_note)}</div>` : ''}</td>
      <td class="px-4 py-3">${badge(r.status)}</td>
      <td class="px-4 py-3"><div class="flex justify-end gap-2">${actions.join('') || '<span class="text-xs text-stone-400">—</span>'}</div></td>
    </tr>`;
}

async function approve(id) {
  try {
    await api(`/admin/reservations/${id}/approve`, { method: 'PATCH' });
    toast('Randevu onaylandı.');
    loadAdminRows();
    loadStats();
  } catch (e) {
    toast(e.message, 'error');
  }
}

function askReject(r) {
  openModal({
    title: 'Randevuyu reddet',
    body: `
      <p><b>${esc(r.user_full_name)}</b> · ${esc(r.field_name)} · ${fmtDate(r.date)} ${hhmm(r.start_time)}</p>
      <label class="block">
        <span class="text-xs font-medium text-stone-600">Ret gerekçesi (öğrenciye gösterilir)</span>
        <textarea id="rejectReason" rows="3" maxlength="500" class="input mt-1" placeholder="ör. Aynı saatte resmi etkinlik planlandı."></textarea>
      </label>`,
    okText: 'Reddet',
    okClass: '!bg-rose-600 hover:!bg-rose-700',
    onOk: async () => {
      const reason = $('#rejectReason').value.trim();
      if (reason.length < 3) {
        toast('Lütfen en az 3 karakterlik bir ret gerekçesi yazın.', 'warning');
        return false;
      }
      try {
        await api(`/admin/reservations/${r.id}/reject`, { method: 'PATCH', body: { reason } });
        toast('Randevu reddedildi.');
        loadAdminRows();
        loadStats();
      } catch (e) {
        toast(e.message, 'error');
        return false;
      }
    },
  });
}

async function loadBlocked() {
  try {
    const rows = await api('/admin/blocked-slots');
    $('#blockedList').innerHTML = rows.length
      ? rows
          .map(
            (b) => `
        <div class="bg-white border border-stone-200 rounded-lg px-4 py-3 flex items-center gap-3">
          <div class="w-1.5 self-stretch rounded bg-stone-400"></div>
          <div class="flex-1 min-w-0">
            <div class="font-medium text-sm">${esc(b.field_name)}</div>
            <div class="text-xs text-stone-500">${fmtDate(b.date, { day: 'numeric', month: 'long', weekday: 'long' })} · ${hhmm(b.start_time)}–${hhmm(b.end_time)} · ${esc(b.reason)}</div>
          </div>
          <button data-unblock="${b.id}" class="btn-sm border border-stone-300 hover:bg-stone-100">Kaldır</button>
        </div>`
          )
          .join('')
      : `<div class="text-sm text-stone-400 bg-white border border-dashed border-stone-300 rounded-xl p-6 text-center">Yaklaşan kapalı saat yok.</div>`;
    $$('[data-unblock]').forEach(
      (b) =>
        (b.onclick = async () => {
          try {
            await api(`/admin/blocked-slots/${b.dataset.unblock}`, { method: 'DELETE' });
            toast('Kapalı saat kaldırıldı, slotlar yeniden açıldı.');
            loadBlocked();
            loadStats();
          } catch (e) {
            toast(e.message, 'error');
          }
        })
    );
  } catch (e) {
    toast(e.message, 'error');
  }
}

$('#blockForm').onsubmit = (e) => {
  e.preventDefault();
  const form = e.target;
  withBusy(form, async () => {
    const body = formData(form);
    body.field_id = Number(body.field_id);
    const res = await api('/admin/blocked-slots', { method: 'POST', body });
    toast(res.auto_rejected ? `Saat aralığı kapatıldı. Çakışan ${res.auto_rejected} randevu otomatik reddedildi.` : 'Saat aralığı kapatıldı.', res.auto_rejected ? 'warning' : 'success');
    form.reason.value = '';
    loadBlocked();
    loadAdminRows();
    loadStats();
  });
};

/* ---------------- Başlatma ---------------- */
/* ---------------- KVKK ---------------- */
function showKvkk() {
  openModal({
    title: 'KVKK Aydınlatma Metni',
    body: `
      <div class="max-h-[55vh] overflow-y-auto space-y-2 text-xs leading-relaxed">
        <p>6698 sayılı Kişisel Verilerin Korunması Kanunu kapsamında veri sorumlusu <b>Fırat Üniversitesi</b>'dir.</p>
        <p><b>İşlenen veriler:</b> Ad soyad, öğrenci numarası, kurumsal e-posta adresi, randevu kayıtları (saha, tarih, saat, not) ve işlem zamanları. Şifreniz geri döndürülemez biçimde (bcrypt) saklanır.</p>
        <p><b>Amaç:</b> Kampüs spor sahalarının randevu taleplerinin alınması, SKS Daire Başkanlığı tarafından değerlendirilmesi, çakışmaların önlenmesi ve tesis kullanım istatistiklerinin oluşturulması.</p>
        <p><b>Hukuki sebep:</b> KVKK m.5/2-f (veri sorumlusunun meşru menfaati: tesislerin adil ve düzenli kullanımı). Açık rıza alınmaz.</p>
        <p><b>Saklama süresi:</b> Randevu kayıtları, üniversitenin kişisel veri saklama ve imha politikasında belirlenen süre boyunca saklanır ve süre sonunda silinir.</p>
        <p><b>Aktarım:</b> Verileriniz üçüncü kişilere aktarılmaz; yalnızca yetkili SKS personeli erişebilir.</p>
        <p><b>Haklarınız:</b> KVKK m.11 kapsamındaki taleplerinizi üniversitenin resmi kanalları üzerinden iletebilirsiniz.</p>
        <p class="text-stone-400">Bu metin taslaktır; yürürlüğe girmeden önce üniversitenin KVKK birimince onaylanmalıdır.</p>
      </div>`,
    okText: 'Anladım',
    showCancel: false,
    onOk: () => {},
  });
}
$('#kvkkLink').onclick = showKvkk;
$('#kvkkFooter').onclick = showKvkk;

async function loadConfig() {
  try {
    state.config = await api('/config');
  } catch {
    /* varsayılanlarla devam */
  }
  const c = state.config;
  $('#demoAccounts').hidden = !c.demo_mode;
  $('#rulesText').textContent = `Haftada en fazla ${c.max_active_per_week} aktif randevu · İptal için maça en az ${c.cancel_min_hours} saat kalmalı`;
  $('#dateInput').max = addDays(todayISO(), c.max_days_ahead);
}

async function init() {
  const today = todayISO();
  if (!state.configLoaded) {
    state.configLoaded = true;
    await loadConfig();
  }
  $('#dateInput').min = today;
  $('#dateInput').value ||= today;
  $('#blockForm').date.min = today;
  $('#blockForm').date.value ||= today;

  if (state.token && !state.user) {
    try {
      state.user = await api('/auth/me');
    } catch {
      state.token = null;
      localStorage.removeItem('token');
    }
  }
  if (state.user) {
    try {
      await loadFields();
    } catch (e) {
      toast(e.message, 'error');
    }
  }
  renderShell();
}

setAuthTab('login');
init();
