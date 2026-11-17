// Panel „Dom” (HOM-245): meta dla aplikacji na ekranie początkowym iPhone'a (nazwa „Dom”,
// pełny ekran). Bez liczników, przełączników i wywołań API z przeglądarki: panel ma działać
// pod https://lab.home:3001 bez blokad mieszanej treści.
(function () {
  [
    ["apple-mobile-web-app-capable", "yes"],
    ["mobile-web-app-capable", "yes"],
    ["apple-mobile-web-app-status-bar-style", "black"],
    ["apple-mobile-web-app-title", "Dom"],
  ].forEach(([name, content]) => {
    if (document.querySelector('meta[name="' + name + '"]')) return;
    const m = document.createElement("meta");
    m.name = name;
    m.content = content;
    document.head.appendChild(m);
  });
})();
