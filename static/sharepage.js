"use strict";
// Zoeken op de gedeelde pagina: op titel en platform, zonder iets naar de server te sturen.
const search = document.getElementById("sharedq");
const plain = text => text.normalize("NFD").toLowerCase().replace(/[^a-z0-9]/g, "");
if (search) search.oninput = () => {
  const words = search.value.split(/\s+/).map(plain).filter(Boolean);
  for (const card of document.querySelectorAll(".sharedpage .card")) {
    const text = plain(card.textContent);
    card.hidden = !words.every(w => text.includes(w));
  }
};
