/* ==========================================================================
   LOGIVIA · Panel de operación (dashboard)
   ========================================================================== */
(function () {
  "use strict";
  const { $, $$, esc, money, num, haceMin, plural, estadoPill, tipoPill, fail, hoyLargo, ESTADOS } = UI;

  const REFRESCO_MS = 15000;
  const params = new URLSearchParams(location.search);
  const estado = {
    filtro: ["por_preparar", "en_cocina", "listo", "entregado", "cancelado"].includes(params.get("estado")) ? params.get("estado") : "activos",
    tipo: "",
    q: "",
    pedidos: [],
    vistos: new Set(),
    primeraCarga: true,
  };
  let chart = null, timer = null, cargando = false;

  // ---------------------------------------------------------------- estadísticas
  function renderStats(s) {
    $("#s-pedidos").textContent = s.pedidos_hoy;
    const v = s.variacion_vs_ayer;
    $("#s-variacion").innerHTML = `<span class="${v >= 0 ? "lg-badge-up" : "lg-badge-down"}"><i class="bi bi-arrow-${v >= 0 ? "up" : "down"}-short"></i>${v >= 0 ? "+" : ""}${num(v, 1)}% vs. ayer</span>`;
    $("#s-pedidos-hint").textContent = `${s.activos} activos · ${s.completados} completados`;

    if (s.entregas_a_tiempo === null) {
      $("#s-atiempo").textContent = "—";
      $("#s-atiempo-hint").textContent = "Aún no hay entregas registradas hoy";
    } else {
      $("#s-atiempo").textContent = `${s.entregas_a_tiempo}%`;
      $("#s-atiempo-hint").textContent = `Tiempo promedio de entrega: ${s.tiempo_promedio_entrega} min`;
    }
    $("#s-meta").innerHTML = `<span class="lg-badge-meta ${s.entregas_a_tiempo >= s.meta_a_tiempo ? "ok" : ""}">Meta ${s.meta_a_tiempo}%</span>`;

    $("#s-ratio").textContent = s.pedidos_hoy ? `${s.porcentaje_delivery}% / ${s.porcentaje_pickup}%` : "— / —";
    $("#s-bar-del").style.width = `${s.porcentaje_delivery}%`;
    $("#s-bar-pick").style.width = `${s.porcentaje_pickup}%`;

    $("#r-ventas").textContent = money(s.ventas_hoy);
    $("#r-ticket").textContent = money(s.ticket_promedio);
    $("#r-ayer").textContent = s.pedidos_ayer;
    $("#r-cancel").textContent = s.cancelados;
    $("#r-atras").innerHTML = s.atrasados ? `<span class="text-red">${s.atrasados}</span>` : "0";
    $("#foot-importes").textContent = `Importes en MXN · Ventas de hoy ${money(s.ventas_hoy)}`;

    const n = s.por_estado;
    $$("[data-n]").forEach((el) => {
      const k = el.dataset.n;
      el.textContent = k === "activos" ? s.activos : n[k] ?? 0;
    });
    Layout.setActivos(s.activos, s.atrasados);
    renderFlujo(s);
    renderChart(s.pedidos_por_hora);
  }

  function renderFlujo(s) {
    const n = s.por_estado;
    const filas = [
      ["por_preparar", "hourglass-split", "Por preparar", "Esperando entrar a cocina", "var(--lg-orange-2)"],
      ["en_cocina", "fire", "En cocina", "En preparación", "#CBD2DC"],
      ["listo", "check2-circle", "Listos para despacho", "Esperando entrega", "#34D399"],
      ["entregado", "bag-check", "Entregados hoy", `Promedio ${s.tiempo_promedio_entrega ?? "—"} min`, "#93C5FD"],
    ];
    $("#flujo").innerHTML = filas.map(([k, ic, t, sub, color]) => `
      <div class="lg-flow-row cursor-pointer" data-ir="${k}" role="button" tabindex="0">
        <span class="ico" style="color:${color}"><i class="bi bi-${ic}"></i></span>
        <span class="name">${t}<small>${sub}</small></span>
        <span class="n">${n[k] ?? 0}</span>
      </div>`).join("") + (s.atrasados ? `<div class="lg-alert danger mt-2 py-2"><i class="bi bi-alarm ico"></i><div class="txt"><b>${plural(s.atrasados, "pedido atrasado", "pedidos atrasados")}</b></div></div>` : "");
    $$("#flujo [data-ir]").forEach((el) => el.addEventListener("click", () => cambiarFiltro(el.dataset.ir)));
  }

  function renderChart(datos) {
    const ahora = new Date().getHours();
    const desde = Math.min(Math.max(0, datos.findIndex((x) => x > 0)), Math.max(0, ahora - 5));
    const horas = [];
    for (let h = desde; h <= Math.max(ahora, desde); h++) horas.push(h);
    const labels = horas.map((h) => `${String(h).padStart(2, "0")}:00`);
    const valores = horas.map((h) => datos[h]);
    if (chart) {
      chart.data.labels = labels;
      chart.data.datasets[0].data = valores;
      chart.update("none");
      return;
    }
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = "#9299A5";
    chart = new Chart($("#chart-horas"), {
      type: "bar",
      data: { labels, datasets: [{ label: "Pedidos", data: valores, backgroundColor: "rgba(255,121,0,.85)", hoverBackgroundColor: "#FF9A35", borderRadius: 6, maxBarThickness: 34 }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: { duration: 600 },
        plugins: { legend: { display: false }, tooltip: { backgroundColor: "#20252F", borderColor: "#343B47", borderWidth: 1, padding: 10, callbacks: { label: (c) => ` ${plural(c.raw, "pedido")}` } } },
        scales: {
          x: { grid: { display: false }, border: { color: "#292F39" } },
          y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "rgba(255,255,255,.05)" }, border: { display: false } },
        },
      },
    });
  }

  // ---------------------------------------------------------------- alertas
  function renderAlertas(lista) {
    $("#alertas").innerHTML = lista.map((a) => `
      <div class="lg-alert ${esc(a.nivel)}" role="${a.nivel === "danger" ? "alert" : "status"}">
        <i class="bi bi-${esc(a.icono)} ico"></i>
        <div class="txt"><b>${esc(a.titulo)}</b><span>${esc(a.detalle)}</span></div>
        ${a.accion ? `<a class="act" href="${esc(a.accion.url)}">${esc(a.accion.texto)} <i class="bi bi-arrow-right"></i></a>` : ""}
      </div>`).join("");
    // Enlaces internos al propio dashboard: aplicar filtro sin recargar
    $$('#alertas a[href^="dashboard.html"]').forEach((a) => a.addEventListener("click", (ev) => {
      ev.preventDefault();
      cambiarFiltro(new URL(a.href).searchParams.get("estado") || "activos");
    }));
  }

  // ---------------------------------------------------------------- pedidos
  function filaPedido(p) {
    const nuevo = !estado.primeraCarga && !estado.vistos.has(p.id);
    const activo = ["por_preparar", "en_cocina", "listo"].includes(p.estado);
    const tarde = p.atrasado && activo && p.estado !== "listo";
    const siguiente = p.transiciones.find((t) => ["en_cocina", "listo", "entregado"].includes(t) && !(p.estado === "listo" && t === "en_cocina"));
    return `
      <tr data-id="${p.id}" class="${nuevo ? "is-new lg-row-enter" : ""} ${tarde ? "is-late" : ""}">
        <td><span class="id ${p.estado === "por_preparar" && p.minutos_transcurridos < 5 ? "text-orange" : ""}">${esc(p.codigo)}</span></td>
        <td>
          <div class="fw-600">${esc(p.cliente)}</div>
          <div class="sub">${plural(p.total_articulos, "producto")} · ${haceMin(p.minutos_transcurridos)}${tarde ? '<i class="bi bi-alarm lg-late-ico" title="Atrasado"></i>' : ""}</div>
        </td>
        <td>${tipoPill(p.tipo)}</td>
        <td>${estadoPill(p.estado)}</td>
        <td class="num">${money(p.total)}</td>
        <td class="text-end text-nowrap">
          <button class="btn-link-lg" data-act="detalle">Ver detalle <i class="bi bi-arrow-up-right"></i></button>
          <div class="dropdown d-inline-block">
            <button class="btn-icon" data-bs-toggle="dropdown" aria-expanded="false" aria-label="Más acciones" data-act="menu"><i class="bi bi-three-dots"></i></button>
            <ul class="dropdown-menu dropdown-menu-end">
              ${siguiente ? `<li><button class="dropdown-item" data-act="avanzar"><i class="bi bi-${UI.ACCION_ESTADO[siguiente].icon}"></i>${UI.ACCION_ESTADO[siguiente].txt}</button></li>` : ""}
              ${p.editable ? '<li><button class="dropdown-item" data-act="editar"><i class="bi bi-pencil"></i>Editar pedido</button></li>' : ""}
              <li><button class="dropdown-item" data-act="detalle"><i class="bi bi-eye"></i>Ver detalle</button></li>
              ${p.transiciones.includes("cancelado") ? '<li><hr class="dropdown-divider"></li><li><button class="dropdown-item text-danger" data-act="cancelar"><i class="bi bi-x-circle"></i>Cancelar pedido</button></li>' : ""}
            </ul>
          </div>
        </td>
      </tr>`;
  }

  function renderPedidos() {
    const lista = estado.pedidos;
    const tb = $("#tbody-pedidos");
    if (!lista.length) {
      const msg = estado.q || estado.tipo ? "No hay pedidos que coincidan con la búsqueda." : estado.filtro === "activos" ? "No hay pedidos activos. ¡Todo al día!" : "Sin pedidos en este estado.";
      tb.innerHTML = `<tr><td colspan="6"><div class="lg-empty"><i class="bi bi-inbox"></i>${msg}</div></td></tr>`;
    } else {
      tb.innerHTML = lista.map(filaPedido).join("");
    }
    lista.forEach((p) => estado.vistos.add(p.id));
    estado.primeraCarga = false;
    const etiqueta = { activos: "activos", entregado: "entregados hoy", cancelado: "cancelados" }[estado.filtro] || (ESTADOS[estado.filtro] || "").toLowerCase();
    $("#t-pedidos-tipo").textContent = etiqueta;
    $("#c-pedidos").textContent = plural(lista.length, "pedido");
    $("#foot-mostrando").textContent = `Mostrando ${plural(lista.length, "pedido")} ${etiqueta}`;
  }

  $("#tbody-pedidos").addEventListener("click", (ev) => {
    const tr = ev.target.closest("tr[data-id]");
    if (!tr) return;
    const p = estado.pedidos.find((x) => x.id === Number(tr.dataset.id));
    const act = ev.target.closest("[data-act]")?.dataset.act;
    if (act === "menu") return;
    if (act === "avanzar") return Pedidos.avanzar(p);
    if (act === "editar") return Pedidos.editar(p.id);
    if (act === "cancelar") return Pedidos.cancelar(p);
    if (ev.target.closest(".dropdown-menu")) return;
    Pedidos.verDetalle(p.id);
  });

  async function cargarPedidos() {
    const filtro = estado.filtro;
    const p = { estado: filtro, tipo: estado.tipo, q: estado.q };
    if (["entregado", "cancelado"].includes(filtro)) p.fecha = "hoy";
    const r = await API.pedidos.listar(p);
    if (filtro !== estado.filtro) return; // respuesta obsoleta
    estado.pedidos = r.data;
    renderPedidos();
  }

  function cambiarFiltro(f) {
    estado.filtro = f;
    $$("#tabs-estado button").forEach((b) => b.classList.toggle("active", b.dataset.estado === f));
    const url = new URL(location.href);
    if (f === "activos") url.searchParams.delete("estado"); else url.searchParams.set("estado", f);
    history.replaceState(null, "", url);
    $("#tbody-pedidos").innerHTML = '<tr><td colspan="6"><span class="lg-skel"></span></td></tr>';
    cargarPedidos().catch(fail);
    document.querySelector(".lg-table-pedidos")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // ---------------------------------------------------------------- ciclo
  async function refrescar() {
    if (cargando) return;
    cargando = true;
    try {
      const [s, a] = await Promise.all([API.dashboard.estadisticas(), API.dashboard.alertas(), cargarPedidos()]);
      renderStats(s.data);
      renderAlertas(a.data);
      Layout.sincronizado();
      $("#chip-vivo").className = "lg-chip green";
    } catch (e) {
      $("#chip-vivo").className = "lg-chip red";
      if (e.status !== 401) fail(e, "Error al actualizar");
    } finally { cargando = false; }
  }

  function programar() {
    clearInterval(timer);
    timer = setInterval(() => { if (!document.hidden) refrescar(); }, REFRESCO_MS);
  }

  async function init() {
    try { await Layout.init({ page: "operacion" }); } catch { return; }
    $("#txt-hoy").textContent = hoyLargo();
    if (!Layout.puede("cocina")) $("#btn-ver-cocina").classList.add("d-none");
    $$("#tabs-estado button").forEach((b) => {
      b.classList.toggle("active", b.dataset.estado === estado.filtro);
      b.addEventListener("click", () => cambiarFiltro(b.dataset.estado));
    });
    $("#f-tipo").addEventListener("change", (e) => { estado.tipo = e.target.value; cargarPedidos().catch(fail); });
    $("#f-buscar").addEventListener("input", UI.debounce((e) => { estado.q = e.target.value.trim(); cargarPedidos().catch(fail); }, 300));
    $("#btn-nuevo").addEventListener("click", () => Pedidos.nuevo());
    Pedidos.onChange(refrescar);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refrescar(); });
    await refrescar();
    programar();
  }

  init();
})();
