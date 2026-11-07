document.addEventListener("DOMContentLoaded", () => {
  initNavbar();
  initCart();
  initWhatsApp();
  initProductModal();
  initNewsletter();
});

const CATEGORY_LABELS = {
  utensilios: "Utensilios & Métodos",
  herramientas: "Herramientas Pro",
  filtros: "Filtros de Precisión",
  accesorios: "Cerámica & Accesorios",
  kits: "Kits de Barismo",
};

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
    if (window.scrollY > 12) navbar.classList.add("scrolled");
    else navbar.classList.remove("scrolled");
  }, { passive: true });
}

function formatPrice(price) {
  return "$" + Math.round(Number(price) || 0).toLocaleString("es-CO") + " COP";
}

function getWhatsAppLink(message) {
  const num = (typeof CONFIG !== "undefined" && CONFIG.WHATSAPP_NUMBER) ? CONFIG.WHATSAPP_NUMBER : "573173169936";
  const encoded = typeof message === "string" && message.includes("%")
    ? message
    : encodeURIComponent(message || "Hola Café & Barista, quiero asesoría.");
  return `https://wa.me/${num}?text=${encoded}`;
}

function buildClientWhatsAppOrderUrl(cart, shipping = {}, orderId = null) {
  const lines = ["¡Hola Café & Barista! ☕✨", "Quiero realizar el siguiente pedido:", ""];
  let total = 0;
  for (const item of cart) {
    const qty = Number(item.cantidad) || 1;
    const price = Number(item.precio) || 0;
    const sub = qty * price;
    total += sub;
    lines.push(`• ${qty}x ${item.nombre} (${formatPrice(price)} c/u) = ${formatPrice(sub)}`);
  }
  lines.push(`\n*Total estimado:* ${formatPrice(total)}`);
  if (shipping.name || shipping.city || shipping.address || shipping.phone) {
    lines.push("\n*Datos de entrega:*");
    if (shipping.name) lines.push(`👤 Nombre: ${shipping.name}`);
    if (shipping.phone) lines.push(`📱 Tel: ${shipping.phone}`);
    if (shipping.city) lines.push(`📍 Ciudad: ${shipping.city}`);
    if (shipping.address) lines.push(`🏠 Dirección: ${shipping.address}`);
  }
  if (orderId) lines.push(`\n🧾 Referencia de pedido: #${orderId}`);
  return getWhatsAppLink(lines.join("\n"));
}

function openExternalUrl(url) {
  const win = window.open(url, "_blank", "noopener,noreferrer");
  if (!win) {
    window.location.href = url;
  }
}

function initWhatsApp() {
  const defaultMsg = (typeof CONFIG !== "undefined" && CONFIG.WHATSAPP_MESSAGE)
    ? CONFIG.WHATSAPP_MESSAGE
    : "Hola, quiero información sobre sus productos de café";
  const waLink = getWhatsAppLink(defaultMsg);

  document.querySelectorAll(
    '[id$="WhatsApp"]:not(#modalWhatsApp), [id^="whatsapp"]:not(#whatsappCheckoutBtn), #whatsappFloat'
  ).forEach(el => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      openExternalUrl(waLink);
    });
  });

  document.getElementById("whatsappCheckoutBtn")?.addEventListener("click", async (e) => {
    e.preventDefault();
    const cart = getCart();
    if (cart.length === 0) return;
    await checkoutWhatsApp(cart);
  });
}

function initNewsletter() {
  const form = document.getElementById("newsletterForm");
  if (form) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      showToast("✓", "Bienvenido al Círculo Barista. Te escribiremos pronto.");
      const input = form.querySelector("input");
      if (input) input.value = "";
    });
  }
}

/* ── CART ────────────────────────────────────────────────────────────────── */
function getCart() {
  try { return JSON.parse(localStorage.getItem("cafeCart") || "[]"); } catch { return []; }
}

