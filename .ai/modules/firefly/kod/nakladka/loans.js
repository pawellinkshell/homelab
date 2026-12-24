// Page /homelab/loans/ (HOM-1993): shows data.json written by loans_page.py. Read-only.
(async function () {
  const STALE = 3 * 3600;   // s, the data is written every 30 min
  const status = document.getElementById("status");

  function el(tag, text, cls) {
    const e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  function link(text, href) {
    if (!href) return el("span", text);
    const a = el("a", text);
    a.href = href;
    return a;
  }

  function pairs(rows) {
    const dl = el("dl");
    rows.forEach(([label, value, cls]) => {
      const dd = el("dd", null, cls);
      dd.append(value);
      dl.append(el("dt", label), dd);
    });
    return dl;
  }

  function fold(title, body) {
    const d = el("details");
    d.append(el("summary", title), body);
    return d;
  }

  function schedule(plan) {
    const box = el("div", null, "plan"), table = el("table"), head = el("tr");
    let current = null;
    ["Nr", "Termin", "Kwota", "Status"].forEach((h) => head.append(el("th", h)));
    table.append(head);
    plan.forEach((x) => {
      const tr = el("tr"), state = el("td");
      tr.dataset.status = x.status;
      state.append(link(x.label, x.links[0]));
      x.links.slice(1).forEach((u, i) => state.append(" ", link("+" + (i + 2), u)));
      if (x.split) state.append(el("div", x.split, "soft"));
      tr.append(el("td", x.nr), el("td", x.date), el("td", x.amount), state);
      table.append(tr);
      if (!current && x.status !== "paid") current = tr;
    });
    box.append(table);
    const paid = plan.filter((x) => x.status === "paid").length;
    const d = fold("Harmonogram rat · " + paid + " z " + plan.length + " opłacone", box);
    d.addEventListener("toggle", () => {
      if (d.open && current) box.scrollTop = current.offsetTop - table.offsetTop - 3 * current.offsetHeight;
    });
    return d;
  }

  function card(loan) {
    const box = el("article"), title = el("h2");
    title.append(link((loan.bank ? loan.bank + " – " : "") + loan.name, loan.link));
    const docs = el("span", loan.documents.length ? null : "⚠️ brak umowy w Paperless");
    loan.documents.forEach((x) => { const row = el("div"); row.append(link(x.title, x.link)); docs.append(row); });
    const last = el("span", loan.statement ? null : "brak w Paperless");
    if (loan.statement) {
      last.append(link(loan.statement.date + " · " + loan.statement.title, loan.statement.link));
      if (loan.statement.balance) last.append(el("div", loan.statement.balance, "soft"));
    }
    box.append(title, el("div", loan.number, "soft"), pairs([
      ["Do spłaty", loan.debt], ["Pozostało", loan.left], ["Rata", loan.rate],
      ["Następna rata", loan.due, loan.late ? "bad" : ""], ["Spłacono", loan.paid],
      ["Umowa", docs], ["Ostatni wyciąg", last]]));
    if (loan.facts.length) box.append(fold("Szczegóły umowy", pairs(loan.facts.map((f) => [f.label, link(f.value, f.link)]))));
    if (loan.plan.length) box.append(schedule(loan.plan));
    return box;
  }

  try {
    const r = await fetch("page/data.json", { cache: "no-store" });
    if (r.redirected) { location.href = "/login"; return; }   // the session ended meanwhile
    if (!r.ok) throw new Error(r.status);
    const data = await r.json(), warnings = data.warnings.slice();
    const read = new Date(data.ts * 1000).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });
    if (Date.now() / 1000 - data.ts > STALE) warnings.unshift(data.ts ? "Dane są stare" : "Brak danych z Firefly");
    status.textContent = "Razem do spłaty " + data.total + " · raty ok. " + data.monthly + " miesięcznie"
      + (data.ts ? " · dane z " + read : "");
    warnings.forEach((w) => status.append(el("div", "⚠️ " + w, "bad")));
    document.getElementById("loans").append(...data.loans.map(card));
  } catch (e) {
    status.textContent = "Nie udało się wczytać danych. Odśwież stronę za chwilę.";
    status.className = "bad";
  }
})();
