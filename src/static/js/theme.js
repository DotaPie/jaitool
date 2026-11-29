// ---------------------------------------------------------------------------
// The colour theme, the corners and a still-open sidebar, set before the first paint: loaded without defer.
// Signed in or in the setup wizard, the server's choice wins and is remembered for the sign-in pages, which know no user.
// A page opened from the auto sidebar starts with it open, as the pointer that clicked is still on it.
// ---------------------------------------------------------------------------
(function () {
  var root = document.documentElement;

  // Private mode or disabled storage throws, and the attributes the server wrote then stand.
  try {
    ["theme", "corners"].forEach(function (key) {
      var attr = "data-" + key;
      if (root.hasAttribute("data-theme-server")) {
        localStorage.setItem(key, root.getAttribute(attr));
      } else if (localStorage.getItem(key)) {
        root.setAttribute(attr, localStorage.getItem(key));
      }
    });
  } catch (e) {}

  // The page stays hidden until app.css arrives, and the bare canvas behind it is white unless painted first.
  try {
    var bgKey = "bg:" + root.getAttribute("data-theme");
    var bg = localStorage.getItem(bgKey);
    if (bg) { root.style.backgroundColor = bg; }
    document.addEventListener("DOMContentLoaded", function () {
      try { localStorage.setItem(bgKey, getComputedStyle(document.body).backgroundColor); } catch (e) {}
    });
  } catch (e) {}

  // Read once: Back, F5 or a later visit to the same page must not find it.
  try {
    if (sessionStorage.getItem("jaitool:side-open") === location.pathname) {
      root.setAttribute("data-side-open", "");
    }
    sessionStorage.removeItem("jaitool:side-open");
  } catch (e) {}
})();