function setCart(cart) {
  localStorage.setItem("cafeCart", JSON.stringify(cart));
}

function getQuickShipping() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("lastShipping") || "{}"); } catch { saved = {}; }
  const name = document.getElementById("quickName")?.value.trim() || saved.name || "";
  const phone = document.getElementById("quickPhone")?.value.trim() || saved.phone || "";
  const city = document.getElementById("quickCity")?.value.trim() || saved.city || "";
  const address = document.getElementById("quickAddress")?.value.trim() || saved.address || "";
  const shipping = { ...saved, name, phone, city, address };
  try { localStorage.setItem("lastShipping", JSON.stringify(shipping)); } catch {}
  return shipping;
}

function populateQuickShippingInputs() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("lastShipping") || "{}"); } catch { saved = {}; }
  if (document.getElementById("quickName") && saved.name) document.getElementById("quickName").value = saved.name;
  if (document.getElementById("quickPhone") && saved.phone) document.getElementById("quickPhone").value = saved.phone;
  if (document.getElementById("quickCity") && saved.city) document.getElementById("quickCity").value = saved.city;
  if (document.getElementById("quickAddress") && saved.address) document.getElementById("quickAddress").value = saved.address;
}

function updateShippingProgress(total) {
  const threshold = (typeof CONFIG !== "undefined" && CONFIG.FREE_SHIPPING_THRESHOLD) ? CONFIG.FREE_SHIPPING_THRESHOLD : 200000;
  const textEl = document.getElementById("shippingProgressText");
  const fillEl = document.getElementById("shippingProgressFill");
  if (!textEl || !fillEl) return;

  if (total <= 0) {
    textEl.innerHTML = `Envío nacional <strong>gratis</strong> en compras desde ${formatPrice(threshold)}`;
    fillEl.style.width = "0%";
  } else if (total >= threshold) {
    textEl.innerHTML = `🎉 ¡Felicidades! Tienes <strong>envío nacional gratis</strong> en este pedido`;
    fillEl.style.width = "100%";
  } else {
    const missing = threshold - total;
    const pct = Math.min(100, Math.round((total / threshold) * 100));
    textEl.innerHTML = `Te faltan <strong>${formatPrice(missing)}</strong> para envío nacional gratis`;
    fillEl.style.width = `${pct}%`;
  }
}

