(() => {
  const darkScheme = window.matchMedia("(prefers-color-scheme: dark)");
  const applyTheme = () => {
    let chosen = null;
    try {
      chosen = JSON.parse(localStorage.getItem("kasblik:theme"));
    } catch {}
    const theme = chosen === "light" || chosen === "dark" ? chosen : darkScheme.matches ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    document.dispatchEvent(new Event("kasblik-theme-applied"));
  };
  applyTheme();
  darkScheme.addEventListener("change", applyTheme);
  document.addEventListener("kasblik-theme-chosen", applyTheme);
})();
