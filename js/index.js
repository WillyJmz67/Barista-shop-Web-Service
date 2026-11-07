const BREW_RECIPES = {
  v60: {
    category: "Filtrado por gravedad · Claridad & Notas Florales",
    title: "Hario V60 · Receta Base",
    desc: "Ideal para cafés colombianos de altura (Huila, Nariño, Tolima). Resalta la acidez cítrica brillante, aromas florales y una sedosidad limpia en boca.",
    ratio: "1 : 15",
    grind: "Media-fina",
    temp: "92 °C",
    time: "2:45 min",
    ctaHref: "/productos/?cat=utensilios",
    steps: [
      "Purga el filtro de papel con agua caliente para eliminar sabores celulósicos y precalentar el cono V60.",
      "Agrega 20g de café fresco (molienda media-fina) y vierte 50ml de agua en espiral para el bloom durante 35 segundos.",
      "Realiza dos vertidos circulares con tetera cuello de cisne hasta completar 300ml totales a los 2:00 minutos.",
      "Deja drenar por completo hasta los 2:45 min, sirve en taza precalentada y disfruta.",
    ],
  },
  chemex: {
    category: "Doble filtrado · Pureza & Dulzor Cristalino",
    title: "Chemex Clásica · 6 Tazas",
    desc: "Gracias a sus filtros de triple grosor, retiene aceites pesados y entrega una taza extraordinariamente limpia con notas a miel, jazmín y té negro.",
    ratio: "1 : 16",
    grind: "Media",
    temp: "93 °C",
    time: "4:00 min",
    ctaHref: "/productos/?cat=utensilios",
    steps: [
      "Coloca el filtro Chemex con el lado de 3 capas hacia el pico vertedor y humedécelo abundantemente con agua caliente.",
      "Descarta el agua de precalentamiento, añade 30g de café en molienda media y realiza un bloom con 70ml por 45 segundos.",
      "Vierte en círculos concéntricos desde el centro hacia afuera sin tocar el papel hasta llegar a 480ml.",
      "Retira el filtro a los 4:00 minutos, agita suavemente la jarra Chemex para oxigenar y sirve.",
    ],
  },
  prensa: {
    category: "Inmersión completa · Cuerpo Sedoso & Chocolate",
    title: "Prensa Francesa · Inmersión",
    desc: "Sin filtro de papel: conserva todos los lípidos aromáticos del grano. Perfecta para quienes aman tazas densas con notas a cacao, nueces y panela.",
    ratio: "1 : 14",
    grind: "Gruesa",
    temp: "94 °C",
    time: "4:00 min",
    ctaHref: "/productos/?cat=utensilios",
    steps: [
      "Precalienta el vaso de vidrio borosilicato con agua caliente y añade 22g de café en molienda gruesa uniforme.",
      "Vierte 310ml de agua a 94°C asegurando que toda la cama de café quede bien hidratada.",
      "A los 4:00 minutos rompe suavemente la costra superior con una cuchara y retira la espuma superficial.",
      "Baja el émbolo de acero inoxidable con presión mínima y sirve inmediatamente para evitar sobre-extracción.",
    ],
  },
  aeropress: {
    category: "Inmersión & Presión Neumática · Versatilidad Total",
    title: "AeroPress · Método Invertido",
    desc: "Combina inmersión uniforme con micro-filtrado a presión. Logra una taza redonda, dulce, sin amargor ni sedimentos en menos de dos minutos.",
    ratio: "1 : 13",
    grind: "Media-fina",
    temp: "88 °C",
    time: "1:45 min",
    ctaHref: "/productos/?cat=utensilios",
    steps: [
      "Coloca un micro-filtro de papel en la tapa perforada y enjuágalo con agua tibia.",
      "En posición invertida, agrega 17g de café y vierte 220ml de agua a 88°C.",
      "Remueve suavemente 5 veces, coloca la tapa con filtro e infunde hasta el minuto 1:15.",
      "Voltea sobre tu taza firme y presiona con peso constante durante 30 segundos hasta escuchar el siseo.",
    ],
  },
  moka: {
    category: "Percolación por vapor · Intensidad Tradicional",
    title: "Cafetera Moka Italiana",
    desc: "El clásico europeo para preparar en casa una bebida intensa, aromática y de cuerpo cremoso ideal para tomar sola o con leche texturizada.",
    ratio: "1 : 10",
    grind: "Fina (no polvo)",
    temp: "Agua caliente",
    time: "3:00 min",
    ctaHref: "/productos/?cat=utensilios",
    steps: [
      "Llena la base con agua previamente hervida justo hasta debajo de la válvula de seguridad.",
      "Llena el embudo metálico con café en molienda fina al ras, nivelando sin compactar (no tampear).",
      "Enrosca con cuidado usando un paño y lleva a fuego bajo con la tapa abierta.",
      "Apenas el flujo se torne color miel claro y empiece a burbujear, retira del fuego y enfría la base bajo el grifo.",
    ],
  },
};

document.addEventListener("DOMContentLoaded", async () => {
  initBrewGuide();
  try {
    const res = await fetch("/api/productos/destacados");
    const destacados = await res.json();
    renderProductos(destacados, "destacadosGrid");
  } catch (e) {
    console.error("Error cargando destacados:", e);
  }
});

function initBrewGuide() {
  const tabs = document.querySelectorAll(".brew-tab");
  if (!tabs.length) return;

  tabs.forEach(tab => {
    tab.addEventListener("click", () => {
      tabs.forEach(t => t.classList.remove("active"));
      tab.classList.add("active");
      const recipe = BREW_RECIPES[tab.dataset.method];
      if (!recipe) return;

      document.getElementById("brewCategory").textContent = recipe.category;
      document.getElementById("brewTitle").textContent = recipe.title;
      document.getElementById("brewDesc").textContent = recipe.desc;
      document.getElementById("brewRatio").textContent = recipe.ratio;
      document.getElementById("brewGrind").textContent = recipe.grind;
      document.getElementById("brewTemp").textContent = recipe.temp;
      document.getElementById("brewTime").textContent = recipe.time;
      const cta = document.getElementById("brewCta");
      if (cta) cta.href = recipe.ctaHref;

      const list = document.getElementById("brewStepsList");
      if (list) {
        list.innerHTML = recipe.steps
          .map((s, idx) => `<li><span class="brew-step-num">${idx + 1}</span><span>${s}</span></li>`)
          .join("");
      }
    });
  });
}
