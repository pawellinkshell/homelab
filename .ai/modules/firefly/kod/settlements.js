// Settlements page of `paragony` (HOM-2099): record money given back, take over a state from Spliit,
// download the statement. The server asks first (409 with the balance before and after); the id of the
// new settlement comes with the page, so sending the same form again never makes a second one.
"use strict";
(function () {
  const data = JSON.parse(document.getElementById("dane").textContent);
  const message = document.getElementById("komunikat");
  const buttons = [...document.querySelectorAll("button")];

  const toGrosze = (text) => {
    const m = /^(\d{1,7})(?:[.,](\d{1,2}))?$/.exec(text.replace(/\s/g, "").replace(/zł$/, ""));
    return m ? Number(m[1]) * 100 + Number((m[2] || "0").padEnd(2, "0")) : null;
  };

  // The answer of the server, or null after a refusal that is already shown.
  async function post(action, body, progress) {
    buttons.forEach((b) => (b.disabled = true));
    message.textContent = progress;
    try {
      const r = await fetch(data.prefix + "/rozliczenia/" + action, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Paragony": "1" },
        body: JSON.stringify(body),
      });
      const d = await r.json().catch(() => ({ blad: "Zła odpowiedź serwera (" + r.status + ")." }));
      if (r.status === 409 && d.confirm) {
        if (window.confirm(d.confirm.join("\n") + "\n\nZapisać i wysłać do Spliit?"))
          return await post(action, { ...body, confirmed: d.confirm }, progress);
        message.textContent = "Nie zapisano.";
        return null;
      }
      if (r.ok) return d;
      message.textContent = d.blad || "Błąd " + r.status;
    } catch (e) {
      message.textContent = "Brak połączenia: " + e.message + ". Możesz kliknąć jeszcze raz: druga wpłata nie powstanie.";
    } finally {
      buttons.forEach((b) => (b.disabled = false));
    }
    return null;
  }

  const form = document.getElementById("wplata");
  if (form) form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const fields = new FormData(form), amount = toGrosze(fields.get("amount"));
    if (!amount) {
      message.textContent = "Podaj kwotę w złotych, np. 40,00.";
      return;
    }
    const body = { id: data.id, day: fields.get("day"), amount, method: fields.get("method"), payer: fields.get("payer") };
    if (await post("zapisz", body, "Zapisuję…")) window.location.reload();
  });

  for (const b of document.querySelectorAll("button[data-id]")) b.addEventListener("click", async () => {
    if (await post("przyjmij", { id: b.dataset.id, seen: data.seen[b.dataset.id] }, "Przyjmuję stan ze Spliit…"))
      window.location.reload();
  });

  document.getElementById("zestawienie").addEventListener("click", async () => {
    const d = await post("zestawienie", {}, "Tworzę zestawienie…");
    if (!d) return;
    const url = URL.createObjectURL(new Blob([d.html], { type: "text/html" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = d.name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    message.textContent = "Zestawienie gotowe. Skrót końcowy: " + d.hash;
  });

  // A page brought back by „wstecz” has the id of a settlement already sent.
  window.addEventListener("pageshow", (event) => { if (event.persisted) window.location.reload(); });
})();