function updateCartUI() {
  const cart = getCart();
  const badge = document.getElementById("cartBadge");
  const items = document.getElementById("cartItems");
  const footer = document.getElementById("cartFooter");

  const count = cart.reduce((s, i) => s + (Number(i.cantidad) || 1), 0);
  const total = cart.reduce((s, i) => s + (Number(i.precio) || 0) * (Number(i.cantidad) || 1), 0);

  if (badge) {
    if (count > 0) {
      badge.textContent = count;
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  }

  updateShippingProgress(total);

  if (items) {
    if (cart.length === 0) {
      items.innerHTML = `<div class="cart-empty"><span class="empty-icon">☕</span><p>Tu selección está vacía.<br><span>Explora el catálogo y arma tu estación de café.</span></p></div>`;
      if (footer) footer.style.display = "none";
      return;
    }

    if (footer) footer.style.display = "block";

    items.innerHTML = cart.map(item => {
      const fallbackUrl = `/img/placeholder/${encodeURIComponent(item.slug || "cafe")}.svg`;
      return `
      <div class="cart-item">
        <img class="cart-item-img" src="${item.imagen || fallbackUrl}" alt="${item.nombre}" loading="lazy" onerror="this.onerror=null;this.src='${fallbackUrl}'">
        <div class="cart-item-info">
          <div class="cart-item-nombre">${item.nombre}</div>
          <div class="cart-item-precio">${formatPrice(item.precio)} c/u</div>
          <div class="cart-item-cantidad">
            <button type="button" onclick="cambiarCantidad(${item.id}, -1)" aria-label="Disminuir">−</button>
            <span>${item.cantidad}</span>
            <button type="button" onclick="cambiarCantidad(${item.id}, 1)" aria-label="Aumentar">+</button>
            <button type="button" class="cart-item-eliminar" onclick="eliminarDelCarrito(${item.id})" title="Eliminar">✕</button>
          </div>
        </div>
      </div>`;
    }).join("");
  }

  const totalEl = document.getElementById("cartTotal");
  if (totalEl) totalEl.textContent = formatPrice(total);
}

function agregarAlCarrito(producto, qty = 1) {
  if (producto.stock === false) {
    showToast("!", "Esta pieza se encuentra agotada por el momento");
    return;
  }
  const cantidad = Math.max(1, Number(qty) || 1);
  const cart = getCart();
  const existing = cart.find(i => i.id === producto.id);
  if (existing) {
    existing.cantidad += cantidad;
  } else {
    cart.push({ ...producto, cantidad });
  }
  setCart(cart);
  updateCartUI();
  showToast("✓", `${producto.nombre} añadido a tu selección`);
}

window.cambiarCantidad = function(id, delta) {
  const cart = getCart();
  const item = cart.find(i => i.id === id);
  if (!item) return;
  item.cantidad += delta;
  if (item.cantidad <= 0) {
    cart.splice(cart.indexOf(item), 1);
  }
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

  if (toggle) toggle.addEventListener("click", (e) => {
    e.preventDefault();
    overlay?.classList.add("open");
    sidebar?.classList.add("open");
    document.body.style.overflow = "hidden";
  });
  if (overlay) overlay.addEventListener("click", closeCartSidebar);
  if (close) close.addEventListener("click", closeCartSidebar);

  populateQuickShippingInputs();

  const checkoutBtn = document.getElementById("checkoutBtn");
  if (checkoutBtn) {
    if (typeof CONFIG !== "undefined" && CONFIG.HAS_MERCADOPAGO) {
      checkoutBtn.style.display = "inline-flex";
      checkoutBtn.addEventListener("click", () => {
        const cart = getCart();
        if (cart.length === 0) return;
        openShippingModal(cart);
      });
    } else {
      checkoutBtn.style.display = "none";
    }
  }

  updateCartUI();
}

async function checkoutWhatsApp(cart, shipping = null) {
  const shipData = shipping || getQuickShipping();
  const btn = document.getElementById("whatsappCheckoutBtn");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Preparando tu pedido...";
  }

  let targetUrl = buildClientWhatsAppOrderUrl(cart, shipData);

  try {
    const res = await fetch("/api/whatsapp-order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: cart, shipping: shipData }),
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
      btn.textContent = "Confirmar pedido por WhatsApp";
    }
  }

  setCart([]);
  updateCartUI();
  window.closeCartSidebar?.();
  window.closeShippingModal?.();
  openExternalUrl(targetUrl);
}

/* ── SHIPPING MODAL (MercadoPago) ────────────────────────────────────────── */
let shippingCart = null;

function openShippingModal(cart) {
  shippingCart = cart;
  if (!document.getElementById("shippingModal")) createShippingModal();
  document.getElementById("shippingModal").classList.add("open");
}

window.closeShippingModal = function() {
  document.getElementById("shippingModal")?.classList.remove("open");
  shippingCart = null;
};

