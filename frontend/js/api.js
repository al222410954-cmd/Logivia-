(function (global) {
  "use strict";

  const API_BASE = (global.LOGIVIA_API_BASE ||
    (location.port === "5500" ? `${location.protocol}//${location.hostname}:5000` : "")).replace(/\/$/, "");
  const SESSION_KEY = "logivia.session";

  class ApiError extends Error {
    constructor(message, status = 0, errores = {}) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.errores = errores || {};
    }
  }

  const Session = {
    get() {
      const raw = sessionStorage.getItem(SESSION_KEY) || localStorage.getItem(SESSION_KEY);
      if (!raw) return null;
      try {
        const s = JSON.parse(raw);
        if (!s.token || (s.expira && Date.now() > s.expira)) { Session.clear(); return null; }
        return s;
      } catch { Session.clear(); return null; }
    },
    set(data, recordar = false) {
      const prev = Session.get();
      const persist = recordar || (prev && prev.recordar);
      const s = {
        token: data.token || (prev && prev.token),
        usuario: data.usuario,
        sucursal: data.sucursal,
        recordar: !!persist,
        expira: data.expira_en_seg ? Date.now() + data.expira_en_seg * 1000 : (prev && prev.expira) || null,
      };
      Session.clear();
      (persist ? localStorage : sessionStorage).setItem(SESSION_KEY, JSON.stringify(s));
      return s;
    },
    clear() {
      sessionStorage.removeItem(SESSION_KEY);
      localStorage.removeItem(SESSION_KEY);
    },
    token() { const s = Session.get(); return s ? s.token : null; },
  };

  let redirecting = false;
  function irAlLogin(motivo) {
    if (redirecting) return;
    redirecting = true;
    Session.clear();
    const q = motivo ? `?motivo=${encodeURIComponent(motivo)}` : "";
    location.replace(`login.html${q}`);
  }

  async function request(method, path, body, { auth = true, timeout = 15000 } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (auth) {
      const token = Session.token();
      if (!token) { irAlLogin("sesion"); throw new ApiError("Sesión no iniciada.", 401); }
      headers.Authorization = `Bearer ${token}`;
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeout);
    let resp;
    try {
      resp = await fetch(API_BASE + path, {
        method, headers, signal: ctrl.signal,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      const msg = e.name === "AbortError" ? "El servidor tardó demasiado en responder." : "No hay conexión con el servidor.";
      document.dispatchEvent(new CustomEvent("logivia:offline"));
      throw new ApiError(msg, 0);
    } finally {
      clearTimeout(timer);
    }
    document.dispatchEvent(new CustomEvent("logivia:online"));

    let data = null;
    const text = await resp.text();
    if (text) { try { data = JSON.parse(text); } catch { data = null; } }

    if (!resp.ok || (data && data.ok === false)) {
      const msg = (data && data.error) || `Error ${resp.status}`;
      if (resp.status === 401 && auth) irAlLogin("expirada");
      throw new ApiError(msg, resp.status, data && data.errores);
    }
    return data || { ok: true };
  }

  const qs = (params = {}) => {
    const p = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.append(k, v); });
    const s = p.toString();
    return s ? `?${s}` : "";
  };

  const API = {
    base: API_BASE,
    ApiError,
    Session,
    irAlLogin,
    get: (p, o) => request("GET", p, undefined, o),
    post: (p, b, o) => request("POST", p, b ?? {}, o),
    put: (p, b, o) => request("PUT", p, b ?? {}, o),
    patch: (p, b, o) => request("PATCH", p, b ?? {}, o),
    del: (p, o) => request("DELETE", p, undefined, o),

    auth: {
      sucursales: () => request("GET", "/api/auth/sucursales", undefined, { auth: false }),
      login: (datos) => request("POST", "/api/auth/login", datos, { auth: false }),
      logout: () => request("POST", "/api/auth/logout", {}),
      me: () => request("GET", "/api/auth/me"),
      cambiarSucursal: (sucursal_id) => request("POST", "/api/auth/cambiar-sucursal", { sucursal_id }),
      cambiarPassword: (d) => request("PUT", "/api/auth/password", d),
      recuperar: (email) => request("POST", "/api/auth/recuperar", { email }, { auth: false }),
      restablecer: (token, password) => request("POST", "/api/auth/restablecer", { token, password }, { auth: false }),
    },
    usuarios: {
      listar: (p) => request("GET", `/api/usuarios${qs(p)}`),
      permisos: () => request("GET", "/api/usuarios/permisos"),
      crear: (d) => request("POST", "/api/usuarios", d),
      actualizar: (id, d) => request("PUT", `/api/usuarios/${id}`, d),
      eliminar: (id) => request("DELETE", `/api/usuarios/${id}`),
    },
    sucursales: { listar: () => request("GET", "/api/sucursales") },
    categorias: {
      listar: (tipo) => request("GET", `/api/categorias${qs({ tipo })}`),
      crear: (d) => request("POST", "/api/categorias", d),
    },
    productos: {
      listar: (p) => request("GET", `/api/productos${qs(p)}`),
      crear: (d) => request("POST", "/api/productos", d),
      actualizar: (id, d) => request("PUT", `/api/productos/${id}`, d),
      eliminar: (id) => request("DELETE", `/api/productos/${id}`),
    },
    clientes: { buscar: (q) => request("GET", `/api/clientes${qs({ q })}`) },
    insumos: {
      listar: (p) => request("GET", `/api/insumos${qs(p)}`),
      obtener: (id) => request("GET", `/api/insumos/${id}`),
      crear: (d) => request("POST", "/api/insumos", d),
      actualizar: (id, d) => request("PUT", `/api/insumos/${id}`, d),
      eliminar: (id) => request("DELETE", `/api/insumos/${id}`),
      entrada: (id, d) => request("POST", `/api/insumos/${id}/entrada`, d),
      salida: (id, d) => request("POST", `/api/insumos/${id}/salida`, d),
      movimientos: (id) => request("GET", `/api/insumos/${id}/movimientos`),
      movimientosGenerales: (p) => request("GET", `/api/inventario/movimientos${qs(p)}`),
    },
    recetas: {
      listar: (p) => request("GET", `/api/recetas${qs(p)}`),
      obtener: (id, porciones) => request("GET", `/api/recetas/${id}${qs({ porciones })}`),
      crear: (d) => request("POST", "/api/recetas", d),
      actualizar: (id, d) => request("PUT", `/api/recetas/${id}`, d),
      eliminar: (id) => request("DELETE", `/api/recetas/${id}`),
    },
    pedidos: {
      listar: (p) => request("GET", `/api/pedidos${qs(p)}`),
      obtener: (id) => request("GET", `/api/pedidos/${id}`),
      crear: (d) => request("POST", "/api/pedidos", d),
      actualizar: (id, d) => request("PUT", `/api/pedidos/${id}`, d),
      estado: (id, estado, motivo) => request("PATCH", `/api/pedidos/${id}/estado`, { estado, motivo }),
    },
    dashboard: {
      estadisticas: () => request("GET", "/api/dashboard/estadisticas"),
      alertas: () => request("GET", "/api/dashboard/alertas"),
    },
    cocina: {
      pedidos: () => request("GET", "/api/cocina/pedidos"),
      avanzar: (id, estado) => request("PATCH", `/api/cocina/pedidos/${id}/estado`, estado ? { estado } : {}),
    },
  };

  global.API = API;
})(window);
