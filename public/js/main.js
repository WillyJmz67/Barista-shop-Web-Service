document.addEventListener("DOMContentLoaded", () => {
  initNavbar();
  initCart();
  initWhatsApp();
  initProductModal();
});

const CATEGORY_LABELS = {
  utensilios: "Cafeteras & Métodos",
  herramientas: "Molinos & Precisión",
  filtros: "Filtros de Café",
  accesorios: "Tazas & Cerámica",
  kits: "Kits Barista",
};

function getConfig() {
  return window.CONFIG || {
    WHATSAPP_NUMBER: "573173169936",
    WHATSAPP_MESSAGE: "¡Hola Café & Barista! Quiero asesoría sobre insumos de café.",
    SHOP_NAME: "Café & Barista",
    FREE_SHIPPING_THRESHOLD: 200000,
    HAS_MERCADOPAGO: false,
  };
}

function initNavbar() {
  const navbar = document.getElementById("navbar");
  const toggle = document.getElementById("navToggle");
  const links = document.getElementById("navLinks");

  if (toggle && links) {
    toggle.addEventListener("click", () => links.classList.toggle("open"));
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".navbar")) links.classList.remove("open");
    });
  }

  window.addEventListener("scroll", () => {
    if (!navbar) return;
    navbar.classList.toggle("scrolled", window.scrollY > 10);
  }, { passive: true });
}

function formatPrice(price) {
  return "$" + Math.round(Number(price) || 0).toLocaleString("es-CO");
}

function getWhatsAppLink(message) {
  const cfg = getConfig();
  const text = typeof message === "string" ? message : cfg.WHATSAPP_MESSAGE;
  return `https://wa.me/${cfg.WHATSAPP_NUMBER}?text=${encodeURIComponent(text)}`;
}

function openExternalUrl(url) {
  const win = window.open(url, "_blank", "noopener,noreferrer");
  if (!win) window.location.href = url;
}

function buildLocalWhatsAppUrl(cart, shipping = {}) {
  const cfg = getConfig();
  const lines = [`¡Hola ${cfg.SHOP_NAME}! Quiero confirmar este pedido:`, ""];
  let total = 0;
  for (const item of cart) {
    const qty = Number(item.cantidad) || 1;
    const price = Number(item.precio) || 0;
    const sub = qty * price;
    total += sub;
    lines.push(`• ${qty}x ${item.nombre} (${formatPrice(price)} c/u) = ${formatPrice(sub)}`);
  }
  lines.push(`\n*Total del pedido:* ${formatPrice(total)} COP`);
  if (total >= (cfg.FREE_SHIPPING_THRESHOLD || 200000)) {
    lines.push("*Envío nacional:* GRATIS");
  }
  if (shipping.name || shipping.city || shipping.address || shipping.phone) {
    lines.push("\n*Datos de entrega:*");
    if (shipping.name) lines.push(`- Nombre: ${shipping.name}`);
    if (shipping.phone) lines.push(`- Teléfono: ${shipping.phone}`);
    if (shipping.city) lines.push(`- Ciudad: ${shipping.city}`);
    if (shipping.address) lines.push(`- Dirección: ${shipping.address}`);
  }
  return getWhatsAppLink(lines.join("\n"));
}

function initWhatsApp() {
  const cfg = getConfig();
  const defaultLink = getWhatsAppLink(cfg.WHATSAPP_MESSAGE);

  document.querySelectorAll(
    '[data-wa-link], #heroWhatsApp, #footerWhatsApp, #aboutWhatsApp, #errorWhatsApp, #bannerWhatsApp, #whatsappFloat'
  ).forEach(el => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      const customMsg = el.getAttribute("data-wa-msg");
      openExternalUrl(customMsg ? getWhatsAppLink(customMsg) : defaultLink);
    });
  });

  document.getElementById("whatsappCheckoutBtn")?.addEventListener("click", async (e) => {
    e.preventDefault();
    const cart = getCart();
    if (!cart.length) return;
    await checkoutWhatsApp(cart);
  });
}

