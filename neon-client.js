// ============================================================
// VASTRYLO NEON CLIENT
// A tiny client for Neon Data API (PostgREST) and Neon Auth.
// Exposes a supabase-like subset so the storefront code stays simple:
//   db.from('vastrylo_products').select('*').eq('is_active', true).order('created_at', { ascending: false })
//   db.from('vastrylo_products').insert([row]).select()
//   db.from('vastrylo_products').update({ stock: 5 }).eq('id', id)
//   db.from('vastrylo_products').delete().eq('id', id)
//   db.auth.signInWithPassword({ email, password }) / getSession() / signOut()
// ============================================================
(function () {
  const SESSION_KEY = 'vastrylo_admin_session';

  function createNeonClient(cfg) {
    const DATA_URL = cfg.NEON_DATA_API_URL.replace(/\/$/, '');
    const AUTH_URL = cfg.NEON_AUTH_URL.replace(/\/$/, '');

    // ---------- Session helpers (per browser only) ----------
    function readSession() {
      try { return JSON.parse(localStorage.getItem(SESSION_KEY) || 'null'); } catch (e) { return null; }
    }
    function writeSession(s) {
      try {
        if (s) localStorage.setItem(SESSION_KEY, JSON.stringify(s));
        else localStorage.removeItem(SESSION_KEY);
      } catch (e) { /* storage blocked: session lives for this page only */ }
    }
    let memorySession = readSession();

    // Fetch a short-lived JWT for the Data API using the Neon Auth session cookie.
    async function getAccessToken() {
      if (!memorySession) return null;
      try {
        const res = await fetch(AUTH_URL + '/token', { credentials: 'include' });
        if (!res.ok) return null;
        const body = await res.json();
        return body.token || null;
      } catch (e) {
        return null;
      }
    }

    async function authFetch(path, options = {}) {
      return fetch(AUTH_URL + path, {
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        ...options
      });
    }

    const auth = {
      async getAccessToken() { return getAccessToken(); },
      async signInWithPassword({ email, password }) {
        try {
          const res = await authFetch('/sign-in/email', {
            method: 'POST',
            body: JSON.stringify({ email, password })
          });
          const body = await res.json().catch(() => ({}));
          if (!res.ok || !body.user) {
            return { data: null, error: { message: body.message || 'Invalid email or password' } };
          }
          memorySession = { user: { email: body.user.email || email, id: body.user.id } };
          writeSession(memorySession);
          return { data: { user: memorySession.user, session: memorySession }, error: null };
        } catch (e) {
          return { data: null, error: { message: 'Could not reach sign-in service' } };
        }
      },
      async signUpWithPassword({ email, password, name }) {
        try {
          const res = await authFetch('/sign-up/email', {
            method: 'POST',
            body: JSON.stringify({ email, password, name: name || email.split('@')[0] })
          });
          const body = await res.json().catch(() => ({}));
          if (!res.ok || !body.user) {
            return { data: null, error: { message: body.message || 'Could not create account' } };
          }
          return { data: { user: { email, id: body.user.id } }, error: null };
        } catch (e) {
          return { data: null, error: { message: 'Could not reach sign-up service' } };
        }
      },
      async getSession() {
        if (!memorySession) return { data: { session: null }, error: null };
        try {
          const res = await authFetch('/get-session');
          const body = await res.json().catch(() => null);
          if (!res.ok || !body || !body.user) {
            memorySession = null;
            writeSession(null);
            return { data: { session: null }, error: null };
          }
          return { data: { session: { user: { email: body.user.email, id: body.user.id } } }, error: null };
        } catch (e) {
          return { data: { session: memorySession }, error: null };
        }
      },
      async signOut() {
        try { await authFetch('/sign-out', { method: 'POST', body: '{}' }); } catch (e) { /* ignore */ }
        memorySession = null;
        writeSession(null);
        return { error: null };
      }
    };

    // ---------- Query builder ----------
    function Query(table) {
      this.table = table;
      this.method = 'GET';
      this.filters = [];
      this.orders = [];
      this.columns = '*';
      this.body = null;
      this.wantRows = false;
    }
    Query.prototype.select = function (cols = '*') {
      if (this.method === 'GET') this.columns = cols;
      this.wantRows = true;
      return this;
    };
    Query.prototype.eq = function (col, val) {
      this.filters.push(`${encodeURIComponent(col)}=eq.${encodeURIComponent(val)}`);
      return this;
    };
    Query.prototype.order = function (col, opts = {}) {
      this.orders.push(`${encodeURIComponent(col)}.${opts.ascending === false ? 'desc' : 'asc'}`);
      return this;
    };
    Query.prototype.insert = function (rows) {
      this.method = 'POST';
      this.body = JSON.stringify(rows);
      return this;
    };
    Query.prototype.update = function (obj) {
      this.method = 'PATCH';
      this.body = JSON.stringify(obj);
      return this;
    };
    Query.prototype.delete = function () {
      this.method = 'DELETE';
      return this;
    };
    Query.prototype.then = function (resolve, reject) {
      return this.execute().then(resolve, reject);
    };
    Query.prototype.execute = async function () {
      const params = [...this.filters];
      if (this.method === 'GET') {
        params.unshift(`select=${encodeURIComponent(this.columns)}`);
        if (this.orders.length) params.push(`order=${this.orders.join(',')}`);
      }
      const url = `${DATA_URL}/${this.table}${params.length ? '?' + params.join('&') : ''}`;
      const headers = { 'Content-Type': 'application/json' };
      const token = await getAccessToken();
      if (token) headers.Authorization = 'Bearer ' + token;
      if (this.method !== 'GET') {
        headers.Prefer = this.wantRows ? 'return=representation' : 'return=minimal';
      }
      try {
        const res = await fetch(url, { method: this.method, headers, body: this.body || undefined });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          return { data: null, error: { message: err.message || `Request failed (${res.status})` } };
        }
        if (res.status === 204) return { data: null, error: null };
        const data = await res.json();
        return { data, error: null };
      } catch (e) {
        return { data: null, error: { message: 'Network error' } };
      }
    };

    return {
      from(table) { return new Query(table); },
      auth
    };
  }

  window.createNeonClient = createNeonClient;
})();