function createShippingModal() {
  const html = `
  <div class="modal-overlay" id="shippingModal">
    <div class="modal" style="max-width:500px">
      <button class="modal-close" onclick="closeShippingModal()">✕</button>
      <p class="eyebrow">Despacho nacional</p>
      <h3 style="font-family:var(--serif);font-size:1.85rem;margin-bottom:0.35rem;color:var(--ink)">Datos de envío</h3>
      <p style="color:var(--ink-soft);font-size:0.86rem;margin-bottom:1.35rem">
        Completa tus datos para procesar el envío de tus herramientas de café.
      </p>
      <form id="shippingForm">
        <div class="form-group">
          <label>Nombre completo *</label>
          <input type="text" name="name" required placeholder="Juan Pérez">
        </div>
        <div class="form-group">
          <label>Email *</label>
          <input type="email" name="email" required placeholder="juan@email.com">
        </div>
        <div class="form-group">
          <label>Teléfono / WhatsApp *</label>
          <input type="tel" name="phone" required placeholder="+57 300 123 4567">
        </div>
        <div class="form-group">
          <label>Ciudad *</label>
          <input type="text" name="city" required placeholder="Villavicencio, Bogotá, Medellín...">
        </div>
        <div class="form-group">
          <label>Dirección completa *</label>
          <textarea name="address" rows="2" required placeholder="Calle 123 #45-67, Apto 301, Barrio"></textarea>
        </div>
        <div style="display:flex;gap:0.75rem;margin-top:1.2rem">
          <button type="button" class="btn btn-light" onclick="closeShippingModal()" style="flex:1">Cancelar</button>
          <button type="submit" class="btn btn-primary" style="flex:1">Continuar al pago</button>
        </div>
      </form>
    </div>
  </div>`;
  document.body.insertAdjacentHTML("beforeend", html);
  document.getElementById("shippingForm").addEventListener("submit", handleShippingSubmit);
  document.getElementById("shippingModal").addEventListener("click", (e) => {
    if (e.target.id === "shippingModal") closeShippingModal();
  });
}

async function handleShippingSubmit(e) {
  e.preventDefault();
  const form = e.target;
  const shipping = Object.fromEntries(new FormData(form));
  localStorage.setItem("lastShipping", JSON.stringify(shipping));

  const btn = form.querySelector('button[type="submit"]');
  btn.disabled = true;
  btn.textContent = "Procesando...";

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
      closeShippingModal();
      window.closeCartSidebar?.();
      openExternalUrl(data.init_point || data.url);
    } else {
      showToast("!", "No se pudo iniciar el pago online. Confirmando por WhatsApp...");
    }
  } catch {
    showToast("!", "Error de conexión. Intenta confirmar por WhatsApp.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Continuar al pago";
  }
}

/* ── PRODUCT MODAL ───────────────────────────────────────────────────────── */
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

  if (closeBtn) closeBtn.addEventListener("click", () => overlay.classList.remove("open"));
  if (overlay) overlay.addEventListener("click", (e) => {
    if (e.target === overlay) overlay.classList.remove("open");
  });

  if (minusBtn && qtyVal) {
    minusBtn.addEventListener("click", () => {
      modalQty = Math.max(1, modalQty - 1);
      qtyVal.textContent = modalQty;
    });
  }

  if (plusBtn && qtyVal) {
    plusBtn.addEventListener("click", () => {
      modalQty = Math.min(20, modalQty + 1);
      qtyVal.textContent = modalQty;
    });
  }

  if (agregarBtn) {
    agregarBtn.addEventListener("click", () => {
      if (modalProducto) {
        agregarAlCarrito(modalProducto, modalQty);
        overlay.classList.remove("open");
      }
    });
  }

  if (whatsappBtn) {
    whatsappBtn.addEventListener("click", () => {
      if (modalProducto) {
        const msg = `¡Hola Café & Barista! ☕ Quiero consultar por *${modalProducto.nombre}* (${formatPrice(modalProducto.precio)}).`;
        openExternalUrl(getWhatsAppLink(msg));
      }
    });
  }
}

