// Firefly III overlay (HOM-225), served by nginx in `nakladka` and added to every Firefly page.
// - transaction lists: column „Dokument” right after the description, with a link to the Paperless document,
// - transaction page: a visible box above the details with every document of the transaction
//   (HOM-237: mail, PDF, scan; oldest first), or a hint how to add one.
// Data: /homelab/dokumenty.json (transaction id -> [{id, data, tytul, rodzaj}], written by dokumenty.py;
// a bare document id from the HOM-225 format is accepted too).
// It only adds elements; if a Firefly update changes the page, the script finds nothing and does nothing.
(function () {
  "use strict";
  var SHOW = /\/transactions\/show\/(\d+)(?:[/?#]|$)/;

  function transactionTables() {
    return Array.prototype.filter.call(document.querySelectorAll("table"), function (t) {
      return t.querySelector("tr[data-id] a[href*='/transactions/show/']");
    });
  }

  // Transaction group id from the row's own link (the map is keyed by group id).
  function groupId(row) {
    var a = row.querySelector("a[href*='/transactions/show/']");
    var m = a && SHOW.exec(new URL(a.getAttribute("href"), location.href).pathname);
    return m ? m[1] : null;
  }

  // Documents of one transaction as a list (both map formats).
  function docsOf(map, id) {
    var v = map[id];
    if (!v) {
      return [];
    }
    return (Array.isArray(v) ? v : [{ id: v }]).filter(function (d) { return d && Number(d.id) > 0; });
  }

  function countLabel(n) {
    if (n === 1) {
      return "1 dokument";
    }
    var last = n % 10, tens = n % 100;
    return n + (last >= 2 && last <= 4 && (tens < 12 || tens > 14) ? " dokumenty" : " dokumentów");
  }

  function docLink(base, docId, label) {
    var a = document.createElement("a");
    a.href = base + "/documents/" + Number(docId) + "/details";
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.title = "Dokument w Paperless";
    var icon = document.createElement("span");
    icon.className = "bi bi-file-earmark-text";
    a.appendChild(icon);
    if (label) {
      a.appendChild(document.createTextNode(" " + label));
    }
    return a;
  }

  // New column after column 1 (description). A cell spanning that column (pagination, group title)
  // gets one more column; a single cell gets a new cell after it.
  function addColumn(table, map, base) {
    if (table.getAttribute("data-hl-dokument")) {
      return;
    }
    table.setAttribute("data-hl-dokument", "1");
    Array.prototype.forEach.call(table.rows, function (row) {
      var col = 0;
      var cells = Array.prototype.slice.call(row.cells);
      for (var i = 0; i < cells.length; i++) {
        var span = cells[i].colSpan || 1;
        if (col <= 1 && col + span > 1) {
          if (span > 1) {
            cells[i].colSpan = span + 1;
            return;
          }
          var cell = document.createElement(cells[i].tagName === "TH" ? "th" : "td");
          cell.className = (cells[i].className || "").replace(/\bd-xs-none\b/, "") + " text-center";
          if (cells[i].tagName === "TH") {
            var f = document.createElement("a");
            f.href = "/search?search=" + encodeURIComponent("tag_is:paperless");
            f.title = "Transakcje z dokumentem w Paperless";
            f.textContent = "Dokument";
            cell.appendChild(f);
          } else if (row.getAttribute("data-id")) {
            var docs = docsOf(map, groupId(row));
            if (docs.length) {
              var link = docLink(base, docs[0].id, docs.length > 1 ? String(docs.length) : "");
              if (docs.length > 1) {
                link.title = countLabel(docs.length) + " w Paperless (otwiera najstarszy; wszystkie na stronie transakcji)";
              }
              cell.appendChild(link);
            }
          }
          cells[i].parentNode.insertBefore(cell, cells[i].nextSibling);
          return;
        }
        col += span;
      }
    });
  }

  function addBox(id, map, base) {
    if (document.getElementById("hl-dokument")) {
      return;
    }
    var anchor = document.querySelector("[x-data='show']");
    if (!anchor || !anchor.parentNode) {
      return;
    }
    var docs = docsOf(map, id);
    var box = document.createElement("div");
    box.id = "hl-dokument";
    var hint = document.createElement("small");
    hint.className = "d-block text-muted mt-1";
    if (!docs.length) {
      box.className = "small text-muted mb-2";
      box.textContent = "Brak dokumentu w Paperless. Aby dodać paragon, skan albo mail: w Paperlessie wklej adres tej strony w pole „Firefly” dokumentu.";
      anchor.parentNode.insertBefore(box, anchor);
      return;
    }
    box.className = "alert alert-info mb-2";
    var head = document.createElement("div");
    head.className = "d-flex align-items-center gap-2";
    head.appendChild(document.createElement("span")).className = "bi bi-file-earmark-text";
    var text = document.createElement("span");
    head.appendChild(text);
    box.appendChild(head);
    if (docs.length === 1) {
      text.textContent = "Do tej transakcji jest dokument w Paperless.";
      var btn = docLink(base, docs[0].id, "Dokument w Paperless");
      btn.className = "btn btn-sm btn-primary ms-auto";
      head.appendChild(btn);
    } else {
      text.textContent = "Do tej transakcji jest " + countLabel(docs.length) + " w Paperless (od najstarszego):";
      var list = document.createElement("ol");
      list.className = "mb-0 mt-2";
      docs.forEach(function (d) {
        var item = document.createElement("li");
        var parts = [d.data, d.rodzaj, d.tytul].filter(function (x) { return x; });
        var a = docLink(base, d.id, parts.length ? parts.join(" · ") : "dokument " + Number(d.id));
        a.removeChild(a.firstChild);  // no icon inside the list
        item.appendChild(a);
        list.appendChild(item);
      });
      box.appendChild(list);
    }
    hint.textContent = "Kolejny dokument (skan, mail, PDF): w Paperlessie wklej adres tej strony w pole „Firefly” dokumentu; pojawi się tu w ciągu 30 min.";
    box.appendChild(hint);
    anchor.parentNode.insertBefore(box, anchor);
  }

  function start() {
    var show = SHOW.exec(location.pathname);
    var tables = transactionTables();
    if (!show && !tables.length) {
      return;
    }
    fetch("/homelab/dokumenty.json", { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.transakcje) {
          return;
        }
        var tailnet = /\.ts\.net$/.test(location.hostname);
        var base = (tailnet && data.paperless_tailscale) || data.paperless;
        tables.forEach(function (t) { addColumn(t, data.transakcje, base); });
        if (show) {
          addBox(show[1], data.transakcje, base);
        }
      })
      .catch(function () { /* no data: the page stays as Firefly made it */ });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