/* ── CARRITO ─────────────────────────────────────────────────────────────── */
function getCart() {
  try { return JSON.parse(localStorage.getItem("cafeCart") || "[]"); } catch { return []; }
}

function setCart(cart) {
  localStorage.setItem("cafeCart", JSON.stringify(cart));
}

function getQuickShipping() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("lastShipping") || "{}"); } catch { saved = {}; }
  const name = document.getElementById("quickName")?.value.trim() ?? saved.name ?? "";
  const phone = document.getElementById("quickPhone")?.value.trim() ?? saved.phone ?? "";
  const city = document.getElementById("quickCity")?.value.trim() ?? saved.city ?? "";
  const address = document.getElementById("quickAddress")?.value.trim() ?? saved.address ?? "";
  const shipping = { ...saved, name, phone, city, address };
  try { localStorage.setItem("lastShipping", JSON.stringify(shipping)); } catch {}
  return shipping;
}

function restoreQuickShipping() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("lastShipping") || "{}"); } catch { saved = {}; }
  if (document.getElementById("quickName") && saved.name) document.getElementById("quickName").value = saved.name;
  if (document.getElementById("quickPhone") && saved.phone) document.getElementById("quickPhone").value = saved.phone;
  if (document.getElementById("quickCity") && saved.city) document.getElementById("quickCity").value = saved.city;
  if (document.getElementById("quickAddress") && saved.address) document.getElementById("quickAddress").value = saved.address;
}

function updateShippingBar(total) {
  const threshold = getConfig().FREE_SHIPPING_THRESHOLD || 200000;
  const textEl = document.getElementById("shippingBarText");
  const fillEl = document.getElementById("shippingBarFill");
  if (!textEl || !fillEl) return;

  if (total <= 0) {
    textEl.innerHTML = `Envío nacional <strong>gratis</strong> desde ${formatPrice(threshold)} COP`;
    fillEl.style.width = "0%";
  } else if (total >= threshold) {
    textEl.innerHTML = `✓ ¡Tienes <strong>envío nacional gratis</strong> en este pedido!`;
    fillEl.style.width = "100%";
  } else {
    const diff = threshold - total;
    const pct = Math.min(100, Math.round((total / threshold) * 100));
    textEl.innerHTML = `Agrega <strong>${formatPrice(diff)}</strong> más para envío nacional gratis`;
    fillEl.style.width = `${pct}%`;
  }
}

function updateCartUI() {
  const cart = getCart();
  const badge = document.getElementById("cartBadge");
  const itemsEl = document.getElementById("cartItems");
  const footer = document.getElementById("cartFooter");

  const count = cart.reduce((sum, i) => sum + (Number(i.cantidad) || 1), 0);
  const total = cart.reduce((sum, i) => sum + (Number(i.precio) || 0) * (Number(i.cantidad) || 1), 0);

  if (badge) {
    badge.textContent = count;
    badge.classList.toggle("hidden", count === 0);
  }

  updateShippingBar(total);

  if (itemsEl) {
    if (cart.length === 0) {
      itemsEl.innerHTML = `
        <div class="cart-empty">
          <div class="cart-empty-icon">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>
          </div>
          <p style="font-weight:700;color:var(--ink);margin-bottom:0.25rem">Tu carrito está vacío</p>
          <p style="font-size:0.84rem">Explora nuestros métodos, molinos y filtros para armar tu pedido.</p>
        </div>`;
      if (footer) footer.style.display = "none";
      return;
    }

    if (footer) footer.style.display = "block";

    itemsEl.innerHTML = cart.map(item => {
      const fallback = `/api/placeholder/${encodeURIComponent(item.slug || "producto")}.svg`;
      return `
      <div class="cart-item">
        <img class="cart-item-img" src="${item.imagen || fallback}" alt="${item.nombre}" loading="lazy" onerror="this.onerror=null;this.src='${fallback}'">
        <div class="cart-item-info">
          <div class="cart-item-nombre">${item.nombre}</div>
          <div class="cart-item-precio">${formatPrice(item.precio)} COP c/u</div>
          <div class="cart-item-controls">
            <button type="button" class="qty-step" onclick="cambiarCantidad(${item.id}, -1)" aria-label="Menos">−</button>
            <span>${item.cantidad}</span>
            <button type="button" class="qty-step" onclick="cambiarCantidad(${item.id}, 1)" aria-label="Más">+</button>
            <button type="button" class="cart-item-remove" onclick="eliminarDelCarrito(${item.id})">Quitar</button>
          </div>
        </div>
      </div>`;
    }).join("");
  }

  const totalEl = document.getElementById("cartTotal");
  if (totalEl) totalEl.textContent = `${formatPrice(total)} COP`;
}

