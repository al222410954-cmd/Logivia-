/* ==========================================================================
   LOGIVIA · Pantalla de cocina (Kanban en tiempo real)
   - Consulta periódica al backend (polling) sin recargar la página
   - Cronómetros por pedido con indicadores de atraso
   - Avance de estado: Por preparar → En cocina → Listo → Entregado
   ========================================================================== */
(function () {
  "use strict";
  const { $, $$, esc, plural, fail, ok, tipoPill } = UI;

  const POLL_MS = 8000;
  const COLS = ["por_preparar", "en_cocina", "listo"];
  const BOTON = {
    por_preparar: { txt: "Iniciar preparación", icon: "fire", cls: "btn-lg-primary" },
    en_cocina: { txt: "Marcar como listo", icon: "check2-circle", cls: "btn-lg-success" },
    listo: { txt: "Despachar / Entregado", icon: "bag-check", cls: "btn-lg-ghost" },
  };
  const ATRAS = { en_cocina: "por_preparar", listo: "en_cocina" };

  const st = { pedidos: new Map(), conocidos: null, offset: 0, sonido: localStorage.getItem("logivia.kds.sonido") === "1", ocupados: new Set() };
  let pollTimer = null, cargando = false, audioCtx = null;

  // ---------------------------------------------------------------- tiempo
  const ahoraServidor = () => Date.now() + st.offset;
  const parseFecha = (iso) => (iso ? new Date(iso).getTime() : null);
  const fmtCrono = (ms) => {
    const s = Math.max(0, Math.floor(ms / 1000));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
    return h ? `${h}:${String(m).padStart(2, "0")}:${String(ss).padStart(2, "0")}` : `${String(m).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
  };

  function nivel(p) {
    if (p.estado === "listo") return "";
    const trans = (ahoraServidor() - parseFecha(p.creado_en)) / 60000;
    const ratio = trans / p.tiempo_estimado_min;
    return ratio > 1 ? "late" : ratio > 0.75 ? "warn" : "";
  }

  // ---------------------------------------------------------------- render
  function tarjeta(p, nuevo) {
    const b = BOTON[p.estado];
    const lv = nivel(p);
    const transMs = ahoraServidor() - parseFecha(p.creado_en);
    const pct = Math.min(100, (transMs / 60000 / p.tiempo_estimado_min) * 100);
    const listoHace = p.estado === "listo" && p.fecha_listo ? Math.max(0, Math.floor((ahoraServidor() - parseFecha(p.fecha_listo)) / 60000)) : null;
    return `
      <article class="lg-ticket ${lv} ${nuevo ? "is-new" : ""}" data-id="${p.id}" aria-label="Pedido ${esc(p.codigo)}">
        <div class="top">
          <span class="num">${esc(p.codigo)}</span>
          ${tipoPill(p.tipo)}
          ${lv === "late" ? '<span class="lg-late-badge">Atrasado</span>' : ""}
          <span class="timer" data-timer><i class="bi bi-stopwatch"></i><span>${fmtCrono(transMs)}</span></span>
        </div>
        <div class="client"><span><i class="bi bi-person me-1"></i>${esc(p.cliente)}</span><span class="text-muted">${plural(p.total_articulos, "artículo")}</span></div>
        <ul class="items">
          ${p.detalles.map((d) => `<li><b>${d.cantidad}×</b>${esc(d.producto)}${d.notas ? `<small><i class="bi bi-arrow-return-right me-1"></i>${esc(d.notas)}</small>` : ""}</li>`).join("")}
        </ul>
        ${p.notas ? `<div class="lg-note mb-2"><i class="bi bi-exclamation-diamond"></i><span>${esc(p.notas)}</span></div>` : ""}
        <div class="lg-progress"><div class="${lv === "late" ? "red" : lv === "warn" ? "amber" : "green"}" data-bar style="width:${pct}%"></div></div>
        <div class="meta"><span>Estimado ${p.tiempo_estimado_min} min</span><span>${listoHace !== null ? `Listo hace ${listoHace} min` : p.estado === "en_cocina" && p.fecha_inicio_cocina ? `En cocina desde ${new Date(parseFecha(p.fecha_inicio_cocina)).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", hour12: false })}` : `Recibido ${new Date(parseFecha(p.creado_en)).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", hour12: false })}`}</span></div>
        <div class="actions">
          ${ATRAS[p.estado] ? `<button class="btn btn-lg-ghost btn-back" data-back title="Regresar a ${UI.ESTADOS[ATRAS[p.estado]]}" aria-label="Regresar estado"><i class="bi bi-arrow-counterclockwise"></i></button>` : ""}
          <button class="btn ${b.cls} btn-adv" data-adv><i class="bi bi-${b.icon} me-1"></i>${b.txt}</button>
        </div>
      </article>`;
  }

  function render(data) {
    const nuevos = [];
    st.pedidos.clear();
    COLS.forEach((col) => {
      const lista = data.columnas[col];
      lista.forEach((p) => {
        st.pedidos.set(p.id, p);
        if (st.conocidos && !st.conocidos.has(p.id)) nuevos.push(p);
      });
      const cont = $(`[data-list="${col}"]`);
      cont.innerHTML = lista.length
        ? lista.map((p) => tarjeta(p, st.conocidos && !st.conocidos.has(p.id))).join("")
        : `<div class="lg-kds-empty"><i class="bi bi-${col === "listo" ? "bag" : col === "en_cocina" ? "fire" : "inbox"}"></i>${col === "por_preparar" ? "Sin pedidos pendientes" : col === "en_cocina" ? "Nada en preparación" : "Nada esperando despacho"}</div>`;
      $(`[data-c="${col}"]`).textContent = lista.length;
    });
    st.conocidos = new Set(st.pedidos.keys());

    const r = data.resumen;
    $("#k-por").textContent = r.por_preparar;
    $("#k-coc").textContent = r.en_cocina;
    $("#k-lis").textContent = r.listo;
    $("#k-desp").textContent = r.despachados_ultima_hora;
    $("#k-atr").textContent = r.atrasados;
    $("#k-atr-chip").classList.toggle("d-none", !r.atrasados);
    Layout.setActivos(r.por_preparar + r.en_cocina + r.listo, r.atrasados);
    document.title = `${r.por_preparar ? `(${r.por_preparar}) ` : ""}Cocina · LOGIVIA`;

    if (nuevos.some((p) => p.estado === "por_preparar")) {
      beep();
      UI.toast("info", "Nuevo pedido", nuevos.map((p) => `${p.codigo} · ${p.cliente}`).join(", "));
    }
  }

  // ---------------------------------------------------------------- datos
  async function cargar() {
    if (cargando) return;
    cargando = true;
    try {
      const r = await API.cocina.pedidos();
      st.offset = new Date(r.data.servidor_ahora).getTime() - Date.now();
      render(r.data);
      Layout.sincronizado();
      estadoConexion(true);
    } catch (e) {
      estadoConexion(false, e.message);
    } finally { cargando = false; }
  }

  function estadoConexion(okConn, msg) {
    $("#kds-dot").className = `lg-dot ${okConn ? "text-green" : "text-red"} me-1`;
    $("#kds-status").textContent = okConn ? `Actualización automática cada ${POLL_MS / 1000} s` : `Sin conexión: ${msg}`;
  }

  // ---------------------------------------------------------------- acciones
  $(".lg-kds-board").addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-adv], [data-back]");
    if (!btn) return;
    const card = btn.closest(".lg-ticket");
    const id = Number(card.dataset.id);
    if (st.ocupados.has(id)) return;
    const p = st.pedidos.get(id);
    const destino = btn.hasAttribute("data-back") ? ATRAS[p.estado] : undefined;
    st.ocupados.add(id);
    UI.cargando(btn, true, destino ? "" : "Actualizando…");
    try {
      const r = await API.cocina.avanzar(id, destino);
      card.classList.add("leaving");
      if (r.data.estado === "entregado") ok("Pedido despachado", `${p.codigo} · ${p.cliente}`);
      setTimeout(cargar, 220);
    } catch (e) {
      fail(e);
      UI.cargando(btn, false);
      cargar();
    } finally { st.ocupados.delete(id); }
  });

  // ---------------------------------------------------------------- reloj y cronómetros
  function tick() {
    $("#reloj").textContent = new Date(ahoraServidor()).toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
    $$(".lg-ticket").forEach((card) => {
      const p = st.pedidos.get(Number(card.dataset.id));
      if (!p) return;
      const ms = ahoraServidor() - parseFecha(p.creado_en);
      card.querySelector("[data-timer] span").textContent = fmtCrono(ms);
      const bar = card.querySelector("[data-bar]");
      const lv = nivel(p);
      bar.style.width = `${Math.min(100, (ms / 60000 / p.tiempo_estimado_min) * 100)}%`;
      bar.className = lv === "late" ? "red" : lv === "warn" ? "amber" : "green";
      card.classList.toggle("warn", lv === "warn");
      if (lv === "late" && !card.classList.contains("late")) {
        card.classList.add("late");
        card.querySelector(".timer").insertAdjacentHTML("beforebegin", '<span class="lg-late-badge">Atrasado</span>');
      }
    });
  }

  // ---------------------------------------------------------------- sonido
  function beep() {
    if (!st.sonido) return;
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.18].forEach((t) => {
        const o = audioCtx.createOscillator(), g = audioCtx.createGain();
        o.type = "sine"; o.frequency.value = 880;
        g.gain.setValueAtTime(0.0001, audioCtx.currentTime + t);
        g.gain.exponentialRampToValueAtTime(0.25, audioCtx.currentTime + t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + t + 0.15);
        o.connect(g).connect(audioCtx.destination);
        o.start(audioCtx.currentTime + t); o.stop(audioCtx.currentTime + t + 0.16);
      });
    } catch { /* audio no disponible */ }
  }
  function pintarSonido() {
    const b = $("#btn-sonido");
    b.setAttribute("aria-pressed", String(st.sonido));
    b.innerHTML = `<i class="bi bi-volume-${st.sonido ? "up" : "mute"}"></i>`;
    b.title = st.sonido ? "Silenciar avisos" : "Activar sonido de nuevos pedidos";
  }

  // ---------------------------------------------------------------- pantalla completa
  async function toggleFull() {
    try {
      if (!document.fullscreenElement) await document.documentElement.requestFullscreen();
      else await document.exitFullscreen();
    } catch {
      document.body.classList.toggle("kiosk"); // navegadores sin Fullscreen API
      pintarFull();
    }
  }
  function pintarFull() {
    const activo = !!document.fullscreenElement || document.body.classList.contains("kiosk");
    $("#btn-full").innerHTML = `<i class="bi bi-${activo ? "fullscreen-exit" : "arrows-fullscreen"} me-1"></i><span>${activo ? "Salir" : "Pantalla completa"}</span>`;
  }
  document.addEventListener("fullscreenchange", () => {
    document.body.classList.toggle("kiosk", !!document.fullscreenElement);
    pintarFull();
  });

  // ---------------------------------------------------------------- init
  async function init() {
    try { await Layout.init({ page: "cocina" }); } catch { return; }
    pintarSonido();
    $("#btn-sonido").addEventListener("click", () => {
      st.sonido = !st.sonido;
      localStorage.setItem("logivia.kds.sonido", st.sonido ? "1" : "0");
      pintarSonido();
      if (st.sonido) beep();
    });
    $("#btn-full").addEventListener("click", toggleFull);
    $("#btn-refrescar").addEventListener("click", cargar);
    document.addEventListener("keydown", (e) => {
      if (e.target.closest("input, textarea, select") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "f" || e.key === "F") toggleFull();
      if (e.key === "r" || e.key === "R") cargar();
    });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) cargar(); });
    await cargar();
    pollTimer = setInterval(() => { if (!document.hidden) cargar(); }, POLL_MS);
    setInterval(tick, 1000);
    tick();
  }

  init();
})();
