"use strict";
// De gedeelde pagina: zoeken en wisselen tussen tegels en lijst, zonder iets naar de server te sturen.
const search = document.getElementById("sharedq");
const plain = text => text.normalize("NFD").toLowerCase().replace(/[^a-z0-9]/g, "");
if (search) search.oninput = () => {
  const words = search.value.split(/\s+/).map(plain).filter(Boolean);
  for (const card of document.querySelectorAll(".sharedpage .card")) {
    const text = plain(card.textContent);
    card.hidden = !words.every(w => text.includes(w));
  }
};

// Tegels of lijst; de keuze van de bezoeker blijft op zijn eigen toestel bewaard.
const toggle = document.getElementById("sharedview");
let asList = false;
try { asList = localStorage.getItem("sharedview") === "list"; } catch {}
function showView() {
  for (const box of document.querySelectorAll(".sharedpage .grid, .sharedpage .list")) {
    box.classList.toggle("list", asList);
    box.classList.toggle("grid", !asList);
  }
  toggle.textContent = asList ? toggle.dataset.grid : toggle.dataset.list;
}
if (toggle) {
  toggle.onclick = () => {
    asList = !asList;
    try { localStorage.setItem("sharedview", asList ? "list" : "grid"); } catch {}
    showView();
  };
  showView();
}