function agregarAlCarrito(producto, qty = 1) {
  if (producto.stock === false) {
    showToast("Agotado temporalmente");
    return;
  }
  const cantidad = Math.max(1, Number(qty) || 1);
  const cart = getCart();
  const existing = cart.find(i => i.id === producto.id);
  if (existing) existing.cantidad += cantidad;
  else cart.push({ ...producto, cantidad });

  setCart(cart);
  updateCartUI();
  showToast(`${producto.nombre} agregado al carrito`);
}

window.cambiarCantidad = function(id, delta) {
  const cart = getCart();
  const item = cart.find(i => i.id === id);
  if (!item) return;
  item.cantidad += delta;
  if (item.cantidad <= 0) cart.splice(cart.indexOf(item), 1);
  setCart(cart);
  updateCartUI();
};

window.eliminarDelCarrito = function(id) {
  setCart(getCart().filter(i => i.id !== id));
  updateCartUI();
};

function initCart() {
  const toggle = document.getElementById("cartToggle");
  const overlay = document.getElementById("cartOverlay");
  const sidebar = document.getElementById("cartSidebar");
  const close = document.getElementById("cartClose");

  function closeCartSidebar() {
    overlay?.classList.remove("open");
    sidebar?.classList.remove("open");
    document.body.style.overflow = "";
  }

  window.closeCartSidebar = closeCartSidebar;

  toggle?.addEventListener("click", (e) => {
    e.preventDefault();
    overlay?.classList.add("open");
    sidebar?.classList.add("open");
    document.body.style.overflow = "hidden";
  });
  overlay?.addEventListener("click", closeCartSidebar);
  close?.addEventListener("click", closeCartSidebar);

  restoreQuickShipping();

  const mpBtn = document.getElementById("checkoutBtn");
  if (mpBtn) {
    if (getConfig().HAS_MERCADOPAGO) {
      mpBtn.style.display = "inline-flex";
      mpBtn.addEventListener("click", () => {
        const cart = getCart();
        if (cart.length) openShippingModal(cart);
      });
    } else {
      mpBtn.style.display = "none";
    }
  }

  updateCartUI();
}

async function checkoutWhatsApp(cart) {
  const shipping = getQuickShipping();
  const btn = document.getElementById("whatsappCheckoutBtn");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Generando pedido...";
  }

  let targetUrl = buildLocalWhatsAppUrl(cart, shipping);

  try {
    const res = await fetch("/api/whatsapp-order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: cart, shipping }),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.url) targetUrl = data.url;
    }
  } catch (err) {
    console.warn("Usando enlace directo de WhatsApp:", err);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Finalizar pedido por WhatsApp";
    }
  }

  setCart([]);
  updateCartUI();
  window.closeCartSidebar?.();
  openExternalUrl(targetUrl);
}

/* ── MODAL DE ENVÍO (MERCADOPAGO) ────────────────────────────────────────── */
let shippingCart = null;

