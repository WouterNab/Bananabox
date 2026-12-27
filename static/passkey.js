"use strict";
// Passkeys: op het inlogscherm inloggen, in de instellingen toevoegen en verwijderen.
(() => {
  const supported = !!window.PublicKeyCredential;
  const bytes = text => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
  const text = buffer => btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  // Annuleren of te lang wachten is geen foutmelding waard.
  const cancelled = e => e.name === "NotAllowedError" || e.name === "AbortError";

  const login = document.querySelector("#passkeylogin");
  if (login && supported) {
    const form = login.closest("form");
    const post = async (url, data) => {
      const r = await fetch(url, {method: "POST", body: JSON.stringify(data),
        headers: {"Content-Type": "application/json", "X-CSRF-Token": form.csrf.value}});
      const reply = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(reply.error || _t("Er ging iets mis."));
      return reply;
    };
    login.hidden = false;
    login.onclick = async () => {
      const error = document.querySelector("#passkeyerror");
      error.hidden = true;
      try {
        const o = await post("/passkey/options", {});
        const key = await navigator.credentials.get({publicKey: {
          challenge: bytes(o.challenge), rpId: o.rpId, userVerification: "required"}});
        const r = key.response;
        await post("/passkey/login", {id: key.id, clientDataJSON: text(r.clientDataJSON),
          authenticatorData: text(r.authenticatorData), signature: text(r.signature)});
        try { sessionStorage.setItem("passkey-used", "1"); } catch { /* niet erg */ }
        location.href = "/";
      } catch (e) {
        if (cancelled(e)) return;
        error.textContent = e.message;
        error.hidden = false;
      }
    };
  }

  const form = document.querySelector("#passkeyform");
  if (!form) return;
  const list = document.querySelector("#passkeys");
  const device = () => ["iPhone", "iPad", "Android", "Windows", "Mac", "Linux"]
    .find(name => navigator.userAgent.includes(name)) || _t("Toestel");

  const show = run(async () => {
    const keys = await api("/api/passkeys");
    list.replaceChildren(...keys.map(key => {
      const item = el("li");
      const used = key.last_used ? _t("laatst gebruikt {0}", day(key.last_used)) : _t("nog niet gebruikt");
      const remove = el("button", "danger", _t("Verwijderen"));
      remove.type = "button";
      remove.onclick = run(async () => {
        if (!confirm(_t("Passkey '{0}' verwijderen? Met dit toestel kun je dan niet meer zo inloggen.", key.name))) return;
        await api("/api/passkeys/" + encodeURIComponent(key.id), "DELETE");
        await show();
      });
      item.append(el("span", null, _t("{0} · toegevoegd {1}, {2}", key.name, day(key.created), used)), remove);
      return item;
    }));
  });
  document.querySelector("#menu").addEventListener("click", show);
  if (!supported) {
    form.hidden = true;
    document.querySelector("#passkeynote").textContent = _t("Deze browser ondersteunt geen passkeys.");
  }

  // Op dit toestel niet meer aanbieden (per account).
  const seen = "passkey-offer:" + document.body.dataset.user;
  const remember = () => { try { localStorage.setItem(seen, "1"); } catch { /* niet erg */ } };
  const offer = document.querySelector("#passkeyoffer");
  const done = () => { remember(); if (offer) offer.hidden = true; };

  async function add(password) {
    const o = await api("/api/passkeys/options", "POST", {password});
    let key;
    try {
      key = await navigator.credentials.create({publicKey: {
        challenge: bytes(o.challenge), rp: o.rp,
        user: {...o.user, id: bytes(o.user.id)},
        pubKeyCredParams: [{type: "public-key", alg: -7}, {type: "public-key", alg: -257}],
        excludeCredentials: o.exclude.map(id => ({type: "public-key", id: bytes(id)})),
        authenticatorSelection: {residentKey: "required", requireResidentKey: true, userVerification: "required"},
        attestation: "none"}});
    } catch (error) {
      if (cancelled(error)) return;
      if (error.name !== "InvalidStateError") throw error;
      done();
      throw new Error(_t("Dit toestel heeft al een passkey."));
    }
    const r = key.response;
    await api("/api/passkeys", "POST", {id: key.id, name: device(), algorithm: r.getPublicKeyAlgorithm(),
      publicKey: text(r.getPublicKey()), clientDataJSON: text(r.clientDataJSON),
      authenticatorData: text(r.getAuthenticatorData())});
    done();
    form.reset();
    toast(_t("Passkey toegevoegd"));
    await show();
  }

  form.onsubmit = run(async e => {
    e.preventDefault();
    await add(form.password?.value || "");
  });

  // Vlak na het inloggen: aanbieden aan wie dat op dit toestel kan.
  if (!offer || !supported) return;
  try {
    if (sessionStorage.getItem("passkey-used")) { sessionStorage.removeItem("passkey-used"); remember(); }
    if (localStorage.getItem(seen)) return;
  } catch { return; }  // zonder opslag zou de vraag steeds terugkomen
  offer.querySelector("#passkeyyes").onclick = run(() => add(""));
  offer.querySelector("#passkeyno").onclick = done;
  PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable?.()
    .then(possible => { offer.hidden = !possible; })
    .catch(() => {});
})();
