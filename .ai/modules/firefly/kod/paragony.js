// Receipt page of `paragony` (HOM-332): choices per item, live split, save, „Do Spliit”.
// HOM-1247: deposit lines default to „oddane” (out of the split), a correction, and the
// cash-or-bank choice when a cash receipt is linked to a bank transaction.
// HOM-1248: who paid; the server's suggestion is preselected, saving or sending confirms it.
// HOM-1234: amounts changed in Spliit since the last send: the difference and accept or overwrite.
// HOM-1283: the bank's amount and the receipt's differ: which one holds; above the server's limit
// nothing is chosen and „Do Spliit” refuses until the owner picks one.
// HOM-1284: while the bank's amount is missing: how long the page waits, and „Nie czekaj na bank”.
// HOM-2101: „To osobne zakupy” ends the warning about one possible duplicate.
// The data comes embedded as JSON (#dane); every amount shown in the summary is computed by
// the server (POST …/podglad), so the page and Spliit never disagree.
"use strict";
(function () {
  const dane = JSON.parse(document.getElementById("dane").textContent);
  const base = dane.prefix + "/" + dane.dokument + "/";
  const etykiety = { x: "oddane (poza podziałem)", w: "wspólne", j: "tylko ja", k: "tylko " + dane.partnerka };
  const wybory = {};
  const opcje = { korekta: { gr: dane.opcje.korekta, opis: dane.opcje.opis }, platnosc: dane.opcje.platnosc,
    payer: dane.opcje.payer || dane.suggestion.payer };
  const zl = (gr, currency) => {
    const z = gr < 0 ? "-" : "";
    gr = Math.abs(gr || 0);
    return z + Math.floor(gr / 100) + "," + String(gr % 100).padStart(2, "0") + " " + (!currency || currency === "PLN" ? "zł" : currency);
  };
  const el = (tag, tekst, klasa) => {
    const e = document.createElement(tag);
    if (tekst !== undefined) e.textContent = tekst;
    if (klasa) e.className = klasa;
    return e;
  };

  const tabela = document.getElementById("pozycje");
  const naglowek = el("tr");
  naglowek.append(el("th", "Pozycja"), el("th", "Kwota", "k"), el("th", "Dla kogo"));
  tabela.append(naglowek);
  for (const p of dane.pozycje) {
    const tr = el("tr");
    const nazwa = el("td", p.nazwa);
    if (p.ilosc && p.ilosc !== 1) nazwa.append(el("span", " × " + p.ilosc, "m"));
    if (p.kategoria) nazwa.append(el("br"), el("small", p.kategoria, "m"));
    tr.append(nazwa, el("td", zl(p.kwota), "k"));
    const td = el("td");
    if (p.rabat) {
      td.append(el("span", "rabat na cały paragon, dzielony proporcjonalnie", "m"));
    } else {
      wybory[p.nr] = p.wybor;
      const grupa = el("span", undefined, "w");
      if (p.kaucja) td.append(el("small", "kaucja: oddane albo zatrzymane (wtedy dla kogo)", "m"), el("br"));
      for (const kod of p.kaucja ? ["x", "w", "j", "k"] : ["w", "j", "k"]) {
        const label = el("label");
        const input = el("input");
        input.type = "radio";
        input.name = "p" + p.nr;
        input.value = kod;
        input.checked = p.wybor === kod;
        input.addEventListener("change", () => {
          wybory[p.nr] = kod;
          wyslij("podglad");
        });
        label.append(input, el("span", etykiety[kod]));
        grupa.append(label);
      }
      td.append(grupa);
    }
    tr.append(td);
    tabela.append(tr);
  }

  const zl2gr = (t) => {
    const m = /^\s*(-?)(\d{1,7})(?:[.,](\d{1,2}))?\s*$/.exec(t);
    return m ? (m[1] ? -1 : 1) * (Number(m[2]) * 100 + Number((m[3] || "0").padEnd(2, "0"))) : null;
  };
  const opcjeDiv = el("div");
  const kwotaKor = el("input");
  kwotaKor.size = 8;
  kwotaKor.placeholder = "0,00";
  if (opcje.korekta.gr) kwotaKor.value = zl(opcje.korekta.gr).replace(" zł", "");
  const opisKor = el("input");
  opisKor.maxLength = 200;
  opisKor.placeholder = "opis korekty";
  opisKor.value = opcje.korekta.opis || "";
  const zmianaKor = () => {
    const gr = kwotaKor.value.trim() ? zl2gr(kwotaKor.value) : 0;
    if (gr === null) return pokaz(null, "Korekta: kwota w złotych, np. -2,50.");
    opcje.korekta = { gr, opis: opisKor.value };
    wyslij("podglad");
  };
  kwotaKor.addEventListener("change", zmianaKor);
  opisKor.addEventListener("change", zmianaKor);
  const lKor = el("label", "Korekta (zł, ± do kwoty do rozliczenia): ");
  lKor.append(kwotaKor, " ", opisKor);
  const pKor = el("p");
  pKor.append(lKor);
  opcjeDiv.append(pKor);
  const payerText = el("p", "Kto zapłacił? ");
  const payerGroup = el("span", undefined, "w");
  for (const [code, name] of [["owner", "ja"], ["partner", dane.partnerka]]) {
    const label = el("label");
    const input = el("input");
    input.type = "radio";
    input.name = "payer";
    input.checked = opcje.payer === code;
    input.addEventListener("change", () => {
      opcje.payer = code;
      wyslij("podglad");
    });
    label.append(input, el("span", name));
    payerGroup.append(label);
  }
  payerText.append(payerGroup, el("br"),
    el("small", dane.suggestion.text, dane.suggestion.payer && !dane.suggestion.discrepancy ? "m" : "ost"));
  if (dane.suggestion.payer && !dane.opcje.payer)
    payerText.append(el("small", " Potwierdzasz, gdy zapisujesz albo wysyłasz.", "m"));
  opcjeDiv.append(payerText);
  if (dane.sprzecznosc) {
    const pPl = el("p", "Paragon: gotówka, a jest powiązana transakcja z konta. Co obowiązuje? ", "ost");
    const gr = el("span", undefined, "w");
    for (const [kod, napis] of [["gotowka", "gotówka (pomiń transakcję)"], ["konto", "płatność z konta"]]) {
      const label = el("label");
      const input = el("input");
      input.type = "radio";
      input.name = "platnosc";
      input.checked = opcje.platnosc === kod;
      input.addEventListener("change", () => {
        opcje.platnosc = kod;
        wyslij("podglad");      // cash drops the bank amount
      });
      label.append(input, el("span", napis));
      gr.append(label);
    }
    pPl.append(gr);
    opcjeDiv.append(pPl);
  }
  const waitingBox = el("p");
  const waitingText = el("span");
  const withoutBank = el("input");
  withoutBank.type = "checkbox";
  withoutBank.addEventListener("change", () => {
    opcje.withoutBank = withoutBank.checked;
    wyslij("podglad");
  });
  const withoutBankLabel = el("label");
  withoutBankLabel.append(withoutBank, " Nie czekaj na bank");
  waitingBox.append(waitingText, " ", withoutBankLabel);
  opcjeDiv.append(waitingBox);

  function showWaiting(w) {
    waitingBox.hidden = !w;
    if (!w) return;
    waitingBox.className = w.overdue && !w.decided ? "ost" : "";
    waitingText.textContent = w.text;
    withoutBank.checked = w.decided;
  }

  const amountBox = el("div");
  opcjeDiv.append(amountBox);
  tabela.after(opcjeDiv);

  let amountShown = "";
  function showAmount(a) {      // rebuilt only for other amounts, so a radio keeps the keyboard focus
    const key = a && a.bank !== null && a.bank !== a.receipt ? a.bank + "/" + a.receipt : "";
    if (key !== amountShown) {
      amountShown = key;
      amountBox.replaceChildren();
      if (key) {
        const question = el("p", "Kwota w Firefly i na paragonie się różni. Która obowiązuje? ");
        const group = el("span", undefined, "w");
        for (const [code, name] of [["bank", "z banku " + zl(a.bank, a.currency)], ["receipt", "z paragonu " + zl(a.receipt, a.currency)]]) {
          const label = el("label");
          const input = el("input");
          input.type = "radio";
          input.name = "amount";
          input.value = code;
          input.addEventListener("change", () => {
            opcje.amount = { choice: code, bank: a.bank, receipt: a.receipt };
            wyslij("podglad");
          });
          label.append(input, el("span", name));
          group.append(label);
        }
        question.append(group);
        amountBox.append(question);
      }
    }
    if (!key) return;
    amountBox.firstChild.className = a.open ? "ost" : "";
    for (const input of amountBox.querySelectorAll("input")) input.checked = !a.open && input.value === a.source;
  }

  const podsumowanie = document.getElementById("podsumowanie");
  const komunikat = document.getElementById("komunikat");
  const przyciski = [document.getElementById("zapisz"), document.getElementById("wyslij")];

  function pokaz(podz, blad) {
    podsumowanie.replaceChildren();
    if (blad) {
      podsumowanie.append(el("p", blad, "ost"));
      return;
    }
    showAmount(podz.amount);
    const s = podz.sumy;
    podsumowanie.append(
      el("p", "Wspólne " + zl(s.w) + " · tylko ja " + zl(s.j) + " · tylko " + dane.partnerka + " " + zl(s.k) +
        (podz.rabat ? " · rabaty i różnice " + zl(podz.rabat) : "") +
        (podz.kaucja ? " · kaucja poza podziałem " + zl(podz.kaucja) : "") +
        (podz.korekta ? " · korekta " + zl(podz.korekta) : "")),
      el("p", "Do rozliczenia " + zl(podz.kwota) + ": ja " + zl(podz.ja) + ", " + dane.partnerka + " " + zl(podz.partnerka) +
        (opcje.payer ? " · płaci " + (opcje.payer === "partner" ? dane.partnerka : "ja") : "") +
        (podz.amount.open ? " · do decyzji: wybierz kwotę z banku albo z paragonu" : "")));
  }

  function stanWyslania(w) {
    if (!w) return "";
    if (w.stan === "wyslano") return "W Spliit od " + (w.wyslano || "").replace("T", " ") + ": " + zl(w.kwota_gr) + ", " +
      dane.partnerka + " " + zl(w.partnerka_gr) + (w.firefly_tag ? ", tag w Firefly." : ".") +
      (w.kurs_zrodlo === "nbp-ready" ? " Wysłano po kursie NBP, a kwota z banku już jest: kliknij „Popraw w Spliit”." : "");
    return w.blad ? "Ostatnia próba: " + w.blad : "";
  }

  const changedBox = el("div");
  changedBox.setAttribute("role", "alert");
  komunikat.parentElement.after(changedBox);

  function askAboutChange(d, confirmed) {
    const list = el("ul");
    for (const line of d.changed) list.append(el("li", line));
    const accept = el("button", d.state ? "Przyjmij zmianę" : "Przyjmij usunięcie", "d");
    const overwrite = el("button", d.state ? "Nadpisz w Spliit" : "Dodaj ponownie");
    accept.addEventListener("click", () => wyslij("wyslij", confirmed, { decision: "accept", seen: d.state }));
    overwrite.addEventListener("click", () => wyslij("wyslij", confirmed, { decision: "overwrite", seen: d.state }));
    changedBox.append(el("p", d.blad, "ost"), list, accept, " ", overwrite);
    komunikat.textContent = "Nie wysłano, wybierz niżej.";
  }

  let licznik = 0;
  async function wyslij(co, confirmed, decision) {
    const moj = ++licznik;
    changedBox.replaceChildren();
    if (co !== "podglad") {
      przyciski.forEach((b) => (b.disabled = true));
      komunikat.textContent = co === "wyslij" ? "Wysyłam do Spliit…" : "Zapisuję…";
    }
    try {
      const r = await fetch(base + co, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Paragony": "1" },
        body: JSON.stringify({ wybory, korekta: opcje.korekta, payer: opcje.payer, amount: opcje.amount, without_bank: opcje.withoutBank, ...(dane.sprzecznosc ? { platnosc: opcje.platnosc } : {}), confirmed, ...decision }),
      });
      const d = await r.json().catch(() => ({ blad: "Zła odpowiedź serwera (" + r.status + ")." }));
      if (moj !== licznik && co === "podglad") return;
      if (r.status === 409 && d.confirm) {   // HOM-1232: flagged receipt, the owner decides
        if (window.confirm(d.blad + "\n\nWysłać do Spliit mimo to?")) return await wyslij(co, d.confirm, decision);
        komunikat.textContent = "Nie wysłano. " + d.blad;
        return;
      }
      if (r.status === 409 && d.changed) return askAboutChange(d, confirmed);
      if (!r.ok) {
        if (co === "podglad") pokaz(null, d.blad);
        else komunikat.textContent = d.blad || "Błąd " + r.status;
        return;
      }
      showWaiting(d.waiting);
      if (d.wynik === "przyjęto") {
        komunikat.textContent = d.kwota === null ? "Przyjęto usunięcie: paragon nie jest w Spliit." :
          "Przyjęto kwoty ze Spliit: " + zl(d.kwota) + ", " + dane.partnerka + " " + zl(d.partner_share) + ".";
        przyciski[1].textContent = d.kwota === null ? "Do Spliit" : "Popraw w Spliit";
        return;
      }
      pokaz(d.podzial);
      if (co === "zapisz") komunikat.textContent = "Zapisano.";
      if (co === "wyslij") {
        komunikat.textContent = (d.wynik === "utworzono" ? "Dodano do Spliit" : "Poprawiono w Spliit") +
          ": " + d.partnerka + " " + zl(d.podzial.partnerka) + "." +
          (d.firefly_tag ? " Tag w Firefly dodany." : d.podzial.partnerka > 0 && opcje.payer === "owner" ? " Tag w Firefly dojdzie, gdy paragon połączy się z transakcją." : "");
        przyciski[1].textContent = "Popraw w Spliit";
      }
    } catch (e) {
      komunikat.textContent = "Brak połączenia: " + e.message;
    } finally {
      if (co !== "podglad") przyciski.forEach((b) => (b.disabled = false));
    }
  }

  for (const button of document.querySelectorAll("button[data-other]")) {
    button.addEventListener("click", async () => {
      if (!window.confirm("Oznaczyć jako dwa osobne zakupy? Strona nie ostrzeże już o tej parze.")) return;
      const message = button.nextElementSibling;
      button.disabled = true;
      try {
        const r = await fetch(base + "separate", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-Paragony": "1" },
          body: JSON.stringify({ other: Number(button.dataset.other) }),
        });
        const d = await r.json().catch(() => ({}));
        if (r.ok) return button.closest(".duplicate").remove();   // no reload: unsaved choices stay
        message.textContent = d.blad || "Błąd " + r.status;
      } catch (e) {
        message.textContent = "Brak połączenia: " + e.message;
      }
      button.disabled = false;
    });
  }
  przyciski[0].addEventListener("click", () => wyslij("zapisz"));
  przyciski[1].addEventListener("click", () => wyslij("wyslij"));
  if (dane.wyslano && dane.wyslano.stan === "wyslano") przyciski[1].textContent = "Popraw w Spliit";
  komunikat.textContent = stanWyslania(dane.wyslano);
  showWaiting(dane.waiting);
  pokaz(dane.podzial, dane.blad);
})();
