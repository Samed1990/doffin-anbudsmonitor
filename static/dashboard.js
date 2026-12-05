const form = document.querySelector("#fetch");
const button = form.querySelector("button");
const buttonLabel = button.textContent;
form.addEventListener("submit", () => {
  button.disabled = true;
  button.textContent = "Henter fra Doffin …";
  form.setAttribute("aria-busy", "true");
});
window.addEventListener("pageshow", () => {
  button.disabled = false;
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
