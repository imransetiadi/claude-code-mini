// ---------- panah ↑/↓ di kartu izin / pertanyaan: pindah pilihan, Enter/Spasi = pilih ----------
document.addEventListener("keydown", (e) => {
  if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key) || e.ctrlKey || e.metaKey || e.altKey) return;
  const t = e.target, typing = t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT";
  let card = t.closest ? t.closest(".ask:not(.done)") : null;
  if (!card) {  // fokus di luar kartu (mis. setelah klik di halaman): panah langsung ke kartu yang menunggu
    if (typing || !asks.size) return;
    card = [...asks.values()].pop().card;
    const first = card.querySelector(".opts button:not(:disabled)");
    if (first) { e.preventDefault(); first.focus(); first.scrollIntoView({ block: "nearest" }); }
    return;
  }
  if (typing && !["ArrowUp", "ArrowDown"].includes(e.key)) return;  // ←/→ di kolom teks = geser kursor teks
  const items = [...card.querySelectorAll(".opts button:not(:disabled), input.other, .reason input")];
  const i = items.indexOf(t);
  if (i < 0) return;
  const j = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1
    : Math.max(0, Math.min(items.length - 1, i + (e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 1)));
  e.preventDefault();
  items[j].focus(); items[j].scrollIntoView({ block: "nearest" });
});

// ---------- menu Aksi proyek (/run) ----------
document.body.appendChild($("actmenu"));  // di luar dock: backdrop-filter dock menjadi acuan position:fixed
let actItems = [];
async function loadActions() {
  const r = await post("actions", {});
  actItems = (r && r.items) || [];
  $("actbtn").hidden = !actItems.length;
}
$("actbtn").onclick = (e) => {
  e.stopPropagation();
  const m = $("actmenu");
  if (!m.hidden) { m.hidden = true; return; }
  m.textContent = "";
  actItems.forEach((a, i) => {
    const b = mk("button"); b.setAttribute("role", "menuitem");
    const nm = mk("span"); nm.innerHTML = icon("play"); nm.appendChild(document.createTextNode(" " + a.name));
    b.appendChild(nm); b.appendChild(mk("small", null, a.command));
    b.onclick = () => { closeActMenu(false); backToBox(); sendCmd("/run " + (i + 1)); };
    m.appendChild(b);
  });
  m.appendChild(mk("div", "menu-note", t("From ", "Dari ") + (actItems[0] && actItems[0].source || t("the actions file", "file aksi"))
    + t(" · the output is sent to Claude too", " · output ikut dikirim ke Claude")));
  m.hidden = false;
  const r = $("actbtn").getBoundingClientRect();
  m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
  m.style.top = Math.max(8, r.top - m.offsetHeight - 8) + "px";
  $("actbtn").setAttribute("aria-expanded", "true");
  const first = m.querySelector("button"); if (first) first.focus();
};
function closeActMenu(focusBtn) {
  if ($("actmenu").hidden) return;
  $("actmenu").hidden = true; $("actbtn").setAttribute("aria-expanded", "false");
  if (focusBtn) $("actbtn").focus();
}
$("actmenu").addEventListener("keydown", (e) => {
  const items = [...$("actmenu").querySelectorAll("button")], i = items.indexOf(document.activeElement);
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeActMenu(true); }
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault(); e.stopPropagation();
    items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
  } else if (e.key === "Tab") closeActMenu(false);
});
document.addEventListener("click", (e) => { if (!$("actmenu").hidden && !$("actmenu").contains(e.target)) closeActMenu(false); });

