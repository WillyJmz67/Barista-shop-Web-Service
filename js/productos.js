document.addEventListener("DOMContentLoaded", async () => {
  const productos = await cargarProductos();
  if (!productos) return;

  updateCategoryCounts(productos);

  const params = new URLSearchParams(window.location.search);
  let currentCat = params.get("cat") || "todas";
  let currentSearch = "";
  let currentSort = "featured";

  const btns = document.querySelectorAll(".filtro-btn");
  const searchInput = document.getElementById("searchInput");
  const sortSelect = document.getElementById("sortSelect");

  function applyFilters() {
    let list = currentCat === "todas"
      ? [...productos]
      : productos.filter(p => p.categoria === currentCat);

    if (currentSearch) {
      const q = currentSearch.toLowerCase();
      list = list.filter(p =>
        (p.nombre || "").toLowerCase().includes(q) ||
        (p.descripcion || "").toLowerCase().includes(q) ||
        (p.descripcion_corta || "").toLowerCase().includes(q) ||
        (p.categoria || "").toLowerCase().includes(q)
      );
    }

    if (currentSort === "price-asc") {
      list.sort((a, b) => a.precio - b.precio);
    } else if (currentSort === "price-desc") {
      list.sort((a, b) => b.precio - a.precio);
    } else if (currentSort === "name-asc") {
      list.sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
    } else {
      list.sort((a, b) => (Number(b.destacado) - Number(a.destacado)) || (a.id - b.id));
    }

    const countEl = document.getElementById("catalogCount");
    if (countEl) {
      countEl.textContent = `${list.length} ${list.length === 1 ? "pieza disponible" : "piezas disponibles"}`;
    }

    renderProductos(list, "productosGrid");
  }

  btns.forEach(btn => {
    btn.addEventListener("click", () => {
      btns.forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      currentCat = btn.dataset.cat;
      const url = new URL(window.location);
      if (currentCat === "todas") url.searchParams.delete("cat");
      else url.searchParams.set("cat", currentCat);
      window.history.replaceState({}, "", url);
      applyFilters();
    });
  });

  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      currentSearch = e.target.value.trim();
      applyFilters();
    });
  }

  if (sortSelect) {
    sortSelect.addEventListener("change", (e) => {
      currentSort = e.target.value;
      applyFilters();
    });
  }

  btns.forEach(b => b.classList.remove("active"));
  const activeBtn = document.querySelector(`.filtro-btn[data-cat="${currentCat}"]`) || document.querySelector('.filtro-btn[data-cat="todas"]');
  if (activeBtn) activeBtn.classList.add("active");
  applyFilters();
});

function updateCategoryCounts(productos) {
  document.querySelectorAll("[data-count-for]").forEach(el => {
    const cat = el.dataset.countFor;
    const count = cat === "todas"
      ? productos.length
      : productos.filter(p => p.categoria === cat).length;
    el.textContent = `(${count})`;
  });
}

async function cargarProductos() {
  try {
    const res = await fetch("/api/productos");
    return await res.json();
  } catch (e) {
    console.error("Error cargando productos:", e);
    return null;
  }
}
