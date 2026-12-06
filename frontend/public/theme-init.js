/* Applies the saved colour theme before the first paint (no flash). Loaded synchronously in <head>.
   Same key and values as src/shared/theme.ts; anything else (e.g. the retired "crisp") falls back to Paper. */
(function () {
  try {
    var t = window.localStorage.getItem("sp-theme");
    if (t === "paper" || t === "slate") document.documentElement.setAttribute("data-theme", t);
  } catch (e) {
    /* storage blocked: stay on Paper */
  }
})();