function openShippingModal(cart) {
  shippingCart = cart;
  if (!document.getElementById("shippingModal")) {
    const html = `
    <div class="modal-overlay" id="shippingModal">
      <div class="modal" style="max-width:480px">
        <button class="icon-close modal-close-pos" onclick="closeShippingModal()">✕</button>
        <span class="kicker">Envío Nacional</span>
        <h3 style="font-family:var(--font-display);font-size:1.65rem;margin:0.3rem 0 0.4rem">Datos de entrega</h3>
        <p style="color:var(--ink-secondary);font-size:0.86rem;margin-bottom:1.2rem">Completa tus datos para continuar a la pasarela de pago.</p>
        <form id="shippingForm">
          <div class="form-group"><label>Nombre completo *</label><input type="text" name="name" required></div>
          <div class="form-group"><label>Correo electrónico *</label><input type="email" name="email" required></div>
          <div class="form-group"><label>Teléfono / WhatsApp *</label><input type="tel" name="phone" required></div>
          <div class="form-group"><label>Ciudad *</label><input type="text" name="city" required></div>
          <div class="form-group"><label>Dirección completa *</label><textarea name="address" rows="2" required></textarea></div>
          <div style="display:flex;gap:0.65rem;margin-top:1rem">
            <button type="button" class="btn btn-outline" onclick="closeShippingModal()" style="flex:1">Cancelar</button>
            <button type="submit" class="btn btn-accent" style="flex:1">Ir a pagar</button>
          </div>
        </form>
      </div>
    </div>`;
    document.body.insertAdjacentHTML("beforeend", html);
    document.getElementById("shippingForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const shipping = Object.fromEntries(new FormData(e.target));
      localStorage.setItem("lastShipping", JSON.stringify(shipping));
      const submitBtn = e.target.querySelector('button[type="submit"]');
      submitBtn.disabled = true;
      submitBtn.textContent = "Procesando...";
      try {
        const res = await fetch("/api/create_preference", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ items: shippingCart, shipping }),
        });
        const data = await res.json();
        if (data.init_point || data.url) {
          setCart([]);
          updateCartUI();
          window.closeShippingModal();
          window.closeCartSidebar?.();
          openExternalUrl(data.init_point || data.url);
        } else {
          showToast("No se pudo iniciar el pago online");
        }
      } catch {
        showToast("Error de red. Usa el botón de WhatsApp.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Ir a pagar";
      }
    });
  }
  document.getElementById("shippingModal").classList.add("open");
}

window.closeShippingModal = function() {
  document.getElementById("shippingModal")?.classList.remove("open");
  shippingCart = null;
};

/* ── MODAL VISTA RÁPIDA DE PRODUCTO ──────────────────────────────────────── */
let modalProducto = null;
let modalQty = 1;

function initProductModal() {
  const overlay = document.getElementById("productModal");
  const closeBtn = document.getElementById("modalClose");
  const agregarBtn = document.getElementById("modalAgregar");
  const whatsappBtn = document.getElementById("modalWhatsApp");
  const minusBtn = document.getElementById("modalQtyMinus");
  const plusBtn = document.getElementById("modalQtyPlus");
  const qtyVal = document.getElementById("modalQtyVal");

  closeBtn?.addEventListener("click", () => overlay?.classList.remove("open"));
  overlay?.addEventListener("click", (e) => {
    if (e.target === overlay) overlay.classList.remove("open");
  });

  minusBtn?.addEventListener("click", () => {
    modalQty = Math.max(1, modalQty - 1);
    if (qtyVal) qtyVal.textContent = modalQty;
  });

  plusBtn?.addEventListener("click", () => {
    modalQty = Math.min(20, modalQty + 1);
    if (qtyVal) qtyVal.textContent = modalQty;
  });

  agregarBtn?.addEventListener("click", () => {
    if (modalProducto) {
      agregarAlCarrito(modalProducto, modalQty);
      overlay?.classList.remove("open");
    }
  });

  whatsappBtn?.addEventListener("click", () => {
    if (modalProducto) {
      const msg = `¡Hola Café & Barista! Me interesa *${modalProducto.nombre}* (${formatPrice(modalProducto.precio)} COP). ¿Tienen disponibilidad?`;
      openExternalUrl(getWhatsAppLink(msg));
    }
  });
}

