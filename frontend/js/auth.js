/* ==========================================================================
   LOGIVIA · Pantalla de acceso: login, recuperación y restablecimiento
   ========================================================================== */
(function () {
  "use strict";
  const { $, esc, validarForm, mostrarErrores, datosForm, cargando } = UI;

  const formLogin = $("#form-login");
  const formRec = $("#form-recuperar");
  const formReset = $("#form-reset");
  const params = new URLSearchParams(location.search);

  function aviso(el, tipo, msg) {
    const icon = { error: "exclamation-circle", success: "check-circle", info: "info-circle" }[tipo];
    el.className = `lg-login-alert ${tipo}`;
    el.innerHTML = `<i class="bi bi-${icon}"></i><span>${esc(msg)}</span>`;
  }
  const ocultar = (el) => el.classList.add("d-none");

  function mostrar(form) {
    [formLogin, formRec, formReset].forEach((f) => f.classList.toggle("d-none", f !== form));
    form.querySelector("input")?.focus();
  }

  const destinoPorPermisos = (u) => {
    const p = u.rol === "admin" ? ["operacion"] : u.permisos;
    if (p.includes("operacion")) return "dashboard.html";
    if (p.includes("inventario") || p.includes("recetas")) return "inventario.html";
    if (p.includes("cocina")) return "cocina.html";
    return null;
  };

  // Si ya hay sesión válida, ir directo al sistema.
  const sesion = API.Session.get();
  if (sesion && !params.get("reset") && !params.get("motivo")) {
    location.replace(destinoPorPermisos(sesion.usuario) || "dashboard.html");
    return;
  }

  const motivos = {
    expirada: ["info", "Tu sesión expiró. Vuelve a iniciar sesión."],
    logout: ["success", "Cerraste sesión correctamente."],
    permisos: ["error", "Tu usuario no tiene módulos asignados. Contacta al administrador."],
  };
  if (motivos[params.get("motivo")]) aviso($("#login-alert"), ...motivos[params.get("motivo")]);

  // ------------------------------------------------------------ sucursales
  async function cargarSucursales() {
    const sel = $("#sucursal");
    try {
      const r = await API.auth.sucursales();
      if (!r.data.length) { sel.innerHTML = '<option value="">No hay sucursales activas</option>'; return; }
      const ultima = localStorage.getItem("logivia.ultimaSucursal");
      sel.innerHTML = r.data.map((s) => `<option value="${s.id}" ${String(s.id) === ultima ? "selected" : ""}>${esc(s.nombre)}</option>`).join("");
    } catch (e) {
      sel.innerHTML = '<option value="">Sin conexión con el servidor</option>';
      aviso($("#login-alert"), "error", `${e.message} Verifica que el backend esté en ejecución.`);
    }
  }

  // ------------------------------------------------------------ mostrar/ocultar contraseña
  $("#toggle-pass").addEventListener("click", (ev) => {
    const input = $("#password");
    const visible = input.type === "text";
    input.type = visible ? "password" : "text";
    const btn = ev.currentTarget;
    btn.innerHTML = `<i class="bi bi-${visible ? "eye-slash" : "eye"}"></i>`;
    btn.setAttribute("aria-label", visible ? "Mostrar contraseña" : "Ocultar contraseña");
    btn.title = btn.getAttribute("aria-label");
  });

  // ------------------------------------------------------------ login
  formLogin.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    ocultar($("#login-alert"));
    if (!validarForm(formLogin)) return;
    const d = datosForm(formLogin);
    const btn = $("#btn-login");
    cargando(btn, true, "Verificando…");
    try {
      const r = await API.auth.login({ usuario: d.usuario, password: d.password, sucursal_id: Number(d.sucursal_id) });
      API.Session.set(r.data, $("#recordar").checked);
      localStorage.setItem("logivia.ultimaSucursal", d.sucursal_id);
      const destino = destinoPorPermisos(r.data.usuario);
      if (!destino) { API.Session.clear(); throw new API.ApiError("Tu usuario no tiene módulos asignados.", 403); }
      btn.innerHTML = '<i class="bi bi-check2"></i> Acceso concedido';
      location.replace(destino);
    } catch (e) {
      cargando(btn, false);
      if (e.status === 422 && e.errores) mostrarErrores(formLogin, e.errores);
      aviso($("#login-alert"), "error", e.message);
      $("#password").value = "";
      if (e.status === 401) $("#password").focus();
    }
  });

  // ------------------------------------------------------------ recuperar
  $("#link-recuperar").addEventListener("click", (ev) => {
    ev.preventDefault();
    const u = $("#usuario").value.trim();
    if (u.includes("@")) $("#rec-email").value = u;
    ocultar($("#rec-alert"));
    mostrar(formRec);
  });
  document.querySelectorAll("[data-volver]").forEach((a) => a.addEventListener("click", (ev) => {
    ev.preventDefault();
    history.replaceState(null, "", "login.html");
    mostrar(formLogin);
  }));

  formRec.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!validarForm(formRec)) return;
    const btn = formRec.querySelector('[type="submit"]');
    cargando(btn, true, "Enviando…");
    try {
      const r = await API.auth.recuperar(datosForm(formRec).email);
      aviso($("#rec-alert"), "success", `${r.mensaje} (En instalación local el enlace se muestra en la consola del servidor.)`);
    } catch (e) {
      aviso($("#rec-alert"), "error", e.message);
    } finally { cargando(btn, false); }
  });

  // ------------------------------------------------------------ restablecer
  const token = params.get("reset");
  if (token) mostrar(formReset);
  formReset.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!validarForm(formReset)) return;
    const d = datosForm(formReset);
    if (d.password !== d.confirmar) return mostrarErrores(formReset, { confirmar: "Las contraseñas no coinciden." });
    const btn = formReset.querySelector('[type="submit"]');
    cargando(btn, true);
    try {
      const r = await API.auth.restablecer(token, d.password);
      history.replaceState(null, "", "login.html");
      mostrar(formLogin);
      aviso($("#login-alert"), "success", r.mensaje);
    } catch (e) {
      if (e.errores && e.errores.password) mostrarErrores(formReset, e.errores);
      aviso($("#reset-alert"), "error", e.message);
    } finally { cargando(btn, false); }
  });

  cargarSucursales();
})();
