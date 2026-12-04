const form = document.querySelector("#fetch");
form.addEventListener("submit", () => {
  const button = form.querySelector("button");
  button.disabled = true;
  button.textContent = "Henter fra Doffin …";
  form.setAttribute("aria-busy", "true");
});
window.addEventListener("pageshow", () => {
  const button = form.querySelector("button");
  button.disabled = false;
  button.textContent = "↓   Hent dagens anbud";
  form.removeAttribute("aria-busy");
});
