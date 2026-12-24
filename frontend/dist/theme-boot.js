// Applies the saved theme before the page draws, so dark mode never flashes white.
try {
  const mode = localStorage.getItem("stubguard-theme") || "system";
  const dark = mode === "dark" || (mode === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
} catch (e) {}