window.abrirModal = function(producto) {
  modalProducto = producto;
  modalQty = 1;
  const qtyVal = document.getElementById("modalQtyVal");
  if (qtyVal) qtyVal.textContent = "1";

  const fallback = `/api/placeholder/${encodeURIComponent(producto.slug || "producto")}.svg`;
  const img = document.getElementById("modalImg");
  if (img) {
    img.onerror = function() { this.onerror = null; this.src = fallback; };
    img.src = producto.imagen || fallback;
    img.alt = producto.nombre;
  }

  document.getElementById("modalNombre").textContent = producto.nombre;
  document.getElementById("modalDesc").textContent = producto.descripcion || producto.descripcion_corta;
  document.getElementById("modalPrecio").textContent = `${formatPrice(producto.precio)} COP`;

  const catEl = document.getElementById("modalCat");
  if (catEl) catEl.textContent = CATEGORY_LABELS[producto.categoria] || producto.categoria;

  const agregarBtn = document.getElementById("modalAgregar");
  if (agregarBtn) {
    const out = producto.stock === false;
    agregarBtn.disabled = out;
    agregarBtn.textContent = out ? "Agotado" : "Agregar al carrito";
  }

  document.getElementById("productModal")?.classList.add("open");
};

/* ── NOTIFICACIONES TOAST ────────────────────────────────────────────────── */
function showToast(message) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.innerHTML = `<span class="toast-icon">✓</span><span>${message}</span>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transition = "opacity 0.25s ease";
    setTimeout(() => toast.remove(), 260);
  }, 2600);
}

/* ── RENDERIZADOR DE TARJETAS DE PRODUCTO ────────────────────────────────── */
window.renderProductos = function(productos, containerId = "productosGrid") {
  const grid = document.getElementById(containerId);
  if (!grid) return;

  if (!productos || productos.length === 0) {
    grid.innerHTML = `
      <div style="grid-column:1/-1;text-align:center;padding:3rem 1.5rem;background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-lg)">
        <h3 style="font-family:var(--font-display);font-size:1.45rem;margin-bottom:0.35rem">Sin resultados para tu búsqueda</h3>
        <p style="color:var(--ink-secondary);font-size:0.9rem">Prueba con otro término o selecciona "Todos los insumos".</p>
      </div>`;
    return;
  }

  grid.innerHTML = productos.map((p, idx) => {
    const out = p.stock === false;
    const catLabel = CATEGORY_LABELS[p.categoria] || p.categoria;
    const fallback = `/api/placeholder/${encodeURIComponent(p.slug || "producto")}.svg`;
    return `
    <article class="producto-card${out ? " sin-stock" : ""}" data-idx="${idx}" tabindex="0">
      <div class="producto-media">
        <div class="producto-badges">
          ${p.destacado ? `<span class="badge-tag badge-featured">Más vendido</span>` : ""}
          ${out ? `<span class="badge-tag badge-out">Agotado</span>` : ""}
        </div>
        <img class="producto-img" src="${p.imagen || fallback}" alt="${p.nombre}" loading="lazy" onerror="this.onerror=null;this.src='${fallback}'">
        <span class="producto-quick">Ver detalles</span>
      </div>
      <div class="producto-body">
        <span class="producto-cat">${catLabel}</span>
        <h3 class="producto-title">${p.nombre}</h3>
        <p class="producto-desc">${p.descripcion_corta || ""}</p>
        <div class="producto-footer">
          <span class="producto-price">${formatPrice(p.precio)} <small>COP</small></span>
          <button type="button" class="btn-agregar${out ? " agotado" : ""}" data-idx="${idx}" ${out ? "disabled" : ""}>
            ${out ? "Agotado" : "+ Agregar"}
          </button>
        </div>
      </div>
    </article>`;
  }).join("");

  grid.querySelectorAll(".producto-card").forEach(card => {
    card.addEventListener("click", (e) => {
      if (e.target.closest(".btn-agregar")) return;
      abrirModal(productos[parseInt(card.dataset.idx, 10)]);
    });
  });

  grid.querySelectorAll(".btn-agregar:not(.agotado)").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const prod = productos[parseInt(btn.dataset.idx, 10)];
      agregarAlCarrito(prod, 1);
      const prev = btn.textContent;
      btn.classList.add("added");
      btn.textContent = "✓ Agregado";
      setTimeout(() => {
        btn.classList.remove("added");
        btn.textContent = prev;
      }, 900);
    });
  });
};
