// Firefly III overlay (HOM-225), served by nginx in `nakladka` and added to every Firefly page.
// - transaction lists: column „Dokument” right after the description, with a link to the Paperless document,
// - transaction page: a visible box „Dokument w Paperless” above the details.
// Data: /homelab/dokumenty.json (transaction id -> Paperless document id, written by dokumenty.py).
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
            var id = groupId(row);
            if (id && map[id]) {
              cell.appendChild(docLink(base, map[id], ""));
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
    if (!map[id] || document.getElementById("hl-dokument")) {
      return;
    }
    var box = document.createElement("div");
    box.id = "hl-dokument";
    box.className = "alert alert-info d-flex align-items-center gap-2 mb-2";
    var text = document.createElement("span");
    text.textContent = "Do tej transakcji jest dokument w Paperless.";
    var btn = docLink(base, map[id], "Dokument w Paperless");
    btn.className = "btn btn-sm btn-primary ms-auto";
    box.appendChild(document.createElement("span")).className = "bi bi-file-earmark-text";
    box.appendChild(text);
    box.appendChild(btn);
    var anchor = document.querySelector("[x-data='show']");
    if (anchor && anchor.parentNode) {
      anchor.parentNode.insertBefore(box, anchor);
    }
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
