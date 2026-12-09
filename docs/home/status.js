// Shows wherever the page marks it whether demo.jaitool.com answers: on load, then at most every 30 s while visible.
// Cloudflare adds the header that lets this page read /health/, and rate-limits it to 4 requests per 10 s per address.
(function () {
  const statuses = document.querySelectorAll("[data-demo-status]");
  if (!statuses.length) return;
  const HEALTH = "https://demo.jaitool.com/health/";
  const EVERY = 30000;
  const TIMEOUT = 8000;
  let last = 0;

  function show(up) {
    for (const status of statuses) {
      status.dataset.state = up ? "up" : "down";
      status.querySelector(".status-text").textContent = up ? "Running" : "Down";
    }
  }

  async function check() {
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), TIMEOUT);
    try {
      const response = await fetch(HEALTH, { cache: "no-store", signal: abort.signal });
      show(response.ok && (await response.text()).trim() === "ok");
    } catch (error) {
      show(false);
    } finally {
      clearTimeout(timer);
    }
  }

  // Never more often than EVERY, however often the tab is switched back to, or the rate limit would read as Down.
  function due() {
    if (document.hidden || Date.now() - last < EVERY) return;
    last = Date.now();
    check();
  }

  for (const status of statuses) status.hidden = false;
  due();
  setInterval(due, 5000);
  document.addEventListener("visibilitychange", due);
})();
