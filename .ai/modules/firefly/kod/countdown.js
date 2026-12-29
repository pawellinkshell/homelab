// Receipts list of `paragony` (HOM-2102): counts down to the next pass of the receipt step.
// The server gives the seconds left, so a wrong clock on the phone does not matter.
"use strict";
(function () {
  const out = document.getElementById("countdown");
  if (!out) return;                      // no countdown on the page: the pass is running or late
  const seconds = Number(out.dataset.seconds);
  const start = Date.now();              // not a tick counter: timers stop while the phone sleeps
  const timer = setInterval(show, 1000);
  function show() {
    const left = seconds - (Date.now() - start) / 1000;
    if (left <= 0) {
      clearInterval(timer);
      out.textContent = "właśnie trwa albo zaraz się zacznie; odśwież stronę, aby zobaczyć nowe paragony";
    } else {
      out.textContent = left < 60 ? "za mniej niż minutę" : "za około " + Math.ceil(left / 60) + " min";
    }
  }
})();
