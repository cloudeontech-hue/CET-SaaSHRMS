const API_BASE = '/api';

let _token = localStorage.getItem('hrms_token');
let _user  = JSON.parse(localStorage.getItem('hrms_user') || 'null');

// ── Multi-tenant: detect slug from ?_tenant= and persist it ──────────────
(function _initTenant() {
  const params = new URLSearchParams(window.location.search);
  const slug   = params.get('_tenant');
  if (slug) {
    localStorage.setItem('hrms_tenant', slug);
  }
})();

export function getTenant() {
  return localStorage.getItem('hrms_tenant') || null;
}

export function clearTenant() {
  localStorage.removeItem('hrms_tenant');
}

export function setAuth(token, user) {
  _token = token;
  _user  = user;
  localStorage.setItem('hrms_token', token);
  localStorage.setItem('hrms_user', JSON.stringify(user));
}

export function clearAuth() {
  _token = null;
  _user  = null;
  localStorage.removeItem('hrms_token');
  localStorage.removeItem('hrms_user');
  localStorage.removeItem('hrms_tenant');
}

export function getUser() { return _user; }
export function getToken() { return _token; }
export function isAdmin() { return _user?.role === 'admin'; }
export function isLoggedIn() { return !!_token; }

async function request(method, path, body = null, isFormData = false) {
  const headers = {};
  if (_token) headers['Authorization'] = `Bearer ${_token}`;
  if (!isFormData) headers['Content-Type'] = 'application/json';
  const tenant = getTenant();
  if (tenant) headers['X-Tenant'] = tenant;

  const opts = { method, headers };
  if (body) opts.body = isFormData ? body : JSON.stringify(body);

  const res = await fetch(`${API_BASE}${path}`, opts);

  if (res.status === 401) {
    clearAuth();
    window.location.href = '/';
    return;
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Request failed');
    return data;
  }

  if (!res.ok) throw new Error('Request failed');
  return res;
}

export const api = {
  get:    (path)         => request('GET', path),
  post:   (path, body)   => request('POST', path, body),
  put:    (path, body)   => request('PUT', path, body),
  delete: (path)         => request('DELETE', path),
  upload: (path, form)   => request('POST', path, form, true),
  download: async (path, filename) => {
    const dlHeaders = { 'Authorization': `Bearer ${_token}` };
    const tenant = getTenant();
    if (tenant) dlHeaders['X-Tenant'] = tenant;
    const res = await fetch(`${API_BASE}${path}`, { headers: dlHeaders });
    if (!res.ok) throw new Error('Download failed');
    const blob = await res.blob();
    const url  = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename || 'download';
    a.click();
    URL.revokeObjectURL(url);
  }
};

// Toast system
export function toast(message, type = 'info', duration = 4000) {
  let container = document.querySelector('.toast-container');
  if (!container) {
    container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
  const icons = { success: '✅', error: '❌', info: 'ℹ️', warning: '⚠️' };
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<span>${icons[type] || 'ℹ️'}</span><span>${message}</span>`;
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(100px)';
    el.style.transition = '0.3s'; setTimeout(() => el.remove(), 300); }, duration);
}

// Format helpers
export function fmt(n) {
  if (n === null || n === undefined) return '—';
  return '₹' + Number(n).toLocaleString('en-IN', { minimumFractionDigits: 0 });
}

export function fmtDate(d) {
  if (!d) return '—';
  return new Date(d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function getInitials(name) {
  if (!name) return '?';
  return name.split(' ').slice(0, 2).map(w => w[0]).join('').toUpperCase();
}

export function badgeHtml(status) {
  const map = {
    active: 'success', pending: 'warning', inactive: 'danger',
    approved: 'success', rejected: 'danger', true: 'success', false: 'warning'
  };
  const cls = map[String(status)] || 'neutral';
  return `<span class="badge badge-${cls}">${status}</span>`;
}

// Modal helper
export function openModal(id) {
  document.getElementById(id)?.classList.add('open');
}
export function closeModal(id) {
  document.getElementById(id)?.classList.remove('open');
}

// Set sidebar active
export function setSidebarActive(section) {
  document.querySelectorAll('.sidebar-item').forEach(el => {
    el.classList.toggle('active', el.dataset.section === section);
  });
}
