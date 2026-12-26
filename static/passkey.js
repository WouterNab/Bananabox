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
      if (!r.ok) throw new Error(reply.error || "Er ging iets mis.");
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
    .find(name => navigator.userAgent.includes(name)) || "Toestel";

  const show = run(async () => {
    const keys = await api("/api/passkeys");
    list.replaceChildren(...keys.map(key => {
      const item = el("li");
      const used = key.last_used ? `laatst gebruikt ${day(key.last_used)}` : "nog niet gebruikt";
      const remove = el("button", "danger", "Verwijderen");
      remove.type = "button";
      remove.onclick = run(async () => {
        if (!confirm(`Passkey '${key.name}' verwijderen? Met dit toestel kun je dan niet meer zo inloggen.`)) return;
        await api("/api/passkeys/" + encodeURIComponent(key.id), "DELETE");
        await show();
      });
      item.append(el("span", null, `${key.name} · toegevoegd ${day(key.created)}, ${used}`), remove);
      return item;
    }));
  });
  document.querySelector("#menu").addEventListener("click", show);
  if (!supported) {
    form.hidden = true;
    document.querySelector("#passkeynote").textContent = "Deze browser ondersteunt geen passkeys.";
  }

  form.onsubmit = run(async e => {
    e.preventDefault();
    const password = form.password?.value || "";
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
      if (error.name === "InvalidStateError") throw new Error("Dit toestel heeft al een passkey.");
      throw error;
    }
    const r = key.response;
    await api("/api/passkeys", "POST", {id: key.id, name: device(), algorithm: r.getPublicKeyAlgorithm(),
      publicKey: text(r.getPublicKey()), clientDataJSON: text(r.clientDataJSON),
      authenticatorData: text(r.getAuthenticatorData())});
    form.reset();
    toast("Passkey toegevoegd");
    await show();
  });
})();
