// ---------- themes: a menu in the top bar; the choice is remembered in this browser ----------
// The list of themes (id -> [colour scheme, effects]) is CCM_THEMES from the page's first script, which also applies
// the saved theme before the first paint (ccmTheme). Here: names, swatches (background, accent, text) and the menu.
const ICON_MOON = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M233.54,142.23a8,8,0,0,0-8-2,88.08,88.08,0,0,1-109.8-109.8,8,8,0,0,0-10-10,104.84,104.84,0,0,0-52.91,37A104,104,0,0,0,136,224a103.09,103.09,0,0,0,62.52-20.88,104.84,104.84,0,0,0,37-52.91A8,8,0,0,0,233.54,142.23ZM188.9,190.34A88,88,0,0,1,65.66,67.11a89,89,0,0,1,31.4-26A106,106,0,0,0,96,56,104.11,104.11,0,0,0,200,160a106,106,0,0,0,14.92-1.06A89,89,0,0,1,188.9,190.34Z"/></svg>';
const ICON_SUN = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M120,40V16a8,8,0,0,1,16,0V40a8,8,0,0,1-16,0Zm72,88a64,64,0,1,1-64-64A64.07,64.07,0,0,1,192,128Zm-16,0a48,48,0,1,0-48,48A48.05,48.05,0,0,0,176,128ZM58.34,69.66A8,8,0,0,0,69.66,58.34l-16-16A8,8,0,0,0,42.34,53.66Zm0,116.68-16,16a8,8,0,0,0,11.32,11.32l16-16a8,8,0,0,0-11.32-11.32ZM192,72a8,8,0,0,0,5.66-2.34l16-16a8,8,0,0,0-11.32-11.32l-16,16A8,8,0,0,0,192,72Zm5.66,114.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32-11.32ZM48,128a8,8,0,0,0-8-8H16a8,8,0,0,0,0,16H40A8,8,0,0,0,48,128Zm80,80a8,8,0,0,0-8,8v24a8,8,0,0,0,16,0V216A8,8,0,0,0,128,208Zm112-88H216a8,8,0,0,0,0,16h24a8,8,0,0,0,0-16Z"/></svg>';
const ICON_AUTO = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M208,40H48A24,24,0,0,0,24,64V176a24,24,0,0,0,24,24H208a24,24,0,0,0,24-24V64A24,24,0,0,0,208,40Zm8,136a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V64a8,8,0,0,1,8-8H208a8,8,0,0,1,8,8Zm-48,48a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,224Z"/></svg>';
const THEMES = {
  dark: [() => t("Neon space", "Neon luar angkasa"), ICON_MOON, ["#02040C", "#38BDFF", "#E8F3FF"]],
  midnight: [() => t("Midnight", "Tengah malam"), ICON_MOON, ["#0A0A0B", "#8AB4FF", "#EDEDEF"]],
  synthwave: [() => "Synthwave", ICON_MOON, ["#0B0416", "#FF6AD5", "#F7ECFF"]],
  aurora: [() => "Aurora", ICON_MOON, ["#020A0C", "#3CF0BE", "#E6FFF8"]],
  contrast: [() => t("High contrast", "Kontras tinggi"), ICON_MOON, ["#000000", "#FFE600", "#FFFFFF"]],
  light: [() => t("Light", "Terang"), ICON_SUN, ["#FFFFFF", "#1D4ED8", "#0A0A0A"]],
  paper: [() => t("Paper", "Kertas"), ICON_SUN, ["#FBF7EE", "#A84A08", "#2B2118"]],
  auto: [() => t("Match the system", "Ikuti sistem"), ICON_AUTO, null],
};
const THEME_GROUPS = () => [[t("Dark", "Gelap"), ["dark", "midnight", "synthwave", "aurora", "contrast"]], [t("Light", "Terang"), ["light", "paper"]], ["", ["auto"]]];
const sysLight = window.matchMedia("(prefers-color-scheme: light)");
function themeMode() { try { const t = localStorage.getItem("ccmini.theme"); return THEMES[t] ? t : "dark"; } catch (e) { return "dark"; } }
function applyTheme() {
  const mode = themeMode(), b = $("themebtn");
  window.ccmTheme(mode);
  if (DESKTOP) DESKTOP.theme(mode === "auto" ? "system" : window.CCM_THEMES[mode][0]);  // the title bar
  repaintDiagrams();
  b.innerHTML = THEMES[mode][1];
  b.title = t("Theme: ", "Tema: ") + THEMES[mode][0]() + t(" (click to change)", " (klik untuk ganti)"); b.setAttribute("aria-label", b.title);
  document.querySelectorAll("#thememenu [data-theme-id]").forEach(x => x.setAttribute("aria-checked", x.dataset.themeId === mode ? "true" : "false"));
}
function setTheme(mode) {
  try {
    localStorage.setItem("ccmini.theme", mode);
    // "Match the system" switches between the dark and the light theme picked last
    if (mode !== "auto") localStorage.setItem("ccmini.theme." + window.CCM_THEMES[mode][0], mode);
  } catch (e) { /* tanpa storage: tema berlaku sampai halaman dimuat ulang */ }
  if (themeMode() !== mode) { window.ccmTheme(mode); repaintDiagrams(); return; }  // storage ditolak browser: tetap terapkan untuk sesi ini
  applyTheme(); announce(t("Theme: ", "Tema: ") + THEMES[mode][0]());
}
function buildThemes() {  // isi menu tema (dibangun ulang saat bahasa berganti)
  const m = $("thememenu"), cur = themeMode();
  m.textContent = "";
  THEME_GROUPS().forEach(([head, ids], gi) => {
    if (gi) m.appendChild(mk("div", "menu-sep"));
    if (head) m.appendChild(mk("div", "menu-head", head));
    ids.forEach(id => {
      const [name, , sw] = THEMES[id], b = mk("button");
      b.type = "button"; b.setAttribute("role", "menuitemradio"); b.setAttribute("aria-checked", id === cur ? "true" : "false"); b.dataset.themeId = id;
      const chip = mk("span", "sw" + (sw ? "" : " auto")); chip.setAttribute("aria-hidden", "true");
      if (sw) { chip.style.background = sw[0]; [sw[1], sw[2]].forEach(c => { const dot = mk("i"); dot.style.background = c; chip.appendChild(dot); }); }
      const tick = mk("span", "tick"); tick.innerHTML = ICON_OK; tick.setAttribute("aria-hidden", "true");
      b.append(chip, mk("span", "nm", name()), tick);
      b.onclick = () => setTheme(id);  // menu tetap terbuka: beberapa tema bisa dicoba berturut-turut (Esc / klik di luar = tutup)
      m.appendChild(b);
    });
  });
}
sysLight.addEventListener("change", applyTheme);
function links(root) { root.querySelectorAll("a[href]").forEach(a => { a.target = "_blank"; a.rel = "noopener noreferrer"; }); fileLinks(root); }

