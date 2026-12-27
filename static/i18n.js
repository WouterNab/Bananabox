"use strict";
// De Nederlandse tekst is de sleutel; de pagina levert de vertaling mee als die nodig is.
const I18N = JSON.parse(document.querySelector("#i18n")?.textContent || "{}");
const LOCALE = document.documentElement.lang === "en" ? "en-GB" : "nl-NL";
const _t = (key, ...args) => (I18N[key] ?? key).replace(/\{(\d+)\}/g, (match, i) => i in args ? args[i] : match);
