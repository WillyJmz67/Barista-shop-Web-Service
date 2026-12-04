const BREW_METHODS = {
  v60: {
    kicker: "Filtrado por gravedad · Taza limpia y floral",
    title: "Dripper V60",
    desc: "Resalta las notas frutales, cítricas y florales de los cafés suaves colombianos con una textura ligera y cristalina.",
    coffeePerCup: 15,
    ratio: 15,
    grind: "Media-fina",
    temp: "92 °C",
    time: "2:45 min",
    steps: [
      "Enjuaga el filtro de papel V60 con agua caliente para eliminar sabor a papel y precalentar el cono.",
      "Agrega el café recién molido y vierte el doble de su peso en agua durante 35 segundos (pre-infusión o bloom).",
      "Completa el agua restante en 2 vertidos circulares lentos usando tetera cuello de cisne.",
      "Retira el cono cuando termine de drenar (~2:45 min), agita suavemente y sirve.",
    ],
  },
  chemex: {
    kicker: "Triple capa de papel · Claridad extraordinaria",
    title: "Chemex Clásica",
    desc: "Sus filtros Bonded retienen aceites pesados entregando una bebida dulce, brillante y elegante ideal para compartir.",
    coffeePerCup: 16,
    ratio: 16,
    grind: "Media",
    temp: "93 °C",
    time: "4:00 min",
    steps: [
      "Ubica las 3 capas del filtro hacia el canal de vertido, purga con agua caliente y descártala.",
      "Añade el café en molienda media y humedece uniformemente durante 45 segundos.",
      "Vierte en espiral constante desde el centro sin tocar las paredes de papel.",
      "Al minuto 4:00 retira el filtro y sirve directamente desde la jarra Chemex.",
    ],
  },
  prensa: {
    kicker: "Inmersión completa · Cuerpo denso y achocolatado",
    title: "Prensa Francesa",
    desc: "Al filtrar con malla de acero inoxidable, conserva los aceites esenciales del grano logrando máximo cuerpo y notas a cacao.",
    coffeePerCup: 16,
    ratio: 14,
    grind: "Gruesa",
    temp: "94 °C",
    time: "4:00 min",
    steps: [
      "Precalienta el vaso de vidrio borosilicato y agrega el café en molienda gruesa.",
      "Vierte toda el agua a 94 °C asegurando que todos los granos queden sumergidos.",
      "Espera 4 minutos, rompe suavemente la capa superior con una cuchara y retira la espuma.",
      "Baja el émbolo sin hacer fuerza excesiva y sirve de inmediato.",
    ],
  },
  aeropress: {
    kicker: "Inmersión y presión · Versátil en menos de 2 min",
    title: "AeroPress Original",
    desc: "Combina inmersión total con micro-filtrado a presión de aire. Cero sedimentos, dulzor redondo y sin amargor.",
    coffeePerCup: 16,
    ratio: 13.5,
    grind: "Media-fina",
    temp: "88 °C",
    time: "1:45 min",
    steps: [
      "Coloca un micro-filtro circular en la tapa y humedécelo con agua caliente.",
      "Agrega el café y vierte el agua a 88 °C, removiendo suavemente durante 10 segundos.",
      "Deja infusionar hasta el minuto 1:15.",
      "Presiona con peso constante durante 30 segundos sobre una taza firme.",
    ],
  },
  moka: {
    kicker: "Extracción en estufa · Intenso estilo italiano",
    title: "Cafetera Moka",
    desc: "Produce un café concentrado, aromático y con cuerpo denso, excelente para tomar corto o mezclar con leche texturizada.",
    coffeePerCup: 18,
    ratio: 9,
    grind: "Fina (sin compactar)",
    temp: "Agua caliente",
    time: "3:00 min",
    steps: [
      "Llena la base con agua previamente caliente justo por debajo de la válvula de seguridad.",
      "Llena la canastilla con café fino al ras sin presionar (nunca tampear).",
      "Enrosca la parte superior y pon a fuego medio-bajo con la tapa levantada.",
      "Cuando el hilo de café se aclare, retira del fuego y enfría la base con agua fría.",
    ],
  },
};

document.addEventListener("DOMContentLoaded", async () => {
  initBrewCalculator();
  try {
    const res = await fetch("/api/productos/destacados");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const destacados = await res.json();
    renderProductos(destacados, "destacadosGrid");
  } catch (e) {
    console.error("Error cargando destacados:", e);
  }
});

function initBrewCalculator() {
  const tabs = document.querySelectorAll(".brew-tab");
  const cupBtns = document.querySelectorAll(".cup-btn");
  if (!tabs.length) return;

  let activeMethod = "v60";
  let activeCups = 2;

  function renderRecipe() {
    const m = BREW_METHODS[activeMethod];
    if (!m) return;

    const grams = Math.round(m.coffeePerCup * activeCups);
    const water = Math.round(grams * m.ratio);

    document.getElementById("brewKicker").textContent = m.kicker;
    document.getElementById("brewTitle").textContent = m.title;
    document.getElementById("brewDesc").textContent = m.desc;
    document.getElementById("brewDose").textContent = `${grams}g / ${water}ml`;
    document.getElementById("brewGrind").textContent = m.grind;
    document.getElementById("brewTemp").textContent = m.temp;
    document.getElementById("brewTime").textContent = m.time;

    const stepsEl = document.getElementById("brewStepsList");
    if (stepsEl) {
      stepsEl.innerHTML = m.steps
        .map((s, i) => `<li><span class="step-badge">${i + 1}</span><span>${s}</span></li>`)
        .join("");
    }
  }

  tabs.forEach(tab => {
    tab.addEventListener("click", () => {
      tabs.forEach(t => t.classList.remove("active"));
      tab.classList.add("active");
      activeMethod = tab.dataset.method;
      renderRecipe();
    });
  });

  cupBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      cupBtns.forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      activeCups = Number(btn.dataset.cups) || 2;
      renderRecipe();
    });
  });

  renderRecipe();
}
