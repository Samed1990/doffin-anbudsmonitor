const form = document.querySelector("#fetch");
const button = form.querySelector("button");
const buttonLabel = button.textContent;
const message = document.querySelector("#fetch-message");
let activeRequest = null;
let poller = null;

function stopStatus() {
  clearInterval(poller);
  poller = null;
}

function showStatus(status) {
  if (!status.text) return;
  const waiting = status.waiting ? ` Doffin begrenser antall kall. Venter ${status.waiting} s …` : "";
  message.textContent = status.text + waiting;
}

function pollStatus(controller) {
  stopStatus();
  const tick = async () => {
    try {
      const response = await fetch(form.dataset.status, {headers: {Accept: "application/json"}});
      const status = await response.json();
      if (activeRequest === controller) showStatus(status);
    } catch (error) {
      // Neste forsøk viser statusen igjen. Selve hentingen påvirkes ikke.
    }
  };
  poller = setInterval(tick, 1500);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  activeRequest?.abort();
  const controller = new AbortController();
  activeRequest = controller;
  message.textContent = "Starter henting …";
  button.textContent = "Henter … Start på nytt";
  form.setAttribute("aria-busy", "true");
  pollStatus(controller);
  try {
    const response = await fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: {Accept: "application/json"},
      signal: controller.signal
    });
    if (response.status === 403) throw new Error("Last inn siden på nytt for å starte hentingen.");
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    if (activeRequest === controller) window.location.assign(result.url);
  } catch (error) {
    if (activeRequest === controller) {
      message.textContent = error.message && error.name === "Error" ? error.message : "Hentingen mislyktes. Prøv igjen.";
    }
  } finally {
    if (activeRequest === controller) {
      activeRequest = null;
      stopStatus();
      button.textContent = buttonLabel;
      form.removeAttribute("aria-busy");
    }
  }
});
window.addEventListener("pageshow", () => {
  button.textContent = buttonLabel;
  form.removeAttribute("aria-busy");
});

function openDetails(hash) {
  const details = document.getElementById(hash.slice(1));
  if (details instanceof HTMLDetailsElement) details.open = true;
}

document.addEventListener("click", (event) => {
  const link = event.target.closest('a[href^="#n-"]');
  if (link) openDetails(link.hash);
});
window.addEventListener("hashchange", () => openDetails(location.hash));
openDetails(location.hash);

// Kun fullførte rapporter fra dagens dato i Oslo har data-report.
// Doffin-ID-er lagres i nettleseren slik at en omstart på Render ikke nullstiller dagen.
function markNewNotices(panel) {
  const {report, day, generated} = panel.dataset;
  const storageKey = "doffin.dailyNotices";
  const badges = panel.querySelectorAll("[data-notice]");
  let previous;
  try {
    previous = JSON.parse(localStorage.getItem(storageKey));
  } catch {
    // Rapporten skal fungere også med sperret eller ugyldig nettleserlagring.
  }
  const sameDay = previous?.day === day;
  if (sameDay && Date.parse(previous.generated) > Date.parse(generated)) return;
  const seen = new Set(sameDay ? previous.seen : []);
  const added = new Set(sameDay && previous.report === report ? previous.added : []);
  for (const badge of badges) {
    const id = badge.dataset.notice;
    if (sameDay && !seen.has(id)) added.add(id);
    seen.add(id);
    badge.hidden = !added.has(id);
  }
  if (added.size) {
    const label = added.size === 1 ? "1 nytt treff" : `${added.size} nye treff`;
    panel.querySelector("#new-count").textContent = ` · ${label} siden forrige henting`;
  }
  try {
    localStorage.setItem(storageKey, JSON.stringify({day, report, generated, seen: [...seen], added: [...added]}));
  } catch {
    // Ingen lokal historikk tilgjengelig for neste henting.
  }
}

const currentReport = document.querySelector("[data-report]");
if (currentReport) markNewNotices(currentReport);
