/* ==========================================================================
   LOGIVIA · Gestión de pedidos (modales compartidos)
   - Registrar / editar pedido con productos, cliente y notas
   - Ver detalle con línea de tiempo y acciones de estado
   - Cancelar con confirmación y motivo
   ========================================================================== */
(function (global) {
  "use strict";
  const { $, $$, esc, money, modal, confirmar, ok, fail, cargando, mostrarErrores, debounce, ESTADOS, ACCION_ESTADO, estadoPill, tipoPill, fechaCorta, haceMin, plural } = UI;

  let productosCache = null;
  const listeners = [];
  const notificar = () => listeners.forEach((fn) => fn());

  async function productos() {
    if (!productosCache) productosCache = (await API.productos.listar({ activos: 1 })).data;
    return productosCache;
  }

  // ---------------------------------------------------------------- formulario
  async function abrirFormulario(pedido = null) {
    let lista;
    try { lista = await productos(); } catch (e) { return fail(e); }
    const carrito = new Map(); // producto_id -> {cantidad, notas}
    (pedido?.detalles || []).forEach((d) => carrito.set(d.producto_id, { cantidad: d.cantidad, notas: d.notas || "" }));
    let clienteId = pedido?.cliente_id || null;

    const cats = [...new Set(lista.map((p) => p.categoria || "Otros"))];
    const m = modal({
      id: "m-pedido", size: "modal-xl", icon: pedido ? "pencil-square" : "receipt",
      title: pedido ? `Editar pedido ${esc(pedido.codigo)}` : "Nuevo pedido",
      body: `
      <form id="f-pedido" novalidate>
        <div class="row g-4">
          <div class="col-lg-7">
            <div class="d-flex justify-content-between align-items-center mb-2 gap-2 flex-wrap">
              <b class="fw-600">Menú</b>
              <div class="lg-tabs" id="p-cats"><button type="button" class="active" data-cat="">Todo</button>${cats.map((c) => `<button type="button" data-cat="${esc(c)}">${esc(c)}</button>`).join("")}</div>
            </div>
            <div class="lg-menu-grid" id="p-menu">
              ${lista.map((p) => `
                <button type="button" class="lg-menu-item" data-id="${p.id}" data-cat="${esc(p.categoria || "Otros")}">
                  <span class="nm">${esc(p.nombre)}</span>
                  <span class="d-flex justify-content-between align-items-center w-100"><b>${money(p.precio)}</b>${p.receta_id ? "" : '<i class="bi bi-journal-x text-muted" title="Sin receta: no descuenta inventario"></i>'}</span>
                </button>`).join("") || '<div class="lg-empty">No hay productos activos.</div>'}
            </div>
          </div>
          <div class="col-lg-5">
            <div class="mb-3">
              <label class="form-label">Tipo de pedido</label>
              <div class="lg-seg">
                <input type="radio" class="btn-check" name="tipo" id="tipo-del" value="delivery" ${pedido?.tipo !== "pickup" ? "checked" : ""}>
                <label for="tipo-del"><i class="bi bi-truck"></i> Delivery</label>
                <input type="radio" class="btn-check" name="tipo" id="tipo-pick" value="pickup" ${pedido?.tipo === "pickup" ? "checked" : ""}>
                <label for="tipo-pick"><i class="bi bi-bag"></i> Pick-up</label>
              </div>
            </div>
            <div class="row g-2 mb-2">
              <div class="col-7 position-relative">
                <label class="form-label">Cliente</label>
                <input class="form-control" name="cliente.nombre" id="p-cliente" required minlength="2" maxlength="120" autocomplete="off" placeholder="Nombre del cliente" value="${esc(pedido?.cliente)}">
                <div class="dropdown-menu w-100" id="p-sugerencias"></div>
              </div>
              <div class="col-5"><label class="form-label">Teléfono</label><input class="form-control" name="cliente.telefono" id="p-tel" maxlength="30" placeholder="Opcional" value="${esc(pedido?.cliente_telefono)}"></div>
            </div>
            <div class="mb-2" id="p-dir-box"><label class="form-label">Dirección de entrega</label><input class="form-control" name="direccion_entrega" id="p-dir" maxlength="255" placeholder="Calle, número, colonia" value="${esc(pedido?.direccion_entrega)}"></div>

            <label class="form-label mt-2 d-flex justify-content-between"><span>Productos</span><span class="text-muted fw-normal" id="p-count"></span></label>
            <div class="lg-cart" id="p-cart"></div>
            <input type="hidden" name="items">

            <div class="mt-3"><label class="form-label">Indicaciones especiales</label><textarea class="form-control" name="notas" rows="2" maxlength="500" placeholder="Ej. sin cebolla, tocar el timbre…">${esc(pedido?.notas)}</textarea></div>
            <div class="lg-total mt-3"><span>Total</span><b id="p-total">${money(0)}</b></div>
          </div>
        </div>
      </form>`,
      footer: `<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Cancelar</button>
               <button class="btn btn-lg-primary" type="submit" form="f-pedido" id="p-guardar"><i class="bi bi-check2 me-1"></i>${pedido ? "Guardar cambios" : "Registrar pedido"}</button>`,
    });
    const f = m.el.querySelector("#f-pedido");
    const cart = m.el.querySelector("#p-cart");

    const renderCarrito = () => {
      if (!carrito.size) {
        cart.innerHTML = '<div class="lg-empty py-4"><i class="bi bi-basket"></i>Selecciona productos del menú</div>';
      } else {
        cart.innerHTML = [...carrito.entries()].map(([id, it]) => {
          const p = lista.find((x) => x.id === id) || (pedido?.detalles || []).map((d) => ({ id: d.producto_id, nombre: d.producto, precio: d.precio_unitario })).find((x) => x.id === id);
          return `
          <div class="lg-cart-row" data-id="${id}">
            <div class="flex-grow-1 min-w-0">
              <div class="d-flex justify-content-between gap-2"><b class="fw-600 text-truncate">${esc(p?.nombre)}</b><span class="tabular">${money((p?.precio || 0) * it.cantidad)}</span></div>
              <input class="form-control form-control-sm mt-1" data-nota placeholder="Nota del producto" maxlength="255" value="${esc(it.notas)}">
            </div>
            <div class="lg-stepper">
              <button type="button" data-menos aria-label="Quitar uno"><i class="bi bi-dash"></i></button>
              <input type="number" min="1" max="500" value="${it.cantidad}" data-cant aria-label="Cantidad">
              <button type="button" data-mas aria-label="Agregar uno"><i class="bi bi-plus"></i></button>
            </div>
            <button type="button" class="btn-icon danger" data-quitar title="Quitar"><i class="bi bi-trash3"></i></button>
          </div>`;
        }).join("");
      }
      let total = 0, piezas = 0;
      carrito.forEach((it, id) => { const p = lista.find((x) => x.id === id); total += (p?.precio || 0) * it.cantidad; piezas += it.cantidad; });
      m.el.querySelector("#p-total").textContent = money(total);
      m.el.querySelector("#p-count").textContent = piezas ? plural(piezas, "artículo") : "";
      $$("#p-menu .lg-menu-item", m.el).forEach((b) => b.classList.toggle("in-cart", carrito.has(Number(b.dataset.id))));
    };

    cart.addEventListener("click", (ev) => {
      const row = ev.target.closest(".lg-cart-row"); if (!row) return;
      const id = Number(row.dataset.id), it = carrito.get(id);
      if (ev.target.closest("[data-mas]")) it.cantidad = Math.min(500, it.cantidad + 1);
      else if (ev.target.closest("[data-menos]")) { it.cantidad -= 1; if (it.cantidad < 1) carrito.delete(id); }
      else if (ev.target.closest("[data-quitar]")) carrito.delete(id);
      else return;
      renderCarrito();
    });
    cart.addEventListener("change", (ev) => {
      const row = ev.target.closest(".lg-cart-row"); if (!row) return;
      const it = carrito.get(Number(row.dataset.id));
      if (ev.target.matches("[data-cant]")) { const n = Math.max(1, Math.min(500, parseInt(ev.target.value, 10) || 1)); it.cantidad = n; renderCarrito(); }
      if (ev.target.matches("[data-nota]")) it.notas = ev.target.value.trim();
    });
    m.el.querySelector("#p-menu").addEventListener("click", (ev) => {
      const b = ev.target.closest(".lg-menu-item"); if (!b) return;
      const id = Number(b.dataset.id);
      const it = carrito.get(id) || { cantidad: 0, notas: "" };
      it.cantidad = Math.min(500, it.cantidad + 1);
      carrito.set(id, it);
      b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop");
      renderCarrito();
    });
    m.el.querySelector("#p-cats").addEventListener("click", (ev) => {
      const b = ev.target.closest("button"); if (!b) return;
      $$("#p-cats button", m.el).forEach((x) => x.classList.toggle("active", x === b));
      $$("#p-menu .lg-menu-item", m.el).forEach((it) => { it.style.display = !b.dataset.cat || it.dataset.cat === b.dataset.cat ? "" : "none"; });
    });

    const toggleDir = () => { m.el.querySelector("#p-dir-box").style.display = f.tipo.value === "delivery" ? "" : "none"; };
    $$('input[name="tipo"]', f).forEach((r) => r.addEventListener("change", toggleDir));
    toggleDir();

    // Autocompletado de clientes
    const inpCliente = m.el.querySelector("#p-cliente"), sug = m.el.querySelector("#p-sugerencias");
    inpCliente.addEventListener("input", debounce(async () => {
      clienteId = null;
      const q = inpCliente.value.trim();
      if (q.length < 2) return sug.classList.remove("show");
      try {
        const r = await API.clientes.buscar(q);
        if (!r.data.length) return sug.classList.remove("show");
        sug.innerHTML = r.data.map((c) => `<button type="button" class="dropdown-item" data-id="${c.id}"><i class="bi bi-person"></i><span>${esc(c.nombre)} <small class="text-muted">${esc(c.telefono || "")}</small></span></button>`).join("");
        sug.classList.add("show");
        sug.querySelectorAll("[data-id]").forEach((b) => b.addEventListener("click", () => {
          const c = r.data.find((x) => x.id === Number(b.dataset.id));
          clienteId = c.id;
          inpCliente.value = c.nombre;
          m.el.querySelector("#p-tel").value = c.telefono || "";
          if (c.direccion && !m.el.querySelector("#p-dir").value) m.el.querySelector("#p-dir").value = c.direccion;
          sug.classList.remove("show");
        }));
      } catch { sug.classList.remove("show"); }
    }, 250));
    m.el.querySelector("#p-tel").addEventListener("input", () => { clienteId = null; });
    inpCliente.addEventListener("blur", () => setTimeout(() => sug.classList.remove("show"), 200));

    f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      UI.limpiarErrores(f);
      const nombre = inpCliente.value.trim();
      const errores = {};
      if (nombre.length < 2) errores["cliente.nombre"] = "Indica el nombre del cliente.";
      if (!carrito.size) errores.items = "Agrega al menos un producto.";
      if (Object.keys(errores).length) {
        mostrarErrores(f, errores);
        if (errores.items) UI.toast("warning", "Pedido vacío", errores.items);
        return;
      }
      const payload = {
        tipo: f.tipo.value,
        notas: f.notas.value.trim() || null,
        direccion_entrega: f.tipo.value === "delivery" ? (m.el.querySelector("#p-dir").value.trim() || null) : null,
        items: [...carrito.entries()].map(([producto_id, it]) => ({ producto_id, cantidad: it.cantidad, notas: it.notas || null })),
      };
      const tel = m.el.querySelector("#p-tel").value.trim();
      if (clienteId) payload.cliente_id = clienteId;
      else payload.cliente = { nombre, telefono: tel || null, direccion: payload.direccion_entrega };

      const btn = m.el.querySelector("#p-guardar");
      cargando(btn, true);
      try {
        const r = pedido ? await API.pedidos.actualizar(pedido.id, payload) : await API.pedidos.crear(payload);
        ok(pedido ? "Pedido actualizado" : "Pedido registrado", r.mensaje);
        m.hide();
        notificar();
      } catch (e) {
        if (e.errores && e.errores.faltantes) {
          UI.toast("error", "Inventario insuficiente", e.message, 9000);
        } else if (e.errores && Object.keys(e.errores).length) {
          mostrarErrores(f, e.errores); fail(e);
        } else fail(e);
      } finally { cargando(btn, false); }
    });

    renderCarrito();
    m.show();
  }

  // ---------------------------------------------------------------- detalle
  async function verDetalle(id) {
    let p;
    try { p = (await API.pedidos.obtener(id)).data; } catch (e) { return fail(e); }
    const linea = [
      ["Registrado", p.creado_en, "receipt"],
      ["En cocina", p.fecha_inicio_cocina, "fire"],
      ["Listo para despacho", p.fecha_listo, "check2-circle"],
      ["Entregado", p.fecha_entregado, "bag-check"],
    ];
    if (p.estado === "cancelado") linea.push(["Cancelado", p.fecha_cancelado, "x-circle"]);
    const acciones = p.transiciones.filter((t) => t !== "cancelado");
    const m = modal({
      id: "m-detalle", size: "modal-lg", icon: "receipt-cutoff",
      title: `Pedido ${esc(p.codigo)} ${estadoPill(p.estado)} ${p.atrasado && !["entregado", "cancelado"].includes(p.estado) ? '<span class="lg-pill late"><i class="bi bi-alarm"></i>Atrasado</span>' : ""}`,
      body: `
        <div class="row g-4">
          <div class="col-md-7">
            <div class="lg-card p-3 mb-3" style="box-shadow:none;background:var(--lg-bg-2)">
              <div class="d-flex justify-content-between align-items-start gap-2">
                <div><div class="small-2 text-muted">Cliente</div><b class="fw-600">${esc(p.cliente)}</b>${p.cliente_telefono ? `<div class="small text-muted"><i class="bi bi-telephone me-1"></i>${esc(p.cliente_telefono)}</div>` : ""}</div>
                ${tipoPill(p.tipo)}
              </div>
              ${p.direccion_entrega ? `<div class="small mt-2"><i class="bi bi-geo-alt text-orange me-1"></i>${esc(p.direccion_entrega)}</div>` : ""}
              ${p.notas ? `<div class="lg-note mt-2"><i class="bi bi-chat-left-text"></i>${esc(p.notas)}</div>` : ""}
            </div>
            <table class="table lg-table"><thead><tr><th>Producto</th><th class="text-center">Cant.</th><th class="text-end">Subtotal</th></tr></thead>
              <tbody>${p.detalles.map((d) => `<tr><td><b class="fw-600">${esc(d.producto)}</b>${d.notas ? `<div class="sub text-orange-2">${esc(d.notas)}</div>` : ""}<div class="sub">${money(d.precio_unitario)} c/u</div></td><td class="text-center num">${d.cantidad}</td><td class="text-end num">${money(d.subtotal)}</td></tr>`).join("")}</tbody>
            </table>
            <div class="lg-total"><span>Total</span><b>${money(p.total)}</b></div>
          </div>
          <div class="col-md-5">
            <div class="small-2 text-muted text-uppercase fw-600 mb-2" style="letter-spacing:.08em">Seguimiento</div>
            <ul class="lg-timeline">${linea.map(([t, f, ic]) => `<li class="${f ? "done" : ""}"><i class="bi bi-${ic}"></i><div><b>${t}</b><span>${f ? fechaCorta(f) : "Pendiente"}</span></div></li>`).join("")}</ul>
            <div class="lg-divider"></div>
            <div class="lg-kv"><span>Tiempo transcurrido</span><b>${p.minutos_transcurridos} min</b></div>
            <div class="lg-kv"><span>Tiempo estimado</span><b>${p.tiempo_estimado_min} min</b></div>
            <div class="lg-kv"><span>Inventario</span><b>${p.inventario_descontado ? '<span class="text-green">Descontado</span>' : '<span class="text-muted">No descontado</span>'}</b></div>
            <div class="lg-kv"><span>Registró</span><b>${esc(p.usuario || "—")}</b></div>
            ${p.motivo_cancelacion ? `<div class="lg-note mt-2" style="border-color:rgba(239,68,68,.35)"><i class="bi bi-x-circle text-red"></i>${esc(p.motivo_cancelacion)}</div>` : ""}
          </div>
        </div>`,
      footer: `
        ${p.transiciones.includes("cancelado") ? '<button class="btn btn-lg-danger me-auto" data-cancelar><i class="bi bi-x-circle me-1"></i>Cancelar pedido</button>' : ""}
        ${p.editable ? '<button class="btn btn-lg-ghost" data-editar><i class="bi bi-pencil me-1"></i>Editar</button>' : ""}
        ${acciones.map((t) => `<button class="btn ${t === "por_preparar" || (t === "en_cocina" && p.estado === "listo") ? "btn-lg-ghost" : "btn-lg-primary"}" data-estado="${t}"><i class="bi bi-${ACCION_ESTADO[t]?.icon || "arrow-right"} me-1"></i>${t === "en_cocina" && p.estado === "listo" ? "Regresar a cocina" : esc(ACCION_ESTADO[t]?.txt || ESTADOS[t])}</button>`).join("")}
        ${!p.transiciones.length ? '<button class="btn btn-lg-ghost" data-bs-dismiss="modal">Cerrar</button>' : ""}`,
    });
    m.el.querySelectorAll("[data-estado]").forEach((b) => b.addEventListener("click", async () => {
      cargando(b, true, "Actualizando…");
      try { const r = await API.pedidos.estado(p.id, b.dataset.estado); ok("Estado actualizado", r.mensaje); m.hide(); notificar(); }
      catch (e) { fail(e); cargando(b, false); }
    }));
    m.el.querySelector("[data-editar]")?.addEventListener("click", () => { m.hide(); abrirFormulario(p); });
    m.el.querySelector("[data-cancelar]")?.addEventListener("click", () => { m.hide(); cancelar(p); });
    m.show();
  }

  // ---------------------------------------------------------------- cancelar
  async function cancelar(p) {
    const devolucion = p.estado === "por_preparar"
      ? "Los insumos descontados regresarán al inventario."
      : "El pedido ya se preparó: los insumos se registrarán como consumidos (merma).";
    const r = await confirmar({
      titulo: `Cancelar pedido ${p.codigo}`,
      mensaje: `¿Seguro que deseas cancelar el pedido de <b>${esc(p.cliente)}</b> por <b>${money(p.total)}</b>?<br><small class="text-muted">${devolucion}</small>`,
      textoOk: "Sí, cancelar pedido", peligro: true, pedirMotivo: true, placeholder: "Motivo de la cancelación",
    });
    if (!r.ok) return;
    try { const res = await API.pedidos.estado(p.id, "cancelado", r.motivo || null); ok("Pedido cancelado", res.mensaje); notificar(); }
    catch (e) { fail(e); }
  }

  async function avanzar(p) {
    const siguiente = p.transiciones.find((t) => ["en_cocina", "listo", "entregado"].includes(t) && !(p.estado === "listo" && t === "en_cocina"));
    if (!siguiente) return;
    try { const r = await API.pedidos.estado(p.id, siguiente); ok("Estado actualizado", r.mensaje); notificar(); }
    catch (e) { fail(e); }
  }

  global.Pedidos = {
    nuevo: () => abrirFormulario(),
    editar: async (id) => { try { abrirFormulario((await API.pedidos.obtener(id)).data); } catch (e) { fail(e); } },
    verDetalle, cancelar, avanzar,
    onChange: (fn) => listeners.push(fn),
    invalidarProductos: () => { productosCache = null; },
  };
})(window);
