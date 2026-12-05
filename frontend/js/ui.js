/* ==========================================================================
   LOGIVIA · Componentes de interfaz reutilizables
   - Utilidades de formato y escape
   - Notificaciones (toasts) y confirmaciones
   - Barra superior, pie de página, protección de rutas y permisos
   - Modales compartidos: cambiar contraseña, usuarios y permisos
   ========================================================================== */
(function (global) {
  "use strict";

  const $ = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => Array.from(ctx.querySelectorAll(sel));

  // ------------------------------------------------------------ formato
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtMoney = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN", minimumFractionDigits: 2 });
  const money = (n) => fmtMoney.format(Number(n || 0));
  const num = (n, dec = 2) => Number(n || 0).toLocaleString("es-MX", { maximumFractionDigits: dec });
  const hora = (d = new Date()) => d.toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", hour12: false });
  const fechaCorta = (iso) => iso ? new Date(iso).toLocaleString("es-MX", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : "—";
  const hoyLargo = () => {
    const d = new Date();
    return `Hoy, ${d.getDate()} de ${d.toLocaleDateString("es-MX", { month: "long" })}`;
  };
  const haceMin = (min) => {
    if (min < 1) return "Hace un momento";
    if (min < 60) return `Hace ${min} min`;
    const h = Math.floor(min / 60), m = min % 60;
    return `Hace ${h} h${m ? ` ${m} min` : ""}`;
  };
  const plural = (n, s, p) => `${n} ${n === 1 ? s : (p || s + "s")}`;

  const ESTADOS = {
    por_preparar: "Por preparar", en_cocina: "En cocina", listo: "Listo para despacho",
    entregado: "Entregado", cancelado: "Cancelado",
  };
  const ACCION_ESTADO = {
    en_cocina: { txt: "Enviar a cocina", icon: "fire" },
    listo: { txt: "Marcar listo", icon: "check2-circle" },
    entregado: { txt: "Marcar entregado", icon: "bag-check" },
    por_preparar: { txt: "Regresar a por preparar", icon: "arrow-counterclockwise" },
    cancelado: { txt: "Cancelar pedido", icon: "x-circle" },
  };
  const estadoPill = (estado) => `<span class="lg-pill st-${esc(estado)}"><span class="lg-dot"></span>${esc(ESTADOS[estado] || estado)}</span>`;
  const tipoPill = (tipo) => tipo === "delivery"
    ? '<span class="lg-pill delivery">Delivery</span>'
    : '<span class="lg-pill pickup">Pick-up</span>';
  const invPill = (estado) => {
    const t = { normal: "Normal", bajo: "Bajo inventario", agotado: "Agotado" }[estado] || estado;
    return `<span class="lg-pill inv-${esc(estado)}"><span class="lg-dot"></span>${t}</span>`;
  };

  // ------------------------------------------------------------ toasts
  function toast(tipo, titulo, mensaje = "", ms = 4200) {
    let box = $(".lg-toasts");
    if (!box) { box = document.createElement("div"); box.className = "lg-toasts"; box.setAttribute("aria-live", "polite"); document.body.appendChild(box); }
    const icon = { success: "check-circle-fill", error: "exclamation-octagon-fill", warning: "exclamation-triangle-fill", info: "info-circle-fill" }[tipo] || "info-circle-fill";
    const el = document.createElement("div");
    el.className = `lg-toast ${tipo}`;
    el.setAttribute("role", tipo === "error" ? "alert" : "status");
    el.innerHTML = `<i class="bi bi-${icon}"></i><div class="body"><b>${esc(titulo)}</b>${mensaje ? `<span>${esc(mensaje)}</span>` : ""}</div><button class="x" aria-label="Cerrar"><i class="bi bi-x"></i></button>`;
    const close = () => { el.classList.add("hide"); setTimeout(() => el.remove(), 250); };
    el.querySelector(".x").addEventListener("click", close);
    box.appendChild(el);
    setTimeout(close, ms);
  }
  const ok = (t, m) => toast("success", t, m);
  const fail = (err, titulo = "No se pudo completar") => toast("error", titulo, err && err.message ? err.message : String(err || ""), 6000);

  // ------------------------------------------------------ modales base
  function modal({ id, title, icon = "", body = "", footer = "", size = "", static: isStatic = false }) {
    let el = document.getElementById(id);
    if (el) { bootstrap.Modal.getInstance(el)?.dispose(); el.remove(); }
    el = document.createElement("div");
    el.className = "modal fade";
    el.id = id;
    el.tabIndex = -1;
    el.setAttribute("aria-hidden", "true");
    el.innerHTML = `
      <div class="modal-dialog modal-dialog-centered modal-dialog-scrollable ${size}">
        <div class="modal-content">
          <div class="modal-header">
            <h5 class="modal-title">${icon ? `<i class="bi bi-${icon}"></i>` : ""}<span>${title}</span></h5>
            <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
          </div>
          <div class="modal-body">${body}</div>
          ${footer ? `<div class="modal-footer">${footer}</div>` : ""}
        </div>
      </div>`;
    document.body.appendChild(el);
    const inst = new bootstrap.Modal(el, isStatic ? { backdrop: "static" } : {});
    el.addEventListener("hidden.bs.modal", () => { inst.dispose(); el.remove(); });
    return { el, inst, show: () => inst.show(), hide: () => inst.hide() };
  }

  function confirmar({ titulo = "¿Confirmar acción?", mensaje = "", textoOk = "Confirmar", peligro = false, pedirMotivo = false, placeholder = "Motivo (opcional)" } = {}) {
    return new Promise((resolve) => {
      let resuelto = false;
      const m = modal({
        id: "lg-confirm", title: esc(titulo), icon: peligro ? "exclamation-triangle" : "question-circle", size: "",
        body: `<p class="mb-0" style="color:#C9CED6">${mensaje}</p>${pedirMotivo ? `<textarea class="form-control mt-3" id="lg-confirm-motivo" rows="2" maxlength="255" placeholder="${esc(placeholder)}"></textarea>` : ""}`,
        footer: `<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Volver</button>
                 <button class="btn ${peligro ? "btn-danger" : "btn-lg-primary"}" id="lg-confirm-ok">${esc(textoOk)}</button>`,
      });
      m.el.querySelector("#lg-confirm-ok").addEventListener("click", () => {
        resuelto = true;
        const motivo = pedirMotivo ? m.el.querySelector("#lg-confirm-motivo").value.trim() : undefined;
        m.hide();
        resolve({ ok: true, motivo });
      });
      m.el.addEventListener("hidden.bs.modal", () => { if (!resuelto) resolve({ ok: false }); });
      m.show();
    });
  }

  // ------------------------------------------------------ formularios
  function limpiarErrores(form) {
    $$(".is-invalid", form).forEach((el) => el.classList.remove("is-invalid"));
    $$(".invalid-feedback.dyn", form).forEach((el) => el.remove());
  }
  function mostrarErrores(form, errores = {}) {
    limpiarErrores(form);
    let primero = null;
    Object.entries(errores).forEach(([campo, msg]) => {
      const input = form.querySelector(`[name="${campo}"]`);
      if (!input || typeof msg !== "string") return;
      input.classList.add("is-invalid");
      const fb = document.createElement("div");
      fb.className = "invalid-feedback dyn d-block";
      fb.textContent = msg;
      (input.closest(".lg-input-icon, .input-group") || input).after(fb);
      primero = primero || input;
    });
    primero?.focus();
  }
  /** Validación HTML5 + mensajes en español. Devuelve true si es válido. */
  function validarForm(form) {
    limpiarErrores(form);
    const errores = {};
    $$("input, select, textarea", form).forEach((el) => {
      if (!el.name || el.disabled) return;
      const v = el.value.trim();
      if (el.required && !v) errores[el.name] = "Este campo es obligatorio.";
      else if (v && el.type === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) errores[el.name] = "Correo no válido.";
      else if (v && el.type === "number") {
        const n = Number(v);
        if (Number.isNaN(n)) errores[el.name] = "Debe ser un número.";
        else if (el.min !== "" && n < Number(el.min)) errores[el.name] = `Debe ser mayor o igual a ${el.min}.`;
        else if (el.dataset.positive && n <= 0) errores[el.name] = "Debe ser mayor que cero.";
        else if (el.max !== "" && n > Number(el.max)) errores[el.name] = `Debe ser menor o igual a ${el.max}.`;
      } else if (v && el.minLength > 0 && v.length < el.minLength) errores[el.name] = `Mínimo ${el.minLength} caracteres.`;
    });
    if (Object.keys(errores).length) { mostrarErrores(form, errores); return false; }
    return true;
  }
  function datosForm(form) {
    const d = {};
    new FormData(form).forEach((v, k) => { d[k] = typeof v === "string" ? v.trim() : v; });
    return d;
  }
  function cargando(btn, estado, texto = "Guardando…") {
    if (!btn) return;
    if (estado) {
      btn.dataset.html = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner-border lg-spinner me-1"></span>${esc(texto)}`;
    } else {
      btn.disabled = false;
      if (btn.dataset.html) btn.innerHTML = btn.dataset.html;
    }
  }
  const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

  // ------------------------------------------------------ layout / auth
  const PAGINAS = [
    { id: "operacion", href: "dashboard.html", icon: "grid-1x2", label: "Operación", permisos: ["operacion"] },
    { id: "inventario", href: "inventario.html", icon: "box-seam", label: "Inventario y recetas", permisos: ["inventario", "recetas"] },
    { id: "cocina", href: "cocina.html", icon: "fire", label: "Cocina", permisos: ["cocina"] },
  ];
  const puede = (usuario, permisos) => usuario && (usuario.rol === "admin" || permisos.some((p) => (usuario.permisos || []).includes(p)));
  const primeraPagina = (usuario) => (PAGINAS.find((p) => puede(usuario, p.permisos)) || {}).href;

  const Layout = {
    session: null,

    /** Protege la página: valida el token con el backend y pinta la barra superior. */
    async init({ page }) {
      let s = API.Session.get();
      if (!s) { API.irAlLogin(); throw new Error("sin sesión"); }
      try {
        const r = await API.auth.me();
        s = API.Session.set(r.data);
      } catch (e) {
        if (e.status !== 401) { document.body.innerHTML = `<div class="lg-empty" style="padding-top:20vh"><i class="bi bi-wifi-off"></i>${esc(e.message)}<br><button class="btn btn-lg-ghost mt-3" onclick="location.reload()">Reintentar</button></div>`; }
        throw e;
      }
      const pagina = PAGINAS.find((p) => p.id === page);
      if (pagina && !puede(s.usuario, pagina.permisos)) {
        const destino = primeraPagina(s.usuario);
        if (destino) location.replace(destino);
        else { API.Session.clear(); location.replace("login.html?motivo=permisos"); }
        throw new Error("sin permiso");
      }
      Layout.session = s;
      Layout.renderTopbar(page);
      Layout.renderFooter();
      $$("[data-sucursal]").forEach((el) => { el.textContent = s.sucursal.nombre; });
      document.addEventListener("logivia:offline", () => Layout.setOnline(false));
      document.addEventListener("logivia:online", () => Layout.setOnline(true));
      $(".lg-loading-overlay")?.classList.add("lg-fade-out");
      setTimeout(() => $(".lg-loading-overlay")?.remove(), 350);
      return s;
    },

    puede: (permiso) => puede(Layout.session?.usuario, [permiso]),

    renderTopbar(page) {
      const { usuario, sucursal } = Layout.session;
      const nav = PAGINAS.map((p) => puede(usuario, p.permisos)
        ? `<a href="${p.href}" class="${p.id === page ? "active" : ""}" ${p.id === page ? 'aria-current="page"' : ""}><i class="bi bi-${p.icon}"></i><span>${p.label}</span></a>`
        : "").join("");
      const holder = $("#lg-topbar");
      holder.innerHTML = `
        <header class="lg-topbar">
          <div class="container-fluid lg-container inner px-3 px-lg-4">
            <a class="lg-brand" href="${primeraPagina(usuario)}"><img src="assets/images/logo.svg" alt=""><span>LOGIVIA</span></a>
            <nav class="lg-nav" aria-label="Principal">${nav}</nav>
            <div class="lg-top-right">
              <span class="lg-chip green lg-hide-sm" id="lg-online"><span class="lg-dot pulse"></span><span>En línea</span></span>
              <span class="lg-chip orange lg-hide-md d-none" id="lg-activos"></span>
              <div class="dropdown">
                <button class="lg-user" data-bs-toggle="dropdown" aria-expanded="false">
                  <span class="lg-avatar">${esc(usuario.iniciales)}</span>
                  <span class="meta"><b>${esc(usuario.nombre)}</b><span>${usuario.rol === "admin" ? "Administrador" : "Empleado"}</span></span>
                  <i class="bi bi-chevron-down small-2 text-muted"></i>
                </button>
                <ul class="dropdown-menu dropdown-menu-end" style="min-width:240px">
                  <li><h6 class="dropdown-header">${esc(usuario.email)}</h6></li>
                  <li><span class="dropdown-item-text small-2 text-muted px-2"><i class="bi bi-shop me-1"></i>${esc(sucursal.nombre)}</span></li>
                  <li><hr class="dropdown-divider"></li>
                  <li><button class="dropdown-item" data-act="sucursal"><i class="bi bi-arrow-left-right"></i>Cambiar sucursal</button></li>
                  <li><button class="dropdown-item" data-act="password"><i class="bi bi-key"></i>Cambiar contraseña</button></li>
                  ${usuario.rol === "admin" ? '<li><button class="dropdown-item" data-act="usuarios"><i class="bi bi-people"></i>Usuarios y permisos</button></li>' : ""}
                  <li><hr class="dropdown-divider"></li>
                  <li><button class="dropdown-item text-danger" data-act="logout"><i class="bi bi-box-arrow-right"></i>Cerrar sesión</button></li>
                </ul>
              </div>
            </div>
          </div>
        </header>`;
      holder.querySelector('[data-act="logout"]').addEventListener("click", Layout.logout);
      holder.querySelector('[data-act="password"]').addEventListener("click", Modales.password);
      holder.querySelector('[data-act="sucursal"]').addEventListener("click", Modales.sucursal);
      holder.querySelector('[data-act="usuarios"]')?.addEventListener("click", Modales.usuarios);
    },

    renderFooter() {
      const f = $("#lg-footer");
      if (!f) return;
      f.innerHTML = `
        <div class="container-fluid lg-container px-3 px-lg-4">
          <div class="lg-footer">
            <span><span class="lg-dot text-green me-1" id="lg-foot-dot"></span><span id="lg-foot-status">Sistema conectado</span> · Última sincronización <span id="lg-sync">${hora()}</span></span>
            <span>LOGIVIA · <span data-sucursal>${esc(Layout.session.sucursal.nombre)}</span></span>
          </div>
        </div>`;
    },

    sincronizado() { const el = $("#lg-sync"); if (el) el.textContent = hora(); },

    setOnline(online) {
      const chip = $("#lg-online");
      if (chip) {
        chip.className = `lg-chip ${online ? "green" : "red"} lg-hide-sm`;
        chip.querySelector("span:last-child").textContent = online ? "En línea" : "Sin conexión";
      }
      const st = $("#lg-foot-status"), dot = $("#lg-foot-dot");
      if (st) st.textContent = online ? "Sistema conectado" : "Sin conexión con el servidor";
      if (dot) dot.className = `lg-dot ${online ? "text-green" : "text-red"} me-1`;
    },

    setActivos(n, atrasados = 0) {
      const chip = $("#lg-activos");
      if (!chip) return;
      chip.classList.remove("d-none");
      chip.className = `lg-chip ${atrasados ? "red" : "orange"} lg-hide-md`;
      chip.innerHTML = `<i class="bi bi-receipt"></i>${plural(n, "pedido activo", "pedidos activos")}${atrasados ? ` · ${atrasados} atrasado${atrasados > 1 ? "s" : ""}` : ""}`;
    },

    async logout() {
      try { await API.auth.logout(); } catch { /* el token pudo expirar; se limpia igual */ }
      API.Session.clear();
      location.replace("login.html?motivo=logout");
    },
  };

  // ------------------------------------------------------ modales compartidos
  const Modales = {
    async sucursal() {
      let lista = [];
      try { lista = (await API.sucursales.listar()).data.filter((s) => s.activa); } catch (e) { return fail(e); }
      const actual = Layout.session.sucursal.id;
      const m = modal({
        id: "lg-m-sucursal", title: "Cambiar sucursal", icon: "shop",
        body: `<div class="list-group">${lista.map((s) => `
          <button class="list-group-item list-group-item-action d-flex justify-content-between align-items-center ${s.id === actual ? "active" : ""}" data-id="${s.id}" style="background:${s.id === actual ? "var(--lg-orange-soft)" : "var(--lg-bg-2)"};border-color:var(--lg-border);color:var(--lg-text)">
            <span><b class="fw-600">${esc(s.nombre)}</b><br><small class="text-muted">${esc(s.direccion || "")}</small></span>
            ${s.id === actual ? '<i class="bi bi-check2-circle text-orange"></i>' : '<i class="bi bi-chevron-right text-muted"></i>'}
          </button>`).join("")}</div>`,
      });
      m.el.querySelectorAll("[data-id]").forEach((b) => b.addEventListener("click", async () => {
        const id = Number(b.dataset.id);
        if (id === actual) return m.hide();
        try {
          const r = await API.auth.cambiarSucursal(id);
          API.Session.set(r.data);
          location.reload();
        } catch (e) { fail(e); }
      }));
      m.show();
    },

    password() {
      const m = modal({
        id: "lg-m-pass", title: "Cambiar contraseña", icon: "key",
        body: `<form id="f-pass" novalidate>
          <div class="mb-3"><label class="form-label">Contraseña actual</label><input type="password" class="form-control" name="password_actual" required autocomplete="current-password"></div>
          <div class="mb-3"><label class="form-label">Nueva contraseña</label><input type="password" class="form-control" name="password_nueva" required minlength="8" autocomplete="new-password"><div class="form-text">Mínimo 8 caracteres.</div></div>
          <div><label class="form-label">Confirmar nueva contraseña</label><input type="password" class="form-control" name="confirmar" required minlength="8" autocomplete="new-password"></div>
        </form>`,
        footer: '<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Cancelar</button><button class="btn btn-lg-primary" form="f-pass" type="submit">Actualizar</button>',
      });
      const f = m.el.querySelector("#f-pass");
      f.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        if (!validarForm(f)) return;
        const d = datosForm(f);
        if (d.password_nueva !== d.confirmar) return mostrarErrores(f, { confirmar: "Las contraseñas no coinciden." });
        const btn = m.el.querySelector('[type="submit"]');
        cargando(btn, true);
        try {
          await API.auth.cambiarPassword({ password_actual: d.password_actual, password_nueva: d.password_nueva });
          ok("Contraseña actualizada");
          m.hide();
        } catch (e) { e.errores && Object.keys(e.errores).length ? mostrarErrores(f, e.errores) : fail(e); }
        finally { cargando(btn, false); }
      });
      m.show();
    },

    async usuarios() {
      const m = modal({
        id: "lg-m-usuarios", title: "Usuarios y permisos", icon: "people", size: "modal-xl",
        body: `<div class="row g-4">
          <div class="col-lg-7">
            <div class="d-flex justify-content-between align-items-center mb-2"><b class="fw-600">Equipo</b><button class="btn btn-sm btn-lg-ghost" id="u-nuevo"><i class="bi bi-person-plus me-1"></i>Nuevo usuario</button></div>
            <div class="lg-card" style="box-shadow:none"><div class="table-responsive"><table class="table lg-table"><thead><tr><th>Usuario</th><th>Rol</th><th>Permisos</th><th></th></tr></thead><tbody id="u-tbody"><tr><td colspan="4"><span class="lg-skel"></span></td></tr></tbody></table></div></div>
          </div>
          <div class="col-lg-5"><div class="lg-card p-3" style="box-shadow:none" id="u-form-box"></div></div>
        </div>`,
      });
      let permisos = [], sucursales = [], usuarios = [];
      const tbody = m.el.querySelector("#u-tbody");
      const box = m.el.querySelector("#u-form-box");

      const renderForm = (u = null) => {
        box.innerHTML = `
          <b class="fw-600 d-block mb-3">${u ? `Editar · ${esc(u.nombre)}` : "Nuevo usuario"}</b>
          <form id="f-usuario" novalidate>
            <div class="mb-2"><label class="form-label">Nombre completo</label><input class="form-control" name="nombre" required minlength="2" maxlength="120" value="${esc(u?.nombre)}"></div>
            <div class="row g-2 mb-2">
              <div class="col-6"><label class="form-label">Usuario</label><input class="form-control" name="usuario" required minlength="3" maxlength="60" value="${esc(u?.usuario)}"></div>
              <div class="col-6"><label class="form-label">Rol</label><select class="form-select" name="rol"><option value="empleado" ${u?.rol === "empleado" ? "selected" : ""}>Empleado</option><option value="admin" ${u?.rol === "admin" ? "selected" : ""}>Administrador</option></select></div>
            </div>
            <div class="mb-2"><label class="form-label">Correo</label><input type="email" class="form-control" name="email" required value="${esc(u?.email)}"></div>
            <div class="mb-2"><label class="form-label">Contraseña ${u ? '<span class="text-muted fw-normal">(dejar vacío para conservar)</span>' : ""}</label><input type="password" class="form-control" name="password" ${u ? "" : "required"} minlength="8" autocomplete="new-password"></div>
            <div class="mb-2"><label class="form-label">Sucursal asignada</label><select class="form-select" name="sucursal_id"><option value="">Todas las sucursales</option>${sucursales.map((s) => `<option value="${s.id}" ${u?.sucursal_id === s.id ? "selected" : ""}>${esc(s.nombre)}</option>`).join("")}</select></div>
            <div class="mb-2" id="u-permisos"><label class="form-label">Permisos del empleado</label>
              ${permisos.map((p) => `<div class="form-check"><input class="form-check-input" type="checkbox" value="${p.clave}" id="perm-${p.clave}" ${u?.permisos_asignados?.includes(p.clave) ? "checked" : ""}><label class="form-check-label small" for="perm-${p.clave}"><b class="fw-600 text-capitalize">${p.clave}</b> · <span class="text-muted">${esc(p.descripcion)}</span></label></div>`).join("")}
            </div>
            <div class="form-check form-switch mb-3"><input class="form-check-input" type="checkbox" id="u-activo" ${u?.activo === false ? "" : "checked"}><label class="form-check-label small" for="u-activo">Cuenta activa</label></div>
            <div class="d-flex gap-2 justify-content-end">${u ? '<button type="button" class="btn btn-lg-ghost" id="u-cancel">Cancelar</button>' : ""}<button class="btn btn-lg-primary" type="submit">${u ? "Guardar cambios" : "Crear usuario"}</button></div>
          </form>`;
        const f = box.querySelector("form");
        const togglePerm = () => { box.querySelector("#u-permisos").style.display = f.rol.value === "admin" ? "none" : ""; };
        f.rol.addEventListener("change", togglePerm); togglePerm();
        box.querySelector("#u-cancel")?.addEventListener("click", () => renderForm());
        f.addEventListener("submit", async (ev) => {
          ev.preventDefault();
          if (!validarForm(f)) return;
          const d = datosForm(f);
          d.sucursal_id = d.sucursal_id ? Number(d.sucursal_id) : null;
          d.permisos = $$('#u-permisos input:checked', box).map((i) => i.value);
          d.activo = box.querySelector("#u-activo").checked;
          if (!d.password) delete d.password;
          const btn = f.querySelector('[type="submit"]');
          cargando(btn, true);
          try {
            if (u) await API.usuarios.actualizar(u.id, d); else await API.usuarios.crear(d);
            ok(u ? "Usuario actualizado" : "Usuario creado");
            await cargar(); renderForm();
          } catch (e) { e.errores && Object.keys(e.errores).length ? mostrarErrores(f, e.errores) : fail(e); }
          finally { cargando(btn, false); }
        });
      };

      const cargar = async () => {
        usuarios = (await API.usuarios.listar()).data;
        tbody.innerHTML = usuarios.map((u) => `
          <tr>
            <td><div class="d-flex align-items-center gap-2"><span class="lg-avatar" style="width:28px;height:28px">${esc(u.iniciales)}</span><div><b class="fw-600">${esc(u.nombre)}</b>${u.activo ? "" : ' <span class="lg-pill st-cancelado">Inactivo</span>'}<div class="sub">${esc(u.email)}</div></div></div></td>
            <td>${u.rol === "admin" ? '<span class="lg-pill delivery">Admin</span>' : '<span class="lg-pill neutral">Empleado</span>'}</td>
            <td class="small-2 text-muted">${u.rol === "admin" ? "Todos" : esc(u.permisos_asignados.join(", ") || "Ninguno")}</td>
            <td class="text-end text-nowrap"><button class="btn-icon" data-edit="${u.id}" title="Editar"><i class="bi bi-pencil"></i></button><button class="btn-icon danger" data-del="${u.id}" title="Eliminar"><i class="bi bi-trash3"></i></button></td>
          </tr>`).join("");
        tbody.querySelectorAll("[data-edit]").forEach((b) => b.addEventListener("click", () => renderForm(usuarios.find((x) => x.id === Number(b.dataset.edit)))));
        tbody.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
          const u = usuarios.find((x) => x.id === Number(b.dataset.del));
          m.hide();
          const r = await confirmar({ titulo: "Eliminar usuario", mensaje: `Se eliminará la cuenta de <b>${esc(u.nombre)}</b>. Esta acción no se puede deshacer.`, textoOk: "Eliminar", peligro: true });
          if (!r.ok) return Modales.usuarios();
          try { await API.usuarios.eliminar(u.id); ok("Usuario eliminado"); } catch (e) { fail(e); }
          Modales.usuarios();
        }));
      };

      m.el.querySelector("#u-nuevo").addEventListener("click", () => renderForm());
      m.show();
      try {
        [permisos, sucursales] = await Promise.all([API.usuarios.permisos().then((r) => r.data), API.sucursales.listar().then((r) => r.data)]);
        await cargar();
        renderForm();
      } catch (e) { fail(e); }
    },
  };

  global.UI = {
    $, $$, esc, money, num, hora, fechaCorta, hoyLargo, haceMin, plural,
    ESTADOS, ACCION_ESTADO, estadoPill, tipoPill, invPill,
    toast, ok, fail, modal, confirmar,
    validarForm, mostrarErrores, limpiarErrores, datosForm, cargando, debounce,
  };
  global.Layout = Layout;
  global.Modales = Modales;
})(window);
