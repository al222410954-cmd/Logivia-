/* ==========================================================================
   LOGIVIA · Inventario de insumos y recetas
   ========================================================================== */
(function () {
  "use strict";
  const { $, $$, esc, money, num, plural, invPill, modal, confirmar, ok, fail, cargando, validarForm, mostrarErrores, datosForm, fechaCorta, debounce } = UI;

  const params = new URLSearchParams(location.search);
  const st = {
    insumos: [],
    categorias: [],
    unidades: ["kg", "g", "l", "ml", "pz", "paq", "caja", "rollo"],
    recetas: [],
    productos: [],
    recetaId: null,
    porciones: 1,
    filtros: { q: "", categoria_id: "", estado: params.get("estado") || "" },
    flashId: null,
  };
  let chartCostos = null;
  let puedeInv = false, puedeRec = false;

  // ===================================================================== INSUMOS
  async function cargarInsumos() {
    const r = await API.insumos.listar(st.filtros);
    st.insumos = r.data;
    renderResumen(r.resumen);
    renderInsumos();
  }

  function renderResumen(res) {
    $("#r-total").textContent = res.total;
    $("#r-normal").textContent = res.normal;
    $("#r-bajo").textContent = res.bajo;
    $("#r-agotado").textContent = res.agotado;
    $("#r-valor").textContent = money(res.valor_inventario);
    $$("#resumen button[data-estado]").forEach((b) => b.classList.toggle("active", b.dataset.estado === st.filtros.estado && st.filtros.estado !== ""));
    const alertas = [];
    if (res.agotado) alertas.push(`<b>${plural(res.agotado, "insumo agotado", "insumos agotados")}</b>`);
    if (res.bajo) alertas.push(`<b>${plural(res.bajo, "insumo", "insumos")} con bajo stock</b>`);
    $("#alerta-stock").innerHTML = alertas.length ? `
      <div class="lg-alert ${res.agotado ? "danger" : "warning"}">
        <i class="bi bi-exclamation-triangle ico"></i>
        <div class="txt">${alertas.join(' <span class="mx-1">·</span> ')} <span>Registra una entrada para reponer existencias.</span></div>
        <a href="#" class="act" id="ver-alertas">Ver insumos con alerta <i class="bi bi-arrow-right"></i></a>
      </div>` : "";
    $("#ver-alertas")?.addEventListener("click", (e) => { e.preventDefault(); setFiltroEstado("alerta"); });
  }

  function renderInsumos() {
    const tb = $("#tbody-insumos");
    $("#c-insumos").textContent = st.insumos.length;
    $("#foot-insumos").textContent = `Mostrando ${plural(st.insumos.length, "insumo")}`;
    if (!st.insumos.length) {
      tb.innerHTML = `<tr><td colspan="7"><div class="lg-empty"><i class="bi bi-search"></i>No se encontraron insumos con esos filtros.</div></td></tr>`;
      return;
    }
    tb.innerHTML = st.insumos.map((i) => {
      const ref = Math.max(i.stock_minimo * 2, i.stock_actual, 1);
      const pct = Math.min(100, (i.stock_actual / ref) * 100);
      const color = i.estado === "agotado" ? "red" : i.estado === "bajo" ? "amber" : "green";
      return `
      <tr data-id="${i.id}" class="row-${i.estado} ${st.flashId === i.id ? "flash" : ""}">
        <td><div class="fw-600">${esc(i.nombre)}</div><div class="sub">${i.en_recetas ? plural(i.en_recetas, "receta") : "Sin receta"} · ${money(i.costo_unitario)}/${esc(i.unidad)}</div></td>
        <td><span class="lg-cat">${esc(i.categoria)}</span></td>
        <td class="stock"><span class="num">${num(i.stock_actual, 3)}</span><div class="lg-progress"><div class="${color}" style="width:${pct}%"></div></div></td>
        <td>${esc(i.unidad)}</td>
        <td class="tabular text-muted">${num(i.stock_minimo, 3)}</td>
        <td>${invPill(i.estado)}</td>
        <td class="text-end text-nowrap">
          ${puedeInv ? `
          <button class="btn-icon success" data-act="entrada" title="Registrar entrada"><i class="bi bi-plus-circle"></i></button>
          <button class="btn-icon" data-act="salida" title="Registrar salida" ${i.stock_actual <= 0 ? "disabled" : ""}><i class="bi bi-dash-circle"></i></button>
          <div class="dropdown d-inline-block">
            <button class="btn-icon" data-bs-toggle="dropdown" aria-expanded="false" aria-label="Más acciones"><i class="bi bi-three-dots"></i></button>
            <ul class="dropdown-menu dropdown-menu-end">
              <li><button class="dropdown-item" data-act="historial"><i class="bi bi-clock-history"></i>Historial de movimientos</button></li>
              <li><button class="dropdown-item" data-act="editar"><i class="bi bi-pencil"></i>Editar insumo</button></li>
              <li><hr class="dropdown-divider"></li>
              <li><button class="dropdown-item text-danger" data-act="eliminar"><i class="bi bi-trash3"></i>Eliminar</button></li>
            </ul>
          </div>` : '<span class="small-2 text-muted">Solo lectura</span>'}
        </td>
      </tr>`;
    }).join("");
    st.flashId = null;
  }

  $("#tbody-insumos").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-act]");
    if (!b) return;
    const ins = st.insumos.find((x) => x.id === Number(b.closest("tr").dataset.id));
    ({ entrada: () => formMovimiento(ins, "entrada"), salida: () => formMovimiento(ins, "salida"), historial: () => historial(ins), editar: () => formInsumo(ins), eliminar: () => eliminarInsumo(ins) })[b.dataset.act]?.();
  });

  function setFiltroEstado(v) {
    st.filtros.estado = v;
    $("#f-estado").value = v;
    cargarInsumos().catch(fail);
  }

  // ------------------------------------------------------------- formulario insumo
  function formInsumo(ins = null) {
    const opcCat = st.categorias.map((c) => `<option value="${c.id}" ${ins?.categoria_id === c.id ? "selected" : ""}>${esc(c.nombre)}</option>`).join("");
    const opcUni = st.unidades.map((u) => `<option value="${u}" ${ins?.unidad === u ? "selected" : ""}>${u}</option>`).join("");
    const m = modal({
      id: "m-insumo", icon: ins ? "pencil-square" : "box-seam", title: ins ? `Editar insumo` : "Nuevo insumo",
      body: `<form id="f-insumo" novalidate>
        <div class="mb-3"><label class="form-label">Nombre del insumo</label><input class="form-control" name="nombre" required minlength="2" maxlength="120" value="${esc(ins?.nombre)}" placeholder="Ej. Queso manchego"></div>
        <div class="row g-3 mb-3">
          <div class="col-7"><label class="form-label">Categoría</label><select class="form-select" name="categoria_id" required><option value="">Selecciona…</option>${opcCat}</select></div>
          <div class="col-5"><label class="form-label">Unidad de medida</label><select class="form-select" name="unidad" required>${opcUni}</select></div>
        </div>
        <div class="row g-3 mb-3">
          <div class="col-4"><label class="form-label">${ins ? "Stock actual" : "Stock inicial"}</label><input type="number" step="0.001" min="0" class="form-control" name="stock_actual" required value="${ins ? ins.stock_actual : 0}"></div>
          <div class="col-4"><label class="form-label">Stock mínimo</label><input type="number" step="0.001" min="0" class="form-control" name="stock_minimo" required value="${ins ? ins.stock_minimo : ""}"></div>
          <div class="col-4"><label class="form-label">Costo unitario</label><input type="number" step="0.01" min="0" class="form-control" name="costo_unitario" value="${ins ? ins.costo_unitario : 0}"></div>
        </div>
        ${ins ? '<div class="form-text"><i class="bi bi-info-circle me-1"></i>Si modificas el stock actual se registrará un movimiento de <b>ajuste</b>. Para compras o mermas usa entradas y salidas.</div>' : '<div class="form-text">El stock inicial se registra como una entrada de inventario.</div>'}
      </form>`,
      footer: `<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Cancelar</button><button class="btn btn-lg-primary" type="submit" form="f-insumo">${ins ? "Guardar cambios" : "Registrar insumo"}</button>`,
    });
    const f = m.el.querySelector("form");
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!validarForm(f)) return;
      const d = datosForm(f);
      d.categoria_id = Number(d.categoria_id);
      const btn = m.el.querySelector('[type="submit"]');
      cargando(btn, true);
      try {
        const r = ins ? await API.insumos.actualizar(ins.id, d) : await API.insumos.crear(d);
        ok(ins ? "Insumo actualizado" : "Insumo registrado", r.data.nombre);
        st.flashId = r.data.id;
        m.hide();
        await Promise.all([cargarInsumos(), recargarReceta()]);
      } catch (e) { e.errores && Object.keys(e.errores).length ? mostrarErrores(f, e.errores) : fail(e); }
      finally { cargando(btn, false); }
    });
    m.show();
  }

  async function eliminarInsumo(ins) {
    const r = await confirmar({ titulo: "Eliminar insumo", mensaje: `¿Eliminar <b>${esc(ins.nombre)}</b> y su historial de movimientos? Esta acción no se puede deshacer.`, textoOk: "Eliminar", peligro: true });
    if (!r.ok) return;
    try { await API.insumos.eliminar(ins.id); ok("Insumo eliminado"); await cargarInsumos(); }
    catch (e) { fail(e); }
  }

  // ------------------------------------------------------------- entradas / salidas
  function formMovimiento(ins, tipo) {
    const entrada = tipo === "entrada";
    const m = modal({
      id: "m-mov", icon: entrada ? "box-arrow-in-down" : "box-arrow-up", title: `${entrada ? "Entrada" : "Salida"} de inventario`,
      body: `<form id="f-mov" novalidate>
        <div class="lg-consumo-box mb-3 d-flex justify-content-between align-items-center">
          <div><b class="fw-600">${esc(ins.nombre)}</b><div class="small-2 text-muted">${esc(ins.categoria)}</div></div>
          <div class="text-end"><div class="small-2 text-muted">Stock actual</div><b class="tabular">${num(ins.stock_actual, 3)} ${esc(ins.unidad)}</b></div>
        </div>
        <div class="mb-3"><label class="form-label">Cantidad (${esc(ins.unidad)})</label>
          <input type="number" step="0.001" min="0" data-positive="1" ${entrada ? "" : `max="${ins.stock_actual}"`} class="form-control" name="cantidad" required autofocus>
          <div class="form-text" id="mov-prev">&nbsp;</div></div>
        <div><label class="form-label">Motivo</label>
          <select class="form-select mb-2" id="mov-motivo-sel">
            ${(entrada ? ["Compra a proveedor", "Devolución de cliente", "Transferencia entre sucursales", "Otro"] : ["Merma / caducidad", "Uso interno", "Producto dañado", "Transferencia entre sucursales", "Otro"]).map((x) => `<option>${x}</option>`).join("")}
          </select>
          <input class="form-control" name="motivo" maxlength="255" placeholder="Detalle (opcional)"></div>
      </form>`,
      footer: `<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Cancelar</button><button class="btn ${entrada ? "btn-lg-success" : "btn-lg-primary"}" type="submit" form="f-mov"><i class="bi bi-check2 me-1"></i>Registrar ${tipo}</button>`,
    });
    const f = m.el.querySelector("form");
    f.cantidad.addEventListener("input", () => {
      const c = Number(f.cantidad.value || 0);
      const res = entrada ? ins.stock_actual + c : ins.stock_actual - c;
      m.el.querySelector("#mov-prev").innerHTML = c > 0 ? `Stock resultante: <b class="${res < 0 ? "text-red" : res <= ins.stock_minimo ? "text-orange-2" : "text-green"}">${num(res, 3)} ${esc(ins.unidad)}</b>` : "&nbsp;";
    });
    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!validarForm(f)) return;
      const sel = m.el.querySelector("#mov-motivo-sel").value;
      const det = f.motivo.value.trim();
      const motivo = sel === "Otro" ? det || "Otro" : det ? `${sel}: ${det}` : sel;
      const btn = m.el.querySelector('[type="submit"]');
      cargando(btn, true);
      try {
        const r = await (entrada ? API.insumos.entrada : API.insumos.salida)(ins.id, { cantidad: Number(f.cantidad.value), motivo });
        ok(r.mensaje, `${ins.nombre}: ${num(r.data.insumo.stock_actual, 3)} ${ins.unidad}`);
        st.flashId = ins.id;
        m.hide();
        await Promise.all([cargarInsumos(), recargarReceta()]);
      } catch (e) { e.errores && e.errores.cantidad ? mostrarErrores(f, e.errores) : fail(e); }
      finally { cargando(btn, false); }
    });
    m.show();
  }

  const ETQ_MOV = { entrada: "Entrada", salida: "Salida", consumo_pedido: "Consumo pedido", devolucion_pedido: "Devolución pedido", ajuste: "Ajuste" };
  const filaMov = (mv, conInsumo) => {
    const signo = ["entrada", "devolucion_pedido"].includes(mv.tipo) ? "+" : mv.tipo === "ajuste" ? (mv.stock_resultante >= mv.stock_anterior ? "+" : "−") : "−";
    return `<tr>
      <td class="small text-nowrap">${fechaCorta(mv.creado_en)}</td>
      ${conInsumo ? `<td><b class="fw-600">${esc(mv.insumo)}</b></td>` : ""}
      <td><span class="lg-mov-${mv.tipo} fw-600">${ETQ_MOV[mv.tipo] || mv.tipo}</span>${mv.pedido ? ` <span class="text-muted small">${esc(mv.pedido)}</span>` : ""}</td>
      <td class="num lg-mov-${mv.tipo}">${signo}${num(mv.cantidad, 3)} ${esc(mv.unidad || "")}</td>
      <td class="tabular text-muted">${num(mv.stock_anterior, 3)} → <span class="text-body">${num(mv.stock_resultante, 3)}</span></td>
      <td class="small text-muted">${esc(mv.motivo || "")}${mv.usuario ? `<div class="small-2">${esc(mv.usuario)}</div>` : ""}</td>
    </tr>`;
  };

  async function historial(ins) {
    const m = modal({ id: "m-hist", size: "modal-xl", icon: "clock-history", title: `Historial · ${esc(ins.nombre)}`, body: '<span class="lg-skel"></span>' });
    m.show();
    try {
      const r = await API.insumos.movimientos(ins.id);
      m.el.querySelector(".modal-body").innerHTML = r.data.length
        ? `<div class="table-responsive"><table class="table lg-table"><thead><tr><th>Fecha</th><th>Tipo</th><th>Cantidad</th><th>Stock</th><th>Motivo</th></tr></thead><tbody>${r.data.map((x) => filaMov(x, false)).join("")}</tbody></table></div>`
        : '<div class="lg-empty"><i class="bi bi-inbox"></i>Sin movimientos registrados.</div>';
    } catch (e) { fail(e); }
  }

  async function movimientosGenerales() {
    const m = modal({
      id: "m-movs", size: "modal-xl", icon: "arrow-left-right", title: "Movimientos de inventario",
      body: `<div class="d-flex justify-content-between mb-3 gap-2 flex-wrap">
        <div class="lg-tabs" id="mv-tabs">${[["", "Todos"], ["entrada", "Entradas"], ["salida", "Salidas"], ["consumo_pedido", "Consumo pedidos"], ["devolucion_pedido", "Devoluciones"], ["ajuste", "Ajustes"]].map(([k, t], i) => `<button class="${i === 0 ? "active" : ""}" data-tipo="${k}">${t}</button>`).join("")}</div>
        <span class="small text-muted align-self-center">Últimos 100 movimientos</span></div>
        <div id="mv-tabla"><span class="lg-skel"></span></div>`,
    });
    const cargar = async (tipo) => {
      m.el.querySelector("#mv-tabla").innerHTML = '<span class="lg-skel"></span>';
      try {
        const r = await API.insumos.movimientosGenerales({ tipo, limite: 100 });
        m.el.querySelector("#mv-tabla").innerHTML = r.data.length
          ? `<div class="table-responsive"><table class="table lg-table"><thead><tr><th>Fecha</th><th>Insumo</th><th>Tipo</th><th>Cantidad</th><th>Stock</th><th>Motivo</th></tr></thead><tbody>${r.data.map((x) => filaMov(x, true)).join("")}</tbody></table></div>`
          : '<div class="lg-empty"><i class="bi bi-inbox"></i>Sin movimientos.</div>';
      } catch (e) { fail(e); }
    };
    m.el.querySelector("#mv-tabs").addEventListener("click", (ev) => {
      const b = ev.target.closest("button"); if (!b) return;
      $$("#mv-tabs button", m.el).forEach((x) => x.classList.toggle("active", x === b));
      cargar(b.dataset.tipo);
    });
    m.show();
    cargar("");
  }

  // ===================================================================== RECETAS
  async function cargarRecetas(seleccionar) {
    st.recetas = (await API.recetas.listar()).data;
    const sel = $("#sel-receta");
    if (!st.recetas.length) {
      sel.innerHTML = '<option value="">No hay recetas registradas</option>';
      st.recetaId = null;
      $("#receta-detalle").innerHTML = '<div class="lg-empty"><i class="bi bi-journal-plus"></i>Crea tu primera receta para calcular consumos y costos.</div>';
      toggleRecetaBtns();
      return;
    }
    const id = seleccionar ?? st.recetaId ?? Number(localStorage.getItem("logivia.receta")) ?? null;
    st.recetaId = st.recetas.some((r) => r.id === id) ? id : st.recetas[0].id;
    sel.innerHTML = st.recetas.map((r) => `<option value="${r.id}" ${r.id === st.recetaId ? "selected" : ""}>${esc(r.nombre)}${r.producto ? "" : " (sin producto)"}</option>`).join("");
    toggleRecetaBtns();
    await recargarReceta();
  }

  function toggleRecetaBtns() {
    const hay = !!st.recetaId;
    $("#btn-editar-receta").disabled = !hay;
    $("#btn-eliminar-receta").disabled = !hay;
  }

  async function recargarReceta() {
    if (!st.recetaId) return;
    try {
      const r = await API.recetas.obtener(st.recetaId, st.porciones);
      renderReceta(r.data);
    } catch (e) { fail(e); }
  }

  function renderReceta(rc) {
    const c = rc.consumo;
    const box = $("#receta-detalle");
    box.innerHTML = `
      <div class="lg-receta-head">
        <div>
          <h3>${esc(rc.nombre)}</h3>
          <div class="small text-muted mt-1">${rc.producto ? `<i class="bi bi-link-45deg text-orange"></i> ${esc(rc.producto)} · ${money(rc.precio_venta)}` : '<i class="bi bi-exclamation-circle text-orange-2"></i> Sin producto del menú vinculado'}</div>
        </div>
        <span class="lg-pill neutral">${plural(rc.porciones, "porción", "porciones")}</span>
      </div>
      ${rc.descripcion ? `<p class="small text-muted mb-3">${esc(rc.descripcion)}</p>` : ""}
      <div class="lg-receta-kpis">
        <div><span>Costo / porción</span><b>${money(rc.costo_porcion)}</b></div>
        <div><span>Margen</span><b class="${rc.margen_porcentaje === null ? "" : rc.margen_porcentaje >= 60 ? "text-green" : rc.margen_porcentaje >= 35 ? "text-orange-2" : "text-red"}">${rc.margen_porcentaje === null ? "—" : `${num(rc.margen_porcentaje, 1)}%`}</b></div>
        <div><span>Vendidas hoy</span><b>${c.vendidas_hoy}</b></div>
      </div>

      <div class="lg-section-title"><span>Ingredientes · por porción</span><span>${plural(rc.ingredientes.length, "insumo")}</span></div>
      ${rc.ingredientes.length ? `
      <table class="lg-ing-table">
        <thead><tr><th>Insumo</th><th class="text-end">Cantidad</th><th>Unidad</th><th class="text-end">Costo</th></tr></thead>
        <tbody>${rc.ingredientes.map((i) => `
          <tr>
            <td><span class="lg-dot me-1 ${i.estado_insumo === "agotado" ? "text-red" : i.estado_insumo === "bajo" ? "text-orange-2" : "text-green"}" title="Stock: ${num(i.stock_actual, 3)} ${esc(i.unidad)}"></span>${esc(i.insumo)}</td>
            <td class="text-end tabular">${num(i.cantidad_porcion, 4)}</td>
            <td class="text-muted">${esc(i.unidad)}</td>
            <td class="text-end tabular">${money(i.costo / rc.porciones)}</td>
          </tr>`).join("")}</tbody>
      </table>
      <div class="lg-chart-wrap mt-3"><canvas id="chart-costos" aria-label="Distribución del costo" role="img"></canvas></div>`
      : '<div class="lg-empty py-3"><i class="bi bi-basket"></i>Esta receta aún no tiene ingredientes.</div>'}

      <div class="lg-section-title"><span>Consumo estimado</span></div>
      <div class="lg-consumo-box">
        <div class="d-flex align-items-center justify-content-between gap-2 mb-2">
          <span class="small">Calcular para</span>
          <div class="lg-stepper">
            <button type="button" data-p="-1" aria-label="Menos"><i class="bi bi-dash"></i></button>
            <input type="number" min="1" max="1000" value="${st.porciones}" id="inp-porciones" aria-label="Porciones">
            <button type="button" data-p="1" aria-label="Más"><i class="bi bi-plus"></i></button>
          </div>
          <span class="small">porciones</span>
        </div>
        ${c.ingredientes.map((i) => `
          <div class="lg-kv py-1">
            <span>${i.suficiente ? '<i class="bi bi-check-circle-fill lg-ok-ico me-1"></i>' : '<i class="bi bi-x-circle-fill lg-no-ico me-1"></i>'}${esc(i.insumo)}</span>
            <span class="tabular"><b>${num(i.requerido, 3)}</b> <span class="text-muted">/ ${num(i.stock_actual, 3)} ${esc(i.unidad)}</span></span>
          </div>`).join("")}
        <div class="lg-divider my-2"></div>
        <div class="lg-kv"><span>Costo estimado</span><b>${money(c.costo_estimado)}</b></div>
        <div class="lg-kv"><span>Porciones posibles con el stock actual</span><b class="${c.porciones_posibles === 0 ? "text-red" : c.porciones_posibles < 10 ? "text-orange-2" : "text-green"}">${c.porciones_posibles}</b></div>
        ${c.insumo_limitante ? `<div class="small-2 text-muted">Insumo limitante: ${esc(c.insumo_limitante)}</div>` : ""}
      </div>
      ${c.vendidas_hoy ? `
        <div class="lg-section-title"><span>Consumo real de hoy</span><span>${plural(c.vendidas_hoy, "porción", "porciones")}</span></div>
        ${c.consumo_hoy.map((x) => `<div class="lg-kv py-1"><span>${esc(x.insumo)}</span><b class="tabular">${num(x.cantidad, 3)} ${esc(x.unidad)}</b></div>`).join("")}` : ""}
      ${rc.instrucciones ? `<div class="lg-section-title"><span>Preparación</span></div><div class="small" style="white-space:pre-line;color:#C9CED6">${esc(rc.instrucciones)}</div>` : ""}`;

    box.querySelectorAll("[data-p]").forEach((b) => b.addEventListener("click", () => setPorciones(st.porciones + Number(b.dataset.p))));
    box.querySelector("#inp-porciones").addEventListener("change", (e) => setPorciones(parseInt(e.target.value, 10) || 1));
    renderChartCostos(rc);
  }

  const setPorciones = debounce((n) => { st.porciones = Math.max(1, Math.min(1000, n)); recargarReceta(); }, 120);

  function renderChartCostos(rc) {
    if (chartCostos) { chartCostos.destroy(); chartCostos = null; }
    const cv = $("#chart-costos");
    if (!cv || !rc.ingredientes.length) return;
    const colores = ["#FF7900", "#FF9A35", "#10B981", "#FBBF24", "#60A5FA", "#A78BFA", "#F472B6", "#94A3B8"];
    Chart.defaults.color = "#9299A5";
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    chartCostos = new Chart(cv, {
      type: "doughnut",
      data: {
        labels: rc.ingredientes.map((i) => i.insumo),
        datasets: [{ data: rc.ingredientes.map((i) => +(i.costo / rc.porciones).toFixed(2)), backgroundColor: rc.ingredientes.map((_, k) => colores[k % colores.length]), borderColor: "#1D222B", borderWidth: 2, hoverOffset: 6 }],
      },
      options: {
        responsive: true, maintainAspectRatio: false, cutout: "68%",
        plugins: {
          legend: { position: "right", labels: { boxWidth: 8, boxHeight: 8, usePointStyle: true, font: { size: 10 }, padding: 8 } },
          tooltip: { backgroundColor: "#20252F", borderColor: "#343B47", borderWidth: 1, callbacks: { label: (x) => ` ${x.label}: ${money(x.raw)}` } },
        },
      },
    });
  }

  // ------------------------------------------------------------- formulario receta
  async function formReceta(rc = null) {
    try {
      const [ins, prods] = await Promise.all([API.insumos.listar({}), API.productos.listar()]);
      st.todosInsumos = ins.data; st.productos = prods.data;
    } catch (e) { return fail(e); }
    const usados = new Set(st.recetas.filter((r) => r.producto_id && r.id !== rc?.id).map((r) => r.producto_id));
    const m = modal({
      id: "m-receta", size: "modal-lg", icon: rc ? "pencil-square" : "journal-plus", title: rc ? `Editar receta` : "Nueva receta",
      body: `<form id="f-receta" novalidate>
        <div class="row g-3 mb-3">
          <div class="col-md-7"><label class="form-label">Nombre de la receta</label><input class="form-control" name="nombre" required minlength="2" maxlength="120" value="${esc(rc?.nombre)}"></div>
          <div class="col-md-5"><label class="form-label">Rendimiento (porciones)</label><input type="number" min="1" max="500" class="form-control" name="porciones" required value="${rc?.porciones || 1}"></div>
        </div>
        <div class="mb-3"><label class="form-label">Producto del menú vinculado</label>
          <select class="form-select" name="producto_id"><option value="">— Sin vincular —</option>
            ${st.productos.map((p) => `<option value="${p.id}" ${rc?.producto_id === p.id ? "selected" : ""} ${usados.has(p.id) ? "disabled" : ""}>${esc(p.nombre)} · ${money(p.precio)}${usados.has(p.id) ? " (ya tiene receta)" : ""}${p.activo ? "" : " (inactivo)"}</option>`).join("")}
          </select>
          <div class="form-text">Al registrar un pedido de este producto se descontarán automáticamente los insumos.</div></div>
        <div class="mb-3"><label class="form-label">Descripción</label><input class="form-control" name="descripcion" maxlength="255" value="${esc(rc?.descripcion)}"></div>
        <label class="form-label d-flex justify-content-between"><span>Ingredientes <span class="text-muted fw-normal">(cantidad total para el rendimiento indicado)</span></span></label>
        <div id="ing-rows"></div>
        <button type="button" class="btn btn-sm btn-lg-ghost" id="ing-add"><i class="bi bi-plus-lg me-1"></i>Agregar ingrediente</button>
        <div class="d-flex justify-content-between mt-3 small"><span class="text-muted">Costo estimado total</span><b id="ing-costo">${money(0)}</b></div>
        <div class="mt-3"><label class="form-label">Instrucciones de preparación</label><textarea class="form-control" name="instrucciones" rows="3" maxlength="5000">${esc(rc?.instrucciones)}</textarea></div>
      </form>`,
      footer: `<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Cancelar</button><button class="btn btn-lg-primary" type="submit" form="f-receta">${rc ? "Guardar receta" : "Crear receta"}</button>`,
    });
    const f = m.el.querySelector("form");
    const rows = m.el.querySelector("#ing-rows");
    const opcInsumos = (sel) => `<option value="">Selecciona insumo…</option>${st.todosInsumos.map((i) => `<option value="${i.id}" data-u="${esc(i.unidad)}" data-c="${i.costo_unitario}" ${sel === i.id ? "selected" : ""}>${esc(i.nombre)}</option>`).join("")}`;
    const addRow = (insumoId = null, cantidad = "") => {
      const div = document.createElement("div");
      div.className = "lg-ing-row";
      div.innerHTML = `<select class="form-select form-select-sm" data-ins>${opcInsumos(insumoId)}</select>
        <input type="number" step="0.001" min="0" class="form-control form-control-sm" data-cant placeholder="Cantidad" value="${cantidad}">
        <span class="unit"></span>
        <button type="button" class="btn-icon danger" title="Quitar"><i class="bi bi-x-lg"></i></button>`;
      rows.appendChild(div);
      actualizar();
    };
    const actualizar = () => {
      let costo = 0;
      $$(".lg-ing-row", rows).forEach((row) => {
        const opt = row.querySelector("[data-ins]").selectedOptions[0];
        row.querySelector(".unit").textContent = opt?.dataset.u || "";
        costo += Number(opt?.dataset.c || 0) * Number(row.querySelector("[data-cant]").value || 0);
      });
      m.el.querySelector("#ing-costo").textContent = `${money(costo)} · ${money(costo / Math.max(1, Number(f.porciones.value) || 1))} por porción`;
    };
    rows.addEventListener("change", actualizar);
    rows.addEventListener("input", actualizar);
    f.porciones.addEventListener("input", actualizar);
    rows.addEventListener("click", (ev) => { if (ev.target.closest(".btn-icon")) { ev.target.closest(".lg-ing-row").remove(); actualizar(); } });
    m.el.querySelector("#ing-add").addEventListener("click", () => addRow());
    (rc?.ingredientes || []).forEach((i) => addRow(i.insumo_id, i.cantidad));
    if (!rc) addRow();

    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!validarForm(f)) return;
      const ingredientes = [];
      let error = null;
      const vistos = new Set();
      $$(".lg-ing-row", rows).forEach((row) => {
        const sel = row.querySelector("[data-ins]"), cant = row.querySelector("[data-cant]");
        sel.classList.remove("is-invalid"); cant.classList.remove("is-invalid");
        if (!sel.value && !cant.value) return;
        if (!sel.value) { sel.classList.add("is-invalid"); error = "Selecciona el insumo de cada fila."; return; }
        if (vistos.has(sel.value)) { sel.classList.add("is-invalid"); error = "Hay insumos repetidos."; return; }
        if (!(Number(cant.value) > 0)) { cant.classList.add("is-invalid"); error = "Las cantidades deben ser mayores que cero."; return; }
        vistos.add(sel.value);
        ingredientes.push({ insumo_id: Number(sel.value), cantidad: Number(cant.value) });
      });
      if (error) return UI.toast("warning", "Revisa los ingredientes", error);
      const d = datosForm(f);
      const payload = { nombre: d.nombre, porciones: Number(d.porciones), producto_id: d.producto_id ? Number(d.producto_id) : null, descripcion: d.descripcion || null, instrucciones: d.instrucciones || null, ingredientes };
      const btn = m.el.querySelector('[type="submit"]');
      cargando(btn, true);
      try {
        const r = rc ? await API.recetas.actualizar(rc.id, payload) : await API.recetas.crear(payload);
        ok(rc ? "Receta actualizada" : "Receta creada", r.data.nombre);
        m.hide();
        await Promise.all([cargarRecetas(r.data.id), cargarInsumos()]);
      } catch (e) { e.errores && Object.keys(e.errores).length ? mostrarErrores(f, e.errores) : fail(e); }
      finally { cargando(btn, false); }
    });
    m.show();
  }

  async function eliminarReceta() {
    const rc = st.recetas.find((r) => r.id === st.recetaId);
    if (!rc) return;
    const r = await confirmar({ titulo: "Eliminar receta", mensaje: `¿Eliminar la receta <b>${esc(rc.nombre)}</b>?${rc.producto ? ` El producto <b>${esc(rc.producto)}</b> dejará de descontar inventario.` : ""}`, textoOk: "Eliminar", peligro: true });
    if (!r.ok) return;
    try { await API.recetas.eliminar(rc.id); ok("Receta eliminada"); st.recetaId = null; await Promise.all([cargarRecetas(), cargarInsumos()]); }
    catch (e) { fail(e); }
  }

  // ===================================================================== PRODUCTOS
  async function modalProductos() {
    const m = modal({
      id: "m-productos", size: "modal-xl", icon: "menu-button-wide", title: "Productos del menú",
      body: `<div class="row g-4">
        <div class="col-lg-7"><div class="lg-card" style="box-shadow:none"><div class="table-responsive" style="max-height:440px"><table class="table lg-table"><thead><tr><th>Producto</th><th>Precio</th><th>Receta</th><th></th></tr></thead><tbody id="pr-tbody"><tr><td colspan="4"><span class="lg-skel"></span></td></tr></tbody></table></div></div></div>
        <div class="col-lg-5"><div class="lg-card p-3" style="box-shadow:none" id="pr-form"></div></div></div>`,
    });
    let cats = [], productos = [];
    const renderForm = (p = null) => {
      const box = m.el.querySelector("#pr-form");
      box.innerHTML = `<b class="fw-600 d-block mb-3">${p ? `Editar · ${esc(p.nombre)}` : "Nuevo producto"}</b>
        <form id="f-prod" novalidate>
          <div class="mb-2"><label class="form-label">Nombre</label><input class="form-control" name="nombre" required minlength="2" maxlength="120" value="${esc(p?.nombre)}"></div>
          <div class="mb-2"><label class="form-label">Descripción</label><input class="form-control" name="descripcion" maxlength="255" value="${esc(p?.descripcion)}"></div>
          <div class="row g-2 mb-2">
            <div class="col-6"><label class="form-label">Precio</label><input type="number" step="0.01" min="0" class="form-control" name="precio" required value="${p ? p.precio : ""}"></div>
            <div class="col-6"><label class="form-label">Preparación (min)</label><input type="number" min="0" max="240" class="form-control" name="tiempo_preparacion_min" value="${p ? p.tiempo_preparacion_min : 10}"></div>
          </div>
          <div class="mb-2"><label class="form-label">Categoría</label><select class="form-select" name="categoria_id"><option value="">Sin categoría</option>${cats.map((c) => `<option value="${c.id}" ${p?.categoria_id === c.id ? "selected" : ""}>${esc(c.nombre)}</option>`).join("")}</select></div>
          <div class="form-check form-switch mb-3"><input class="form-check-input" type="checkbox" id="pr-activo" ${p?.activo === false ? "" : "checked"}><label class="form-check-label small" for="pr-activo">Disponible para venta</label></div>
          <div class="d-flex justify-content-end gap-2">${p ? '<button type="button" class="btn btn-lg-ghost" id="pr-cancel">Cancelar</button>' : ""}<button class="btn btn-lg-primary" type="submit">${p ? "Guardar" : "Crear producto"}</button></div>
        </form>`;
      const f = box.querySelector("form");
      box.querySelector("#pr-cancel")?.addEventListener("click", () => renderForm());
      f.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        if (!validarForm(f)) return;
        const d = datosForm(f);
        const payload = { nombre: d.nombre, descripcion: d.descripcion || null, precio: Number(d.precio), tiempo_preparacion_min: Number(d.tiempo_preparacion_min || 0), categoria_id: d.categoria_id ? Number(d.categoria_id) : null, activo: box.querySelector("#pr-activo").checked };
        const btn = f.querySelector('[type="submit"]');
        cargando(btn, true);
        try {
          if (p) await API.productos.actualizar(p.id, payload); else await API.productos.crear(payload);
          ok(p ? "Producto actualizado" : "Producto creado");
          await cargar(); renderForm();
        } catch (e) { e.errores && Object.keys(e.errores).length ? mostrarErrores(f, e.errores) : fail(e); }
        finally { cargando(btn, false); }
      });
    };
    const cargar = async () => {
      productos = (await API.productos.listar()).data;
      const tb = m.el.querySelector("#pr-tbody");
      tb.innerHTML = productos.map((p) => `<tr>
        <td><b class="fw-600">${esc(p.nombre)}</b>${p.activo ? "" : ' <span class="lg-pill st-cancelado">Inactivo</span>'}<div class="sub">${esc(p.categoria || "Sin categoría")} · ${p.tiempo_preparacion_min} min</div></td>
        <td class="num">${money(p.precio)}</td>
        <td>${p.receta ? `<span class="small">${esc(p.receta)}</span>` : '<span class="lg-pill inv-bajo">Sin receta</span>'}</td>
        <td class="text-end text-nowrap"><button class="btn-icon" data-e="${p.id}" title="Editar"><i class="bi bi-pencil"></i></button><button class="btn-icon danger" data-d="${p.id}" title="Eliminar"><i class="bi bi-trash3"></i></button></td></tr>`).join("");
      tb.querySelectorAll("[data-e]").forEach((b) => b.addEventListener("click", () => renderForm(productos.find((x) => x.id === Number(b.dataset.e)))));
      tb.querySelectorAll("[data-d]").forEach((b) => b.addEventListener("click", async () => {
        const p = productos.find((x) => x.id === Number(b.dataset.d));
        m.hide();
        const c = await confirmar({ titulo: "Eliminar producto", mensaje: `¿Eliminar <b>${esc(p.nombre)}</b> del menú? Si tiene ventas registradas solo se desactivará para conservar el historial.`, textoOk: "Eliminar", peligro: true });
        if (c.ok) {
          try { const r = await API.productos.eliminar(p.id); ok("Producto", r.mensaje || "Eliminado"); } catch (e) { fail(e); }
        }
        modalProductos();
      }));
    };
    m.el.addEventListener("hidden.bs.modal", () => cargarRecetas().catch(fail));
    m.show();
    try {
      cats = (await API.categorias.listar("producto")).data;
      await cargar(); renderForm();
    } catch (e) { fail(e); }
  }

  // ===================================================================== INIT
  async function init() {
    try { await Layout.init({ page: "inventario" }); } catch { return; }
    puedeInv = Layout.puede("inventario");
    puedeRec = Layout.puede("recetas");
    $$('[data-perm="inventario"]').forEach((el) => el.classList.toggle("d-none", !puedeInv));
    $$('[data-perm="recetas"]').forEach((el) => el.classList.toggle("d-none", !puedeRec));

    try {
      const [cats, opc] = await Promise.all([API.categorias.listar("insumo"), API.get("/api/catalogos/opciones")]);
      st.categorias = cats.data;
      st.unidades = opc.data.unidades;
      $("#f-categoria").innerHTML = '<option value="">Todas las categorías</option>' + st.categorias.map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`).join("");
    } catch (e) { fail(e); }
    $("#f-estado").value = st.filtros.estado;

    $("#f-q").addEventListener("input", debounce((e) => { st.filtros.q = e.target.value.trim(); cargarInsumos().catch(fail); }, 250));
    $("#f-categoria").addEventListener("change", (e) => { st.filtros.categoria_id = e.target.value; cargarInsumos().catch(fail); });
    $("#f-estado").addEventListener("change", (e) => setFiltroEstado(e.target.value));
    $$("#resumen button[data-estado]").forEach((b) => b.addEventListener("click", () => setFiltroEstado(st.filtros.estado === b.dataset.estado ? "" : b.dataset.estado)));
    $("#btn-nuevo-insumo").addEventListener("click", () => formInsumo());
    $("#btn-movimientos").addEventListener("click", movimientosGenerales);
    $("#btn-productos").addEventListener("click", modalProductos);
    $("#btn-nueva-receta").addEventListener("click", () => formReceta());
    $("#btn-editar-receta").addEventListener("click", async () => { try { formReceta((await API.recetas.obtener(st.recetaId)).data); } catch (e) { fail(e); } });
    $("#btn-eliminar-receta").addEventListener("click", eliminarReceta);
    $("#sel-receta").addEventListener("change", (e) => {
      st.recetaId = Number(e.target.value) || null;
      localStorage.setItem("logivia.receta", st.recetaId || "");
      recargarReceta();
    });

    try {
      await Promise.all([cargarInsumos(), cargarRecetas()]);
      Layout.sincronizado();
    } catch (e) { fail(e); }
    if (location.hash === "#recetas") $("#recetas").scrollIntoView({ behavior: "smooth" });

    // Actualiza existencias periódicamente (los pedidos descuentan inventario).
    setInterval(async () => {
      if (document.hidden || document.querySelector(".modal.show")) return;
      try { await Promise.all([cargarInsumos(), recargarReceta()]); Layout.sincronizado(); } catch { /* indicador de conexión ya avisa */ }
    }, 30000);
  }

  init();
})();