window.abrirModal = function(producto) {
  modalProducto = producto;
  modalQty = 1;
  const qtyVal = document.getElementById("modalQtyVal");
  if (qtyVal) qtyVal.textContent = "1";

  const fallbackUrl = `/img/placeholder/${encodeURIComponent(producto.slug || "cafe")}.svg`;
  const imgEl = document.getElementById("modalImg");
  if (imgEl) {
    imgEl.onerror = function() {
      this.onerror = null;
      this.src = fallbackUrl;
    };
    imgEl.src = producto.imagen || fallbackUrl;
    imgEl.alt = producto.nombre;
  }

  document.getElementById("modalNombre").textContent = producto.nombre;
  document.getElementById("modalDesc").textContent = producto.descripcion || producto.descripcion_corta;
  document.getElementById("modalPrecio").textContent = formatPrice(producto.precio);

  const catEl = document.getElementById("modalCat");
  if (catEl) {
    catEl.textContent = CATEGORY_LABELS[producto.categoria] || producto.categoria || "Selección de la casa";
  }

  const agregarBtn = document.getElementById("modalAgregar");
  if (agregarBtn) {
    const sinStock = producto.stock === false;
    agregarBtn.disabled = sinStock;
    agregarBtn.textContent = sinStock ? "Agotado" : "Añadir a mi selección";
  }

  document.getElementById("productModal").classList.add("open");
};

/* ── TOAST ───────────────────────────────────────────────────────────────── */
function showToast(icon, message) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.innerHTML = `<span class="toast-icon">${icon}</span><span class="toast-message">${message}</span>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(100%)";
    toast.style.transition = "0.3s ease";
    setTimeout(() => toast.remove(), 300);
  }, 3200);
}

/* ── RENDER PRODUCT CARDS ────────────────────────────────────────────────── */
window.renderProductos = function(productos, containerId = "productosGrid") {
  const grid = document.getElementById(containerId);
  if (!grid) return;

  if (!productos || productos.length === 0) {
    grid.innerHTML = `
      <div style="text-align:center;padding:3rem 1rem;grid-column:1/-1;background:var(--card);border:1px solid var(--line);border-radius:var(--radius)">
        <p style="font-family:var(--serif);font-size:1.6rem;margin-bottom:0.4rem">No encontramos coincidencias</p>
        <p style="color:var(--ink-soft);font-size:0.9rem">Intenta con otro término de búsqueda o selecciona otra categoría.</p>
      </div>`;
    return;
  }

  grid.innerHTML = productos.map((p, i) => {
    const sinStock = p.stock === false;
    const catLabel = CATEGORY_LABELS[p.categoria] || p.categoria;
    const fallbackUrl = `/img/placeholder/${encodeURIComponent(p.slug || "cafe")}.svg`;
    return `
    <article class="producto-card${sinStock ? " sin-stock" : ""}" data-idx="${i}" role="button" tabindex="0">
      <div class="producto-media">
        <div class="producto-badges">
          ${p.destacado ? `<span class="badge-pill badge-destacado">★ Favorito</span>` : ""}
          ${sinStock ? `<span class="badge-pill badge-agotado">Agotado</span>` : ""}
        </div>
        <img class="producto-img" src="${p.imagen || fallbackUrl}" alt="${p.nombre}" loading="lazy" onerror="this.onerror=null;this.src='${fallbackUrl}'">
        <span class="producto-quickview">Vista rápida</span>
      </div>
      <div class="producto-info">
        <span class="producto-categoria">${catLabel}</span>
        <h3 class="producto-nombre">${p.nombre}</h3>
        <p class="producto-descripcion">${p.descripcion_corta || ""}</p>
        <div class="producto-footer">
          <div class="producto-precio-wrap">
            <span class="producto-precio-label">Precio</span>
            <span class="producto-precio">${Math.round(p.precio).toLocaleString("es-CO")}</span>
          </div>
          <button class="btn-agregar${sinStock ? " agotado" : ""}" data-idx="${i}" ${sinStock ? "disabled" : ""}>
            ${sinStock ? "Agotado" : "+ Añadir"}
          </button>
        </div>
      </div>
    </article>`;
  }).join("");

  grid._productos = productos;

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
      const originalText = btn.textContent;
      btn.classList.add("added");
      btn.textContent = "✓ Añadido";
      setTimeout(() => {
        btn.classList.remove("added");
        btn.textContent = originalText;
      }, 950);
    });
  });
};