// ---------- menu ⋯ (percakapan baru, rewind, bantuan, keluar) & panel Mode/Model/Effort ----------
function popup(menu, btn, below) {  // menu melayang di dekat tombolnya: Esc / klik di luar = tutup, panah = pindah
  document.body.appendChild(menu);
  const items = () => [...menu.querySelectorAll("button, select")];
  const close = (focusBtn) => {
    if (menu.hidden) return;
    menu.hidden = true; btn.setAttribute("aria-expanded", "false");
    if (focusBtn) btn.focus();
  };
  const open = () => {
    menu.hidden = false; btn.setAttribute("aria-expanded", "true");
    const r = btn.getBoundingClientRect();
    menu.style.left = Math.max(8, Math.min(below ? r.right - menu.offsetWidth : r.left, innerWidth - menu.offsetWidth - 8)) + "px";
    menu.style.top = (below ? r.bottom + 8 : Math.max(8, r.top - menu.offsetHeight - 8)) + "px";
    const first = items()[0]; if (first) first.focus();
  };
  btn.addEventListener("click", (e) => { e.stopPropagation(); if (menu.hidden) open(); else close(false); });
  menu.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); return; }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && e.target.tagName === "BUTTON") {
      const list = items(), i = list.indexOf(document.activeElement);
      e.preventDefault(); e.stopPropagation();
      list[(i + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length].focus();
    }
  });
  document.addEventListener("click", (e) => { if (!menu.hidden && !menu.contains(e.target)) close(false); });
  return { open, close };
}
const ICON_PLUS = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M224,128a8,8,0,0,1-8,8H136v80a8,8,0,0,1-16,0V136H40a8,8,0,0,1,0-16h80V40a8,8,0,0,1,16,0v80h80A8,8,0,0,1,224,128Z"/></svg>';
const ICON_REWIND = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M232,144a64.07,64.07,0,0,1-64,64H80a8,8,0,0,1,0-16h88a48,48,0,0,0,0-96H51.31l34.35,34.34a8,8,0,0,1-11.32,11.32l-48-48a8,8,0,0,1,0-11.32l48-48A8,8,0,0,1,85.66,45.66L51.31,80H168A64.07,64.07,0,0,1,232,144Z"/></svg>';
const ICON_PLUG = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M149.66,138.34a8,8,0,0,0-11.32,0L120,156.69,99.31,136l18.35-18.34a8,8,0,0,0-11.32-11.32L88,124.69,69.66,106.34a8,8,0,0,0-11.32,11.32L64.69,124,41.37,147.31a32,32,0,0,0,0,45.26l5.38,5.37-28.41,28.4a8,8,0,0,0,11.32,11.32l28.4-28.41,5.37,5.38a32,32,0,0,0,45.26,0L132,191.31l6.34,6.35a8,8,0,0,0,11.32-11.32L131.31,168l18.35-18.34A8,8,0,0,0,149.66,138.34Zm-52.29,65a16,16,0,0,1-22.62,0L52.69,181.25a16,16,0,0,1,0-22.62L76,135.31,120.69,180Zm140.29-185a8,8,0,0,0-11.32,0l-28.4,28.41-5.37-5.38a32.05,32.05,0,0,0-45.26,0L124,64.69l-6.34-6.35a8,8,0,0,0-11.32,11.32l80,80a8,8,0,0,0,11.32-11.32L191.31,132l23.32-23.31a32,32,0,0,0,0-45.26l-5.38-5.37,28.41-28.4A8,8,0,0,0,237.66,18.34Zm-34.35,79L180,120.69,135.31,76l23.32-23.31a16,16,0,0,1,22.62,0l22.06,22A16,16,0,0,1,203.31,97.37Z"/></svg>';
const ICON_PHONE = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M176,16H80A24,24,0,0,0,56,40V216a24,24,0,0,0,24,24h96a24,24,0,0,0,24-24V40A24,24,0,0,0,176,16ZM72,64H184V192H72Zm8-32h96a8,8,0,0,1,8,8v8H72V40A8,8,0,0,1,80,32Zm96,192H80a8,8,0,0,1-8-8v-8H184v8A8,8,0,0,1,176,224Z"/></svg>';
const ICON_EXIT = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M120,216a8,8,0,0,1-8,8H48a8,8,0,0,1-8-8V40a8,8,0,0,1,8-8h64a8,8,0,0,1,0,16H56V208h56A8,8,0,0,1,120,216Zm109.66-93.66-40-40a8,8,0,0,0-11.32,11.32L204.69,120H112a8,8,0,0,0,0,16h92.69l-26.35,26.34a8,8,0,0,0,11.32,11.32l40-40A8,8,0,0,0,229.66,122.34Z"/></svg>';
const ICON_WINDOW = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40Zm0,160H40V56H216V200ZM80,84A12,12,0,1,1,68,72,12,12,0,0,1,80,84Zm40,0a12,12,0,1,1-12-12A12,12,0,0,1,120,84Z"/></svg>';
const MORE = () => [
  ["/clear", ICON_PLUS, t("New conversation", "Percakapan baru"), t("Old context is dropped (it stays in the history)", "Konteks lama dibuang (tetap ada di riwayat)")],
  ["/rewind", ICON_REWIND, "Rewind", t("Restore files to before a given prompt", "Kembalikan file ke sebelum prompt tertentu")],
  [() => openPalette(), icon("magnifying-glass"), t("Command palette", "Palet perintah"), t("Find any action, command, or conversation", "Cari aksi, perintah, atau percakapan apa pun") + (touch() ? "" : " (" + PAL_KEY + ")")],
  [openFind, icon("magnifying-glass"), t("Find in this conversation", "Cari di percakapan ini"), t("Search its messages and steps", "Cari di pesan dan langkahnya") + (touch() ? "" : /Mac|iP/.test(navigator.platform) ? " (⌘F)" : " (Ctrl+F)")],
  [() => openPalette("project"), icon("folder-simple"), t("Switch project", "Ganti proyek"), t("A new conversation in another folder", "Percakapan baru di folder lain")],
  [() => openPalette("file"), icon("file-text"), t("Open a file", "Buka file"), t("View a project file with line numbers", "Lihat file proyek dengan nomor baris")],
  [openMcp, ICON_PLUG, t("MCP servers", "Server MCP"), t("See, add, switch off, or remove", "Lihat, tambah, matikan, atau hapus")],
  [openShare, ICON_PHONE, t("Open on your phone", "Buka di ponsel"), t("QR code of this window's address", "Kode QR alamat jendela ini")],
  [openBackup, icon("archive"), t("Back up and restore", "Backup dan pulihkan"), t("Everything in one file, also for another computer", "Semuanya dalam satu file, juga untuk komputer lain")],
  [checkUpdate, icon("download-simple"), t("Check for updates", "Cek versi baru"), t("Install a new version from here", "Pasang versi baru dari sini")],
  ...(DESKTOP ? [[() => DESKTOP.about(), ICON_WINDOW, t("This app", "Aplikasi ini"), t("API key, previous version, log", "API key, versi sebelumnya, log")]] : []),
  [openHelp, icon("question"), t("Help", "Bantuan"), t("Commands and shortcuts", "Perintah dan pintasan")],
  null,
  ["/exit", ICON_EXIT, t("Quit", "Keluar"), t("Close CodeBoy; conversations stay saved", "Tutup CodeBoy; percakapan tetap tersimpan")],
];
const moreMenu = popup($("moremenu"), $("morebtn"), true);
function buildMore() {  // isi menu ⋯ (dibangun ulang saat bahasa berganti)
  $("moremenu").textContent = "";
  MORE().forEach(it => {
    if (!it) { $("moremenu").appendChild(mk("div", "menu-sep")); return; }
    const [cmd, svg, label, sub] = it, b = mk("button", cmd === "/exit" ? "danger" : null);
    b.type = "button"; b.setAttribute("role", "menuitem");
    const nm = mk("span"); nm.innerHTML = svg; nm.appendChild(document.createTextNode(label));
    b.append(nm, mk("small", null, sub));
    b.onclick = () => { moreMenu.close(false); if (typeof cmd === "function") cmd(); else runCmd(cmd); };
    $("moremenu").appendChild(b);
  });
}
popup($("thememenu"), $("themebtn"), true);
$("themebtn").addEventListener("click", () => {  // dibuka: fokus ke tema yang sedang dipakai
  const cur = $("thememenu").hidden ? null : $("thememenu").querySelector('[aria-checked="true"]');
  if (cur) cur.focus();
});
popup($("setpanel"), $("setbtn"), false);
function langSelect() {  // Language / Bahasa: pilihan dari server (hello), bahasa aktif terpilih
  const sel = $("lang"), langs = st.langs || { en: "English", id: "Bahasa Indonesia" };
  const sig = Object.entries(langs).join();
  if (sel.dataset.sig !== sig) {
    sel.textContent = "";
    Object.entries(langs).forEach(([k, v]) => { const o = mk("option", null, v); o.value = k; o.lang = k; sel.appendChild(o); });
    sel.dataset.sig = sig;
  }
  sel.value = LANG;
}
$("lang").onchange = (e) => {
  const code = e.target.value;
  post("lang", { lang: code }).then(r => {  // the server switches every conversation and sends a "lang" event to each tab
    if (r.ok === false) { toast(t("Couldn't change it: ", "Tidak bisa diganti: ") + (r.error || t("rejected", "ditolak")), "err"); langSelect(); return; }
    toast(code === "id" ? "Bahasa: Bahasa Indonesia" : "Language: English", "info");
  });
};
function staticLabels() {  // semua teks yang tidak datang dari server, dalam bahasa aktif
  applyLang();
  if (DESKTOP && DESKTOP.language) DESKTOP.language(LANG);  // the window's own menu and dialogs
  buildThemes(); applyTheme(); notifyUI(); sideTips(); buildMore(); langSelect(); connLabel(); micUI(); commitLabel();
  ["mode", "model", "effort"].forEach(id => { $(id).dataset.sig = ""; });  // label opsi bisa berganti walau isinya sama
  selects();
}
function relabel() {  // bahasa berganti tanpa reload: teks statis + bagian yang digambar JS
  staticLabels();
  const empty = startPage();
  if (empty) empty.replaceWith(emptyState());
  loadSessions(); renderRunning(); renderChips(); keyHint();
  showUpdate(st.update);
  if (st.lastStatus) { chg.git = null; H.status(st.lastStatus); }  // placeholder, footer, tombol Perubahan
  title();
}
["mode", "model", "effort"].forEach(id => $(id).addEventListener("change", settingsChip));
function settingsChip() {  // ringkasan di footer: "Sonnet 5.6 · auto-terima edit · effort high"
  const label = (sel) => { const o = sel.options[sel.selectedIndex]; return o ? o.textContent : ""; };
  const model = (((st.modelInfo || {})[st.model] || {}).label || label($("model")) || st.model || "").split(" · ")[0];
  const mode = (label($("mode")) || "").replace(/^[^\p{L}\p{N}]+/u, "");
  const bits = [model, mode];
  if (st.effort) bits.push("effort " + (st.efforts[st.effort] || st.effort));  // "effort" is the same word in both languages
  $("settext").textContent = bits.filter(Boolean).join(" · ");
  const b = $("setbtn");
  b.classList.toggle("yolo", st.mode === "bypassPermissions");
  b.title = t("Permission mode, model, effort, and language (click to change) · Shift+Tab = switch mode",
    "Mode izin, model, dan effort (klik untuk ganti) · Shift+Tab = ganti mode");
}

