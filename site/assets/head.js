/* Runs before the first paint: the saved theme, and the visitor's language on the first visit. */
(function () {
  var root = document.documentElement, saved = {};
  root.classList.add("js");
  try { saved = { theme: localStorage.getItem("theme"), lang: localStorage.getItem("lang") }; } catch (e) { /* private mode */ }
  if (saved.theme) root.dataset.theme = saved.theme;
  var wanted = saved.lang || (/^pt\b/i.test(navigator.language || "") ? "pt" : "en");
  if (root.lang === "en" && wanted === "pt") location.replace("pt/" + location.hash);
})();
