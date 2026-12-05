const form = document.querySelector("#fetch");
const button = form.querySelector("button");
const buttonLabel = button.textContent;
const message = document.querySelector("#fetch-message");
let activeRequest = null;

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  activeRequest?.abort();
  const controller = new AbortController();
  activeRequest = controller;
  message.textContent = "";
  button.textContent = "Henter … Start på nytt";
  form.setAttribute("aria-busy", "true");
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
