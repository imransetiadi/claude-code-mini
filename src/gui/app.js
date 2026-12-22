(() => {
"use strict";
const TOKEN = __CCM_TOKEN__;
const $ = (id) => document.getElementById(id);
const chat = $("chat"), main = $("main"), input = $("input"), sugg = $("sugg");
const st = { busy: false, asking: false, tasks: [], modes: {}, cycle: [], models: {}, efforts: {}, name: "", mode: "", model: "", effort: "", slot: "", slots: [] };
const tools = new Map(), asks = new Map(), sent = [];
let lastSpeaker = "", lastUserText = "";
let lastSeq = 0, lastLog = null, es = null, closed = false, histIdx = -1, replaying = true;
let suggItems = [], suggIdx = 0, suggTimer = null;
const BIG_PASTE = 32 * 1024;  // tempelan teks sebesar ini jadi lampiran .txt (prompt tetap ringkas), seperti T3 Code
let pasteSeq = 0, pasteInline = false;

// ---------- language: English (default) or Indonesian; the server says which (hello / "lang" event) ----------
let LANG = "en";
function t(en, id) { return LANG === "id" ? id : en; }
// static texts in page.html: elements with data-i18n="text|html|<attribute> …" are written in English;
// applyLang() swaps them using this dictionary (English -> Indonesian)
const I18N_ID = {
  "Open conversations": "Percakapan yang sedang terbuka",
  "Lines Claude added and removed in this conversation (/status)": "Baris yang ditambah dan dihapus Claude di percakapan ini (/status)",
  "More": "Menu lainnya",
  "Skip to the message box": "Langsung ke kolom pesan",
  "Close message": "Tutup pesan",
  "Theme": "Tema",
  "Close": "Tutup",
  "Mode, model, and effort": "Mode, model, dan effort",
  "Permission mode (Shift+Tab to switch)": "Mode izin (Shift+Tab untuk ganti)",
  "Permission mode": "Mode izin",
  "How hard Claude thinks: higher is more thorough, but slower and more expensive":
    "Seberapa keras Claude berpikir: makin tinggi makin teliti, tapi lebih lambat dan lebih mahal",
  "Shift+Tab in the message box = switch mode": "Shift+Tab di kolom pesan = ganti mode",
  "Drop to attach": "Lepaskan untuk melampirkan",
  "Cost, last 30 days": "Biaya 30 hari terakhir",
  "Close the cost dashboard": "Tutup dashboard biaya",
  "Close (Esc)": "Tutup (Esc)",
  "Image preview (Esc or click to close)": "Pratinjau gambar (Esc atau klik untuk menutup)",
  "Chat history": "Riwayat obrolan",
  "Start a new conversation (old context is dropped)": "Mulai percakapan baru (konteks lama dibuang)",
  "+ New": "+ Baru",
  "Search conversations…": "Cari percakapan…",
  "Search conversations": "Cari percakapan",
  "Running": "Sedang berjalan",
  "Conversation": "Percakapan",
  "Jump to the latest message": "Ke pesan terbaru",
  "Stop Claude (Esc)": "Hentikan Claude (Esc)",
  "Command and file suggestions": "Saran perintah dan file",
  "Attach files or images (you can also drag them onto the window or paste them)":
    "Lampirkan file atau gambar (bisa juga diseret ke jendela atau ditempel)",
  "Attach files": "Lampirkan file",
  "Message to Claude": "Pesan untuk Claude",
  "Message box": "Kolom pesan",
  "Settings and status": "Pengaturan dan status",
  "Send (Enter)": "Kirim (Enter)",
  "Send": "Kirim",
  "<kbd>Enter</kbd> send · <kbd>Shift+Enter</kbd> new line · <kbd>/</kbd> commands · <kbd>@</kbd> files · <kbd>!</kbd> shell":
    "<kbd>Enter</kbd> kirim · <kbd>Shift+Enter</kbd> baris baru · <kbd>/</kbd> perintah · <kbd>@</kbd> file · <kbd>!</kbd> command",
  "CI status of the watched pull request (/pr watch)": "Status CI pull request yang dipantau (/pr watch)",
  "Waiting for the API limit to reset · /limit to choose automatic or manual resume":
    "Menunggu limit API reset · /limit untuk mengatur lanjut otomatis atau manual",
  "Project actions (.claude-code-mini.json / t3.json): setup, dev, test…": "Aksi proyek (.claude-code-mini.json / t3.json): setup, dev, test…",
  "Actions": "Aksi",
  "Project actions": "Aksi proyek",
  "File changes": "Perubahan file",
  "Changes": "Perubahan",
  "Reload": "Muat ulang",
  "Change source": "Sumber perubahan",
  "Files changed in Claude's last turn": "File yang diubah giliran terakhir Claude",
  "Last turn": "Giliran terakhir",
  "All changes that are not committed yet": "Semua perubahan yang belum masuk commit",
  "Uncommitted": "Belum masuk commit",
  "The whole branch compared with main/master": "Seluruh branch dibanding main/master",
  "Changed files": "Daftar file yang berubah",
  "Click a line number to reference it in your message. Keyboard: Tab to a number, ↑/↓ to move, Enter to reference it.":
    "Klik nomor baris untuk merujuknya di pesan. Keyboard: Tab ke nomornya, ↑/↓ untuk pindah, Enter untuk merujuk.",
  "Command palette": "Palet perintah",
  "Commit all changes; Claude writes the commit message (/commit)": "Commit semua perubahan; pesan commit ditulis Claude (/commit)",
  "Push the branch and open a GitHub pull request (/pr, needs gh)": "Push branch dan buat pull request GitHub (/pr, butuh gh)",
  "Create PR": "Buat PR",
  "Ask Claude to review these changes": "Minta Claude me-review perubahan ini",
  "Review with Claude": "Review oleh Claude",
};
function applyLang() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const en = el._en || (el._en = {});
    el.dataset.i18n.split(" ").forEach(k => {
      if (!(k in en)) en[k] = k === "text" ? el.textContent : k === "html" ? el.innerHTML : el.getAttribute(k);
      const v = t(en[k], I18N_ID[en[k]] || en[k]);
      if (k === "text") el.textContent = v; else if (k === "html") el.innerHTML = v; else el.setAttribute(k, v);
    });
  });
}
// header of the attachment list in a message (same texts as ATT_HEADS in Python); both languages are recognized
const ATT_HEADS = ["📎 Attachments from the user (read them with the Read tool):", "📎 Lampiran dari user (baca dengan tool Read):"];
function attIndex(text) {  // where the attachment list starts (0 = whole message), -1 = no attachments
  let best = -1;
  ATT_HEADS.forEach(h => {
    const i = text.startsWith(h) ? 0 : text.indexOf("\n\n" + h);
    if (i >= 0 && (best < 0 || i < best)) best = i;
  });
  return best;
}
const IMG_MARK = / \((?:gambar|image)\)$/;  // "- path (image)" in the attachment list

if (location.search) history.replaceState(null, "", location.pathname);  // token tidak terlihat di address bar

function post(action, body, seconds) {  // seconds: give up when there is no answer by then
  const signal = seconds && window.AbortSignal && window.AbortSignal.timeout ? window.AbortSignal.timeout(seconds * 1000) : undefined;
  return fetch("/api/" + action, { method: "POST", signal, headers: { "Content-Type": "application/json", "X-CCMini-Token": TOKEN },
    body: JSON.stringify(Object.assign({ slot: st.slot }, body || {})) })
    .then(r => r.json().catch(() => ({})).then(j => r.ok ? j : Object.assign({ ok: false, failed: true, status: r.status, error: t("rejected (", "ditolak (") + r.status + ")" }, j)))
    .catch(() => ({ ok: false, failed: true, error: t("not connected to claude-code-mini", "tidak tersambung ke claude-code-mini") }));
}
function refusal(r) {  // why the server did not take a message ("" = it did): not reachable, or refused (e.g. --budget used up)
  return r.failed || (r.ok === false && r.error) ? String(r.error || "").replace(/\.$/, "") : "";
}
function sendCmd(text) {  // a button that sends a command or message for the user: a refusal is shown, never swallowed
  return post("send", { text }).then(r => {
    const why = refusal(r);
    if (why) toast(t("Not sent: ", "Tidak terkirim: ") + why, "err");
    return r;
  });
}
function mk(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
// Back to the message box after a click somewhere else, ready to type. Not on a touch screen: there it opens the keyboard
// over what the tap was about to show.
const touch = () => window.matchMedia("(pointer: coarse)").matches;
function backToBox() { if (!touch()) input.focus({ preventScroll: true }); }
// Follow the newest message: `stuck` = the reader is at the bottom. It is worked out when they scroll, not at every new
// message (measuring a long page each time is what made long conversations slow to open); when the page then grows, for
// a message or for a diagram or picture that arrives later, the observer below brings the bottom back into view.
let stuck = true, readerActs = -Infinity, readerScrolls = -Infinity, grew = 0, lastTop = 0;
const atBottom = () => main.scrollHeight - main.scrollTop - main.clientHeight < 160;
function nearBottom() { return stuck; }
function jump() { const sb = main.style.scrollBehavior; main.style.scrollBehavior = "auto"; main.scrollTop = main.scrollHeight; main.style.scrollBehavior = sb; }
function toBottom(stick) { if (!stick) { $("tobottom").hidden = false; $("tobottom").classList.add("new"); } }
if (window.ResizeObserver) {
  const ro = new ResizeObserver(() => {
    grew = performance.now();
    if (performance.now() - readerActs < 400) { stuck = atBottom(); return; }  // the reader opened something: leave the view where it is
    if (stuck && !chat.querySelector(":scope > .empty")) jump();
  });
  ro.observe(chat); ro.observe(main);
  chat.addEventListener("click", ev => {  // answering a card is not opening something: what comes next must be followed
    if (!ev.target.closest(".ask")) readerActs = performance.now();
  }, true);
}
const KEEP = 40;  // the newest elements always have their real height, so "to the bottom" lands exactly
function place(node) {  // append to the chat; elements far above are skipped by the browser until they come near (.far in the CSS)
  chat.appendChild(node);
  const old = chat.children[chat.children.length - KEEP - 1];
  if (old) old.classList.add("far");
}
function add(node, isLog) {
  const stick = nearBottom();
  sealSteps();
  const empty = chat.querySelector(".empty");
  if (empty) empty.remove();
  place(node);
  lastLog = isLog ? node : null;
  toBottom(stick);
  return node;
}
const scrollsUp = {  // the reader's own ways to go up: wheel, touch, keys, the scroll bar
  wheel: ev => ev.deltaY < 0, touchmove: () => true, pointerdown: ev => ev.target === main,
  keydown: ev => ev.key === "PageUp" || (["ArrowUp", "Home", " "].includes(ev.key) && ev.target !== input),
};
for (const type of Object.keys(scrollsUp)) {
  addEventListener(type, ev => { if (scrollsUp[type](ev)) readerScrolls = performance.now(); }, { capture: true, passive: true });
}
main.addEventListener("scroll", () => {  // tombol "ke pesan terbaru" muncul saat layar digulir ke atas
  const near = atBottom(), b = $("tobottom");
  if (near) stuck = true;
  // Only going up lets go: the page may have grown since the last jump. While the page is changing it must be the reader
  // who goes up: the browser itself moves up for a moment too (a group of steps folds, then the answer appears).
  else if (main.scrollTop < lastTop - 1 && (performance.now() - readerScrolls < 1000 || performance.now() - grew > 300)) stuck = false;
  lastTop = main.scrollTop;
  b.hidden = near || stuck;
  if (near) b.classList.remove("new");
}, { passive: true });
$("tobottom").onclick = () => { main.scrollTop = main.scrollHeight; backToBox(); };
const IDEAS = () => [
  [t("Explain this project", "Jelaskan proyek ini"), t("Folder structure, tech stack, and how to run it", "Struktur folder, teknologi, dan cara menjalankannya"),
   t("Explain this project's structure: the technologies it uses, the important folders, and how to run it.",
     "Jelaskan struktur proyek ini: teknologi yang dipakai, folder penting, dan cara menjalankannya.")],
  [t("Find bugs", "Cari bug"), t("Review the code and point out the riskiest problems", "Periksa kode dan tunjukkan masalah yang paling berisiko"),
   t("Review the code in this project and point out bugs or problems, the riskiest first.",
     "Periksa kode di proyek ini dan tunjukkan bug atau masalah yang paling berisiko, urut dari yang terpenting.")],
  [t("Write tests", "Tulis test"), t("Add tests for the untested parts", "Tambahkan test untuk bagian yang belum teruji"),
   t("Find the parts of the code that have no tests yet, then write tests for them and run them.",
     "Cari bagian kode yang belum punya test, lalu tulis test untuknya dan jalankan.")],
  [t("Summarize changes", "Ringkas perubahan"), t("Sum up the latest git changes in a few points", "Rangkum perubahan git terakhir dalam beberapa poin"),
   t("Summarize the latest changes in this repo (git log and diff) in a few bullet points.",
     "Ringkas perubahan terakhir di repo ini (git log dan diff) dalam beberapa poin.")],
];
function emptyState() {
  const d = mk("div", "empty");
  const big = mk("div", "big"); big.innerHTML = LOGO; d.appendChild(big);
  d.appendChild(mk("h2", null, t("What should we work on?", "Apa yang mau dikerjakan?")));
  d.appendChild(mk("p", null, t("Claude works right in your project folder: reading, editing, and running commands.",
    "Claude bekerja langsung di folder proyekmu: membaca, mengedit, dan menjalankan command.")));
  const ideas = mk("div", "ideas");
  const mine = (st.prompts || []).slice(0, 4).map(p => [p.name, p.description || clipText(p.prompt, 70), p.prompt, icon("file-text")]);  // /prompts save, or "prompts" in .claude-code-mini.json
  const builtin = [icon("folder-simple"), ICON_BUG, icon("check-circle"), icon("git-diff")];  // one icon per built-in idea, in order
  mine.concat(IDEAS().map((it, i) => it.concat(builtin[i]))).forEach(([head, sub, prompt, ic]) => {
    const b = mk("button"); b.type = "button"; b.title = sub;
    const tile = mk("span", "ico"); tile.setAttribute("aria-hidden", "true"); tile.innerHTML = ic || icon("file-text"); b.appendChild(tile);
    b.appendChild(mk("b", null, head)); b.appendChild(mk("span", null, sub));
    b.onclick = () => { input.value = prompt; autosize(); input.focus(); input.setSelectionRange(prompt.length, prompt.length); };
    ideas.appendChild(b);
  });
  d.appendChild(ideas);
  const tips = mk("small");
  // the keys for sending, commands and files are under the message box; here only what that line does not say
  [[PAL_KEY, t(" every action and conversation · ", " semua aksi dan percakapan · ")],
   ["Ctrl+V", t(" paste an image, or drag files here", " tempel gambar, atau seret file ke sini")]]
    .forEach(([k, t]) => { tips.appendChild(mk("kbd", null, k)); tips.appendChild(document.createTextNode(t)); });
  d.appendChild(tips);
  return d;
}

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

// ---------- menyalin: tombol salin + /copy ----------
const ICON_COPY = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,32H88a8,8,0,0,0-8,8V80H40a8,8,0,0,0-8,8V216a8,8,0,0,0,8,8H168a8,8,0,0,0,8-8V176h40a8,8,0,0,0,8-8V40A8,8,0,0,0,216,32ZM160,208H48V96H160Zm48-48H176V88a8,8,0,0,0-8-8H96V48H208Z"/></svg>';
const ICON_OK = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z"/></svg>';
const answers = [];  // teks asli (Markdown) jawaban Claude, untuk "/copy"
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (e) {  // tanpa Clipboard API: textarea tersembunyi + execCommand
    const ta = mk("textarea"); ta.value = text; ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;pointer-events:none";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
    ta.remove();
    return ok;
  }
}
function copyBtn(tip, getText, label) {  // label: teks di samping ikon (mis. "Salin" di bawah jawaban)
  const b = mk("button", "cpy" + (label ? " wide" : "")); b.type = "button";
  const paint = (svg, text) => { b.innerHTML = svg; if (label) b.appendChild(document.createTextNode(text)); };
  paint(ICON_COPY, label);
  b.dataset.tip = tip; b.setAttribute("aria-label", tip);
  b.onclick = async (e) => {
    e.stopPropagation();
    const ok = await copyText(getText());
    paint(ok ? ICON_OK : ICON_COPY, ok ? t("Copied", "Disalin") : label); b.classList.toggle("ok", ok); b.classList.toggle("fail", !ok);
    b.dataset.tip = ok ? t("Copied", "Disalin") : t("Copy failed", "Gagal menyalin");
    clearTimeout(b._t);
    b._t = setTimeout(() => { paint(ICON_COPY, label); b.classList.remove("ok", "fail"); b.dataset.tip = tip; }, 1600);
  };
  return b;
}
function toast(text, kind) {
  if (kind === "err") {  // error: tetap terlihat sampai ditutup (tidak hilang sebelum sempat dibaca)
    $("errtext").textContent = text; $("errtoast").hidden = false; return;
  }
  const t = $("toast"); t.innerHTML = kind ? icon(kind === "ok" ? "check-circle" : kind) : "";
  t.appendChild(document.createTextNode(text)); t.classList.add("on");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("on"), 3000);
}
function announce(text) {  // pembaca layar: status penting diumumkan tanpa memindahkan fokus
  const r = $("sr"); r.textContent = ""; clearTimeout(r._t); r._t = setTimeout(() => { r.textContent = text; }, 100);  // juga di tab latar belakang
}
$("errclose").onclick = () => { $("errtoast").hidden = true; backToBox(); };
const COPY_FAILED = () => t("Copy failed: use the copy button on the code block", "Gagal menyalin: pakai tombol salin di blok kodenya");
function codeText(pre) { return pre.textContent.replace(/\n$/, ""); }  // tanpa Enter di akhir: aman ditempel di terminal
function copyCmd(text) {  // "/copy" / "/copy N" diketik di kolom pesan: disalin di browser, tidak dikirim ke Claude
  const m = text.match(/^\/copy(?:\s+(\S+))?$/i);
  if (!m) return false;
  let what = t("Claude's last answer", "Jawaban terakhir Claude"), val = answers[answers.length - 1];
  if (m[1]) {
    const pre = /^\d+$/.test(m[1]) ? chat.querySelector('pre[data-copy="' + m[1] + '"]') : null;
    what = t("Code block ", "Blok kode ") + m[1]; val = pre ? codeText(pre) : undefined;
  }
  if (val === undefined) toast(m[1] ? t("There's no code block " + m[1] + " (see the number on each code block's copy button)",
    "Blok kode " + m[1] + " tidak ada (lihat nomor di tombol salin tiap blok kode)") : t("No answer from Claude to copy yet", "Belum ada jawaban Claude untuk disalin"));
  else copyText(val).then(ok => toast(ok ? what + t(" copied", " disalin") : COPY_FAILED(), ok ? "ok" : "err"));
  return true;
}

// ---------- sidebar riwayat obrolan ----------
let sessTimer = null, sessCurrent = "";
const sideWide = () => window.matchMedia("(min-width: 860px)").matches;
const sideOpen = () => document.body.classList.contains("side-open");
const SIDE_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘B" : "Ctrl+B";
function setSide(open, remember) {
  document.body.classList.toggle("side-open", open);
  $("sidetoggle").setAttribute("aria-pressed", open ? "true" : "false");
  sideTips();
  $("side").inert = !open;  // tersembunyi: isinya tidak bisa difokus lewat Tab
  $("side").setAttribute("aria-hidden", open ? "false" : "true");
  if (remember) chg.hidSide = false;  // chosen by hand: closing the Changes panel leaves it alone
  if (remember) { try { localStorage.setItem("ccmini.side", open ? "1" : "0"); } catch (e) { /* tanpa storage */ } }
  if (open) loadSessions();
}
function sideTips() {
  const open = sideOpen();
  const tip = (open ? t("Hide", "Sembunyikan") : t("Show", "Tampilkan")) + t(" chat history (", " riwayat obrolan (") + SIDE_KEY + ")";
  ["sidetoggle", "sidehide"].forEach(id => { $(id).title = tip; $(id).setAttribute("aria-label", tip); });
}
const ICON_BUG = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M144,92a12,12,0,1,1,12,12A12,12,0,0,1,144,92ZM100,80a12,12,0,1,0,12,12A12,12,0,0,0,100,80Zm116,64A87.76,87.76,0,0,1,213,167l22.24,9.72A8,8,0,0,1,232,192a7.89,7.89,0,0,1-3.2-.67L207.38,182a88,88,0,0,1-158.76,0L27.2,191.33A7.89,7.89,0,0,1,24,192a8,8,0,0,1-3.2-15.33L43,167A87.76,87.76,0,0,1,40,144v-8H16a8,8,0,0,1,0-16H40v-8a87.76,87.76,0,0,1,3-23L20.8,79.33a8,8,0,1,1,6.4-14.66L48.62,74a88,88,0,0,1,158.76,0l21.42-9.36a8,8,0,0,1,6.4,14.66L213,89.05a87.76,87.76,0,0,1,3,23v8h24a8,8,0,0,1,0,16H216ZM56,120H200v-8a72,72,0,0,0-144,0Zm64,95.54V136H56v8A72.08,72.08,0,0,0,120,215.54ZM200,144v-8H136v79.54A72.08,72.08,0,0,0,200,144Z"/></svg>';
const ICON_BRANCH = '<svg class="ic br" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M232,64a32,32,0,1,0-40,31v17a8,8,0,0,1-8,8H96a23.84,23.84,0,0,0-8,1.38V95a32,32,0,1,0-16,0v66a32,32,0,1,0,16,0V144a8,8,0,0,1,8-8h88a24,24,0,0,0,24-24V95A32.06,32.06,0,0,0,232,64ZM64,64A16,16,0,1,1,80,80,16,16,0,0,1,64,64ZM96,192a16,16,0,1,1-16-16A16,16,0,0,1,96,192ZM200,80a16,16,0,1,1,16-16A16,16,0,0,1,200,80Z"/></svg>';  // the branch mark in text lines (the character U+2387 is missing or misshapen in many fonts)
const ICON_EDIT = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M227.31,73.37,182.63,28.68a16,16,0,0,0-22.63,0L36.69,152A15.86,15.86,0,0,0,32,163.31V208a16,16,0,0,0,16,16H92.69A15.86,15.86,0,0,0,104,219.31L227.31,96a16,16,0,0,0,0-22.63ZM92.69,208H48V163.31l88-88L180.69,120ZM192,108.68,147.31,64l24-24L216,84.68Z"/></svg>';
const LOGO_S = document.querySelector(".brand .logo").outerHTML.replace('class="logo"', 'class="logo" aria-hidden="true"');
const LOGO = '<svg class="logo" viewBox="0 0 256 256" aria-hidden="true"><path class="lo" d="M96 52L30 128L96 204M160 52L226 128L160 204" stroke-width="32" stroke-linecap="round" stroke-linejoin="round"/><circle class="la" cx="128" cy="128" r="34"/></svg>';  // logo (layar kosong); sumbernya tools/logo.py
const ICONS = {"speaker-high": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M155.51,24.81a8,8,0,0,0-8.42.88L77.25,80H32A16,16,0,0,0,16,96v64a16,16,0,0,0,16,16H77.25l69.84,54.31A8,8,0,0,0,160,224V32A8,8,0,0,0,155.51,24.81ZM32,96H72v64H32ZM144,207.64,88,164.09V91.91l56-43.55Zm54-106.08a40,40,0,0,1,0,52.88,8,8,0,0,1-12-10.58,24,24,0,0,0,0-31.72,8,8,0,0,1,12-10.58ZM248,128a79.9,79.9,0,0,1-20.37,53.34,8,8,0,0,1-11.92-10.67,64,64,0,0,0,0-85.33,8,8,0,1,1,11.92-10.67A79.83,79.83,0,0,1,248,128Z\"/></svg>", "folder-simple": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M216,72H130.67L102.93,51.2a16.12,16.12,0,0,0-9.6-3.2H40A16,16,0,0,0,24,64V200a16,16,0,0,0,16,16H216.89A15.13,15.13,0,0,0,232,200.89V88A16,16,0,0,0,216,72Zm0,128H40V64H93.33L123.2,86.4A8,8,0,0,0,128,88h88Z\"/></svg>", "lock-simple": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M208,80H176V56a48,48,0,0,0-96,0V80H48A16,16,0,0,0,32,96V208a16,16,0,0,0,16,16H208a16,16,0,0,0,16-16V96A16,16,0,0,0,208,80ZM96,56a32,32,0,0,1,64,0V80H96ZM208,208H48V96H208V208Z\"/></svg>", "question": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M140,180a12,12,0,1,1-12-12A12,12,0,0,1,140,180ZM128,72c-22.06,0-40,16.15-40,36v4a8,8,0,0,0,16,0v-4c0-11,10.77-20,24-20s24,9,24,20-10.77,20-24,20a8,8,0,0,0-8,8v8a8,8,0,0,0,16,0v-.72c18.24-3.35,32-17.9,32-35.28C168,88.15,150.06,72,128,72Zm104,56A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Zm-16,0a88,88,0,1,0-88,88A88.1,88.1,0,0,0,216,128Z\"/></svg>", "list-checks": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M224,128a8,8,0,0,1-8,8H128a8,8,0,0,1,0-16h88A8,8,0,0,1,224,128ZM128,72h88a8,8,0,0,0,0-16H128a8,8,0,0,0,0,16Zm88,112H128a8,8,0,0,0,0,16h88a8,8,0,0,0,0-16ZM82.34,42.34,56,68.69,45.66,58.34A8,8,0,0,0,34.34,69.66l16,16a8,8,0,0,0,11.32,0l32-32A8,8,0,0,0,82.34,42.34Zm0,64L56,132.69,45.66,122.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32,0l32-32a8,8,0,0,0-11.32-11.32Zm0,64L56,196.69,45.66,186.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32,0l32-32a8,8,0,0,0-11.32-11.32Z\"/></svg>", "file-text": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M213.66,82.34l-56-56A8,8,0,0,0,152,24H56A16,16,0,0,0,40,40V216a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V88A8,8,0,0,0,213.66,82.34ZM160,51.31,188.69,80H160ZM200,216H56V40h88V88a8,8,0,0,0,8,8h48V216Zm-32-80a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,136Zm0,32a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,168Z\"/></svg>", "image": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40Zm0,16V158.75l-26.07-26.06a16,16,0,0,0-22.63,0l-20,20-44-44a16,16,0,0,0-22.62,0L40,149.37V56ZM40,172l52-52,80,80H40Zm176,28H194.63l-36-36,20-20L216,181.38V200ZM144,100a12,12,0,1,1,12,12A12,12,0,0,1,144,100Z\"/></svg>", "play": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M232.4,114.49,88.32,26.35a16,16,0,0,0-16.2-.3A15.86,15.86,0,0,0,64,39.87V216.13A15.94,15.94,0,0,0,80,232a16.07,16.07,0,0,0,8.36-2.35L232.4,141.51a15.81,15.81,0,0,0,0-27ZM80,215.94V40l143.83,88Z\"/></svg>", "check": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z\"/></svg>", "git-pull-request": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M104,64A32,32,0,1,0,64,95v66a32,32,0,1,0,16,0V95A32.06,32.06,0,0,0,104,64ZM56,64A16,16,0,1,1,72,80,16,16,0,0,1,56,64ZM88,192a16,16,0,1,1-16-16A16,16,0,0,1,88,192Zm120-31V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z\"/></svg>", "magnifying-glass": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M229.66,218.34l-50.07-50.06a88.11,88.11,0,1,0-11.31,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72.08,72.08,0,0,1,40,112Z\"/></svg>", "stop": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M200,40H56A16,16,0,0,0,40,56V200a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V56A16,16,0,0,0,200,40Zm0,160H56V56H200V200Z\"/></svg>", "target": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M221.87,83.16A104.1,104.1,0,1,1,195.67,49l22.67-22.68a8,8,0,0,1,11.32,11.32l-96,96a8,8,0,0,1-11.32-11.32l27.72-27.72a40,40,0,1,0,17.87,31.09,8,8,0,1,1,16-.9,56,56,0,1,1-22.38-41.65L184.3,60.39a87.88,87.88,0,1,0,23.13,29.67,8,8,0,0,1,14.44-6.9Z\"/></svg>", "arrow-counter-clockwise": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M224,128a96,96,0,0,1-94.71,96H128A95.38,95.38,0,0,1,62.1,197.8a8,8,0,0,1,11-11.63A80,80,0,1,0,71.43,71.39a3.07,3.07,0,0,1-.26.25L44.59,96H72a8,8,0,0,1,0,16H24a8,8,0,0,1-8-8V56a8,8,0,0,1,16,0V85.8L60.25,60A96,96,0,0,1,224,128Z\"/></svg>", "warning-circle": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm-8-80V80a8,8,0,0,1,16,0v56a8,8,0,0,1-16,0Zm20,36a12,12,0,1,1-12-12A12,12,0,0,1,140,172Z\"/></svg>", "check-circle": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M173.66,98.34a8,8,0,0,1,0,11.32l-56,56a8,8,0,0,1-11.32,0l-24-24a8,8,0,0,1,11.32-11.32L112,148.69l50.34-50.35A8,8,0,0,1,173.66,98.34ZM232,128A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Zm-16,0a88,88,0,1,0-88,88A88.1,88.1,0,0,0,216,128Z\"/></svg>", "paperclip": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M209.66,122.34a8,8,0,0,1,0,11.32l-82.05,82a56,56,0,0,1-79.2-79.21L147.67,35.73a40,40,0,1,1,56.61,56.55L105,193A24,24,0,1,1,71,159L154.3,74.38A8,8,0,1,1,165.7,85.6L82.39,170.31a8,8,0,1,0,11.27,11.36L192.93,81A24,24,0,1,0,159,47L59.76,147.68a40,40,0,1,0,56.53,56.62l82.06-82A8,8,0,0,1,209.66,122.34Z\"/></svg>", "map-pin": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,64a40,40,0,1,0,40,40A40,40,0,0,0,128,64Zm0,64a24,24,0,1,1,24-24A24,24,0,0,1,128,128Zm0-112a88.1,88.1,0,0,0-88,88c0,31.4,14.51,64.68,42,96.25a254.19,254.19,0,0,0,41.45,38.3,8,8,0,0,0,9.18,0A254.19,254.19,0,0,0,174,200.25c27.45-31.57,42-64.85,42-96.25A88.1,88.1,0,0,0,128,16Zm0,206c-16.53-13-72-60.75-72-118a72,72,0,0,1,144,0C200,161.23,144.53,209,128,222Z\"/></svg>", "git-diff": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M112,152a8,8,0,0,0-8,8v28.69L66.34,151A8,8,0,0,1,64,145.37V95a32,32,0,1,0-16,0v50.38a23.85,23.85,0,0,0,7,17L92.69,200H64a8,8,0,0,0,0,16h48a8,8,0,0,0,8-8V160A8,8,0,0,0,112,152ZM40,64A16,16,0,1,1,56,80,16,16,0,0,1,40,64Zm168,97V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z\"/></svg>", "info": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm16-40a8,8,0,0,1-8,8,16,16,0,0,1-16-16V128a8,8,0,0,1,0-16,16,16,0,0,1,16,16v40A8,8,0,0,1,144,176ZM112,84a12,12,0,1,1,12,12A12,12,0,0,1,112,84Z\"/></svg>", "x": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z\"/></svg>"};
ICONS["pencil-simple"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M227.31,73.37,182.63,28.68a16,16,0,0,0-22.63,0L36.69,152A15.86,15.86,0,0,0,32,163.31V208a16,16,0,0,0,16,16H92.69A15.86,15.86,0,0,0,104,219.31L227.31,96a16,16,0,0,0,0-22.63ZM92.69,208H48V163.31l88-88L180.69,120ZM192,108.68,147.31,64l24-24L216,84.68Z"/></svg>';
ICONS["eye"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M247.31,124.76c-.35-.79-8.82-19.58-27.65-38.41C194.57,61.26,162.88,48,128,48S61.43,61.26,36.34,86.35C17.51,105.18,9,124,8.69,124.76a8,8,0,0,0,0,6.5c.35.79,8.82,19.57,27.65,38.4C61.43,194.74,93.12,208,128,208s66.57-13.26,91.66-38.34c18.83-18.83,27.3-37.61,27.65-38.4A8,8,0,0,0,247.31,124.76ZM128,192c-30.78,0-57.67-11.19-79.93-33.25A133.47,133.47,0,0,1,25,128,133.33,133.33,0,0,1,48.07,97.25C70.33,75.19,97.22,64,128,64s57.67,11.19,79.93,33.25A133.46,133.46,0,0,1,231.05,128C223.84,141.46,192.43,192,128,192Zm0-112a48,48,0,1,0,48,48A48.05,48.05,0,0,0,128,80Zm0,80a32,32,0,1,1,32-32A32,32,0,0,1,128,160Z"/></svg>';
const icon = (name) => ICONS[name] || "";
const EMOJI_LEAD = /^[\p{Extended_Pictographic}\u2190-\u21FF\u2300-\u23FF\u25A0-\u25FF\u2700-\u27BF\uFE0F\u200D]+\s*/u;  // emoji di awal teks dari server -> diganti ikon SVG
const ICON_X = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg>';
const ICON_TRASH = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,48H176V40a24,24,0,0,0-24-24H104A24,24,0,0,0,80,40v8H40a8,8,0,0,0,0,16h8V208a16,16,0,0,0,16,16H192a16,16,0,0,0,16-16V64h8a8,8,0,0,0,0-16ZM96,40a8,8,0,0,1,8-8h48a8,8,0,0,1,8,8v8H96Zm96,168H64V64H192ZM112,104v64a8,8,0,0,1-16,0V104a8,8,0,0,1,16,0Zm48,0v64a8,8,0,0,1-16,0V104a8,8,0,0,1,16,0Z"/></svg>';
const SESS_PAGE = 60;
let sessItems = [], sessLimit = SESS_PAGE, sessMore = false, sessLoading = false;  // sessLimit 0 = every conversation
async function loadSessions() {
  if (!sideOpen()) return false;
  const r = await post("sessions", { limit: sessLimit });
  if (!r || !Array.isArray(r.items)) return false;
  sessCurrent = r.current || ""; sessItems = r.items; sessMore = !!r.more;
  renderSessions();
  return true;
}
async function olderSessions(all) {  // the bottom of the list, or a title search that must cover every conversation
  if (sessLoading || !sessMore || !sideOpen()) return;
  const before = sessLimit, byKey = document.activeElement && document.activeElement.id === "sessolder", shown = sessItems.length;
  sessLoading = true; sessLimit = all ? 0 : sessLimit + SESS_PAGE;
  const ok = await loadSessions();
  sessLoading = false;
  if (!ok) { sessLimit = before; return; }  // the button stays for another try
  if (byKey) { const row = $("sessions").querySelectorAll(".sess .open")[shown]; if (row) row.focus({ preventScroll: true }); }
  watchOlder();
}
const olderSeen = new IntersectionObserver((es) => { if (es.some(e => e.isIntersecting)) olderSessions(); }, { root: $("sessions"), rootMargin: "200px" });
function watchOlder() {  // observing again also fires when the button is still in view after a page was added
  const b = $("sessolder");
  olderSeen.disconnect();
  if (b) olderSeen.observe(b);
}
function renderSessions() {
  const nav = $("sessions"), q = $("sesssearch").value.trim().toLowerCase();
  if (nav.querySelector(".rename")) return;  // sedang mengetik nama baru
  const at = nav.scrollTop, hadFocus = document.activeElement && document.activeElement.id === "sessolder";
  drawSessions(nav, q);
  nav.scrollTop = at;  // the list is drawn again after every turn: it stays where you scrolled to
  if (hadFocus && $("sessolder")) $("sessolder").focus({ preventScroll: true });
  if (q && sessMore) olderSessions(true);
  watchOlder();
}
function drawSessions(nav, q) {
  nav.textContent = "";
  const items = q ? sessItems.filter(it => it.title.toLowerCase().includes(q)) : sessItems;
  const hits = q && sessHitsFor.toLowerCase() === q ? sessHits : [];  // cocok di isi pesan (dicari server)
  if (!items.length && !hits.length) {
    nav.appendChild(mk("div", "sess-empty", q && sessMore ? t("Searching…", "Mencari…") : q ? t("No matching conversations.", "Tidak ada percakapan yang cocok.") : t("No conversations in this folder yet.", "Belum ada percakapan di folder ini.")));
    return;
  }
  const pins = q ? [] : items.filter(it => it.pinned);
  if (pins.length) { nav.appendChild(mk("div", "sess-group", t("Pinned", "Disematkan"))); pins.forEach(it => nav.appendChild(sessRow(it))); }
  let last = "";
  items.forEach(it => {
    if (!q && it.pinned) return;
    const g = q ? "" : sessGroup(it.ts);
    if (g && g !== last) { nav.appendChild(mk("div", "sess-group", g)); last = g; }
    nav.appendChild(sessRow(it));
  });
  if (sessMore && !q) {
    const b = mk("button", null, t("Show older conversations", "Tampilkan percakapan lama")); b.id = "sessolder"; b.type = "button";
    b.onclick = () => olderSessions();
    nav.appendChild(b);
  }
  if (hits.length) { nav.appendChild(mk("div", "sess-group", t("In messages", "Di isi pesan"))); hits.forEach(h => nav.appendChild(hitRow(h))); }
}
function sessGroup(ts) {  // Hari ini / Kemarin / 7 hari terakhir / Lebih lama
  if (!ts) return "";
  const d = new Date(), start = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() / 1000;
  if (ts >= start) return t("Today", "Hari ini");
  if (ts >= start - 86400) return t("Yesterday", "Kemarin");
  if (ts >= start - 6 * 86400) return t("Last 7 days", "7 hari terakhir");
  return t("Older", "Lebih lama");
}
function iconBtn(svg, tip, fn, cls) {
  const b = mk("button", "iconbtn" + (cls ? " " + cls : "")); b.type = "button"; b.innerHTML = svg;
  b.title = tip; b.setAttribute("aria-label", tip);
  b.onclick = (e) => { e.stopPropagation(); fn(); };
  return b;
}
function sessRow(it) {
  const cur = it.id === sessCurrent;
  const row = mk("div", "sess" + (cur ? " on" : ""));
  const open = mk("button", "open"); open.type = "button"; open.title = it.title;
  open.appendChild(mk("span", "t", it.title));
  const live = !cur && st.slots.some(x => x.session === it.id);
  const when = mk("span", "w", it.when);
  if (it.branch) { when.appendChild(document.createTextNode(" · ")); when.insertAdjacentHTML("beforeend", ICON_BRANCH); when.appendChild(document.createTextNode(it.branch)); }
  if (live) when.appendChild(document.createTextNode(t(" · open", " · sedang terbuka")));
  open.appendChild(when);
  if (cur) open.setAttribute("aria-current", "true");
  open.onclick = () => { if (it.id !== sessCurrent) goConversation("/resume " + it.id, row); };
  const acts = mk("div", "acts");
  acts.appendChild(iconBtn(it.pinned ? ICON_STAR_ON : ICON_STAR, it.pinned ? t("Unpin", "Lepas sematan") : t("Pin to the top", "Sematkan di atas"),
    () => togglePin(it), it.pinned ? "pin on" : "pin"));
  acts.appendChild(iconBtn(ICON_EDIT, t("Rename", "Ganti nama"), () => startRename(row, it)));
  const del = iconBtn(ICON_TRASH, cur ? t("The open conversation can't be deleted", "Percakapan yang sedang dibuka tidak bisa dihapus") : t("Delete conversation", "Hapus percakapan"),
    () => deleteSession(it), "del");
  del.disabled = cur;
  acts.appendChild(del);
  row.append(open, acts);
  return row;
}
function startRename(row, it) {
  const inp = mk("input", "rename"); inp.value = it.title; inp.maxLength = 100; inp.setAttribute("aria-label", t("Conversation name", "Nama percakapan"));
  row.querySelector(".open").hidden = true; row.querySelector(".acts").hidden = true;
  row.prepend(inp); inp.focus(); inp.select();
  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const title = inp.value.trim();
    inp.remove();
    if (save && title && title !== it.title) {
      const r = await post("rename", { id: it.id, title });
      if (r.ok) { it.title = title; toast(t("Conversation renamed", "Nama percakapan diubah"), "ok"); } else toast(r.error || t("Could not rename", "Gagal mengganti nama"), "err");
    }
    renderSessions();
  };
  inp.onkeydown = (e) => {
    if (e.key === "Enter") { e.preventDefault(); finish(true); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
  };
  inp.onblur = () => finish(true);
}
async function deleteSession(it) {
  if (!confirm(t('Delete conversation "', 'Hapus percakapan "') + it.title
    + t('"?\n\nIt will be deleted permanently and can\'t be restored.', '"?\n\nPercakapan ini dihapus permanen dan tidak bisa dikembalikan.'))) return;
  const r = await post("delete", { id: it.id });
  if (r.ok) { draftWrite(it.id, ""); sessItems = sessItems.filter(x => x.id !== it.id); renderSessions(); toast(t("Conversation deleted", "Percakapan dihapus"), "ok"); }
  else toast(r.error || t("Could not delete", "Gagal menghapus"), "err");
}
function refreshSessions() { clearTimeout(sessTimer); sessTimer = setTimeout(loadSessions, 300); }
let switchTimer = null;
function switching(on) {  // umpan balik langsung saat pindah / mulai percakapan, sampai lembar barunya datang
  chat.classList.toggle("switching", on);
  clearTimeout(switchTimer);
  if (on) switchTimer = setTimeout(() => chat.classList.remove("switching"), 8000);
}
function chooseDialog(title, body, options) {  // [{value, label, note}] -> Promise<value | null> (Esc / Batal = null)
  const dlg = $("choice"), opts = $("choiceopts");
  $("choicetitle").textContent = title; $("choicebody").textContent = body || ""; $("choicebody").hidden = !body;
  opts.textContent = "";
  options.forEach(o => {
    const b = mk("button", o.primary ? "primary" : null); b.type = "submit"; b.value = o.value;
    b.appendChild(mk("span", null, o.label)); if (o.note) b.appendChild(mk("small", null, o.note));
    opts.appendChild(b);
  });
  return new Promise(resolve => {
    dlg.returnValue = "";
    dlg.onclose = () => { resolve(dlg.returnValue && dlg.returnValue !== "cancel" ? dlg.returnValue : null); };
    dlg.showModal();
  });
}
async function spawnConversation(resume) {
  let where = "same";
  if (!resume && st.isGit) {
    where = await chooseDialog(t("New conversation while Claude is working", "Percakapan baru selagi Claude bekerja"),
      t("The running conversation keeps going. If both will change files, a separate worktree prevents conflicts.",
        "Percakapan yang sedang berjalan tidak dihentikan. Kalau keduanya akan mengubah file, worktree terpisah mencegah bentrok."),
      [{ value: "same", label: t("In the same folder", "Di folder yang sama"), primary: true,
         note: t("Quick; good for questions or tasks that don't touch the same files", "Cepat; cocok untuk bertanya atau tugas yang tidak mengubah file yang sama") },
       { value: "worktree", label: t("In a separate worktree", "Di worktree terpisah"),
         note: t("Its own folder & branch (ccm/paralel-…); merge it later with /pr or git merge", "Folder & branch sendiri (ccm/paralel-…); gabungkan nanti lewat /pr atau git merge") },
       { value: "cancel", label: t("Cancel", "Batal") }]);
    if (!where) return;
  }
  if (where === "worktree") toast(t("Creating a worktree…", "Membuat worktree…"), "info");
  const want = resume ? { resume } : where === "worktree" ? { worktree: true } : {};
  let r = await post("spawn", want);
  if (r.confirm_setup) {  // setup commands come from a file in the repository: nothing runs before you say so
    const order = ["skip", "once", "trust"], opts = (r.options || []).slice().sort((a, b) => order.indexOf(a.value) - order.indexOf(b.value));
    const pick = await chooseDialog(t("Run the project's setup commands?", "Jalankan command setup proyek?"),
      r.question + "\n\n" + (r.commands || []).map(c => c.name + ": " + c.command).join("\n"), opts.concat([{ value: "cancel", label: t("Cancel", "Batal") }]));
    if (!pick) return;
    r = await post("spawn", Object.assign({ setup: pick }, want));
  }
  if (r.ok) {
    switchSlot(r.slot);
    toast(r.worktree ? t("New conversation in worktree ", "Percakapan baru di worktree ") + r.worktree + " (branch " + r.branch + ")"
      : resume ? t("Conversation opened alongside; the other one keeps running", "Percakapan dibuka berdampingan; yang tadi tetap berjalan")
      : t("New conversation opened; the other one keeps running", "Percakapan baru dibuka; yang tadi tetap berjalan"), "ok");
  } else toast(r.error || t("Couldn't open a new conversation", "Tidak bisa membuka percakapan baru"), "err");
}
function goConversation(cmd, item) {
  const resume = cmd.startsWith("/resume ") ? cmd.slice(8).trim() : "";
  const there = resume && st.slots.find(x => x.session === resume && x.id !== st.slot);  // (this one's entry can be a second old)
  if (there) { switchSlot(there.id); if (!sideWide()) setSide(false, false); return; }  // sudah terbuka di percakapan lain
  // An open question counts too: its card can be on the page before the next status says that Claude is busy.
  if (st.busy || st.asking || asks.size || st.tasks.length) {  // Claude sedang bekerja: buka percakapan paralel, jangan hentikan
    if (!sideWide()) setSide(false, false);
    spawnConversation(resume);
    return;
  }
  if (!guard(cmd.split(" ")[0])) return;
  if (item) { document.querySelectorAll("#sessions .sess.on").forEach(b => b.classList.remove("on")); item.classList.add("on"); }
  if (!st.busy) switching(true);  // saat Claude bekerja perintahnya antre, jadi layar belum berganti
  sendCmd(cmd).then(r => { if (refusal(r)) { switching(false); loadSessions(); } });  // tidak terkirim: layar tidak dibiarkan meredup
  if (!sideWide()) setSide(false, false);
}
function banner(text, kind, action) {  // action: [label, function] adds a button behind the text
  const b = $("banner");
  b.hidden = !text; b.textContent = text || ""; b.className = "banner" + (kind ? " " + kind : "");
  if (text && action) {
    const go = mk("button", "", action[0]); go.type = "button";
    go.onclick = () => { go.disabled = true; action[1](); };
    b.appendChild(go);
  }
}
function title() {
  const pre = asks.size ? ([...asks.values()].some(a => a.ev.kind === "questions") ? "❓ " : "🔐 ") : st.busy ? "⏳ " : "";
  document.title = pre + (st.name ? st.name + " · " : "") + "claude-code-mini";
}

// ---------- notifikasi: Claude selesai / minta izin saat tab tidak dilihat ----------
const ICON_BELL = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M221.8,175.94C216.25,166.38,208,139.33,208,104a80,80,0,1,0-160,0c0,35.34-8.26,62.38-13.81,71.94A16,16,0,0,0,48,200H88.81a40,40,0,0,0,78.38,0H208a16,16,0,0,0,13.8-24.06ZM128,216a24,24,0,0,1-22.62-16h45.24A24,24,0,0,1,128,216ZM48,184c7.7-13.24,16-43.92,16-80a64,64,0,1,1,128,0c0,36.05,8.28,66.73,16,80Z"/></svg>';
const ICON_BELL_OFF = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M53.92,34.62A8,8,0,1,0,42.08,45.38L58.82,63.8A79.59,79.59,0,0,0,48,104c0,35.34-8.26,62.38-13.81,71.94A16,16,0,0,0,48,200H88.8a40,40,0,0,0,78.4,0h15.44l19.44,21.38a8,8,0,1,0,11.84-10.76ZM128,216a24,24,0,0,1-22.62-16h45.24A24,24,0,0,1,128,216ZM48,184c7.7-13.24,16-43.92,16-80a63.65,63.65,0,0,1,6.26-27.62L168.09,184Zm166-4.73a8.13,8.13,0,0,1-2.93.55,8,8,0,0,1-7.44-5.08C196.35,156.19,192,129.75,192,104A64,64,0,0,0,96.43,48.31a8,8,0,0,1-7.9-13.91A80,80,0,0,1,208,104c0,35.35,8.05,58.59,10.52,64.88A8,8,0,0,1,214,179.25Z"/></svg>';
const notifyOn = () => { try { return localStorage.getItem("ccmini.notify") !== "0"; } catch (e) { return true; } };
let audioCtx = null;
function unlockAudio() {  // browser baru mengizinkan suara setelah ada klik / ketikan
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === "suspended") audioCtx.resume();
  } catch (e) { /* tanpa suara */ }
}
function chime() {  // dua nada pendek dan pelan
  if (!audioCtx) return;
  const t = audioCtx.currentTime;
  [880, 1320].forEach((f, i) => {
    const o = audioCtx.createOscillator(), g = audioCtx.createGain(), s0 = t + i * 0.13;
    o.type = "sine"; o.frequency.value = f;
    g.gain.setValueAtTime(0.0001, s0); g.gain.exponentialRampToValueAtTime(0.07, s0 + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, s0 + 0.26);
    o.connect(g); g.connect(audioCtx.destination); o.start(s0); o.stop(s0 + 0.3);
  });
}
function notify(head, body) {
  if (replaying) return;  // event lama yang diputar ulang saat tab (ter)sambung: bukan kejadian baru
  if (!notifyOn() || (!document.hidden && document.hasFocus())) return;  // sedang dilihat: tidak perlu
  chime();
  if ("Notification" in window && Notification.permission === "granted") {
    try {
      const n = new Notification(head, { body: body || "", tag: "claude-code-mini", icon: (document.querySelector('link[rel="icon"]') || {}).href });
      n.onclick = () => { window.focus(); n.close(); };
    } catch (e) { /* tidak didukung */ }
  }
}
function askNotify() {
  unlockAudio();
  if (notifyOn() && "Notification" in window && Notification.permission === "default") {
    try { Notification.requestPermission(); } catch (e) { /* tidak didukung */ }
  }
}
function notifyUI() {
  const b = $("notifybtn"), on = notifyOn();
  b.innerHTML = on ? ICON_BELL : ICON_BELL_OFF; b.classList.toggle("off", !on);
  b.title = t("Notifications + sound when Claude finishes or asks for permission (while this tab is in the background): ",
    "Notifikasi + bunyi saat Claude selesai atau minta izin (kalau tab ini tidak dilihat): ") + (on ? t("on", "aktif") : t("off", "mati"));
  b.setAttribute("aria-label", b.title); b.setAttribute("aria-pressed", on ? "true" : "false");
}

// ---------- lampiran: tombol 📎, seret ke jendela, tempel ----------
const pending = [];
function renderChips() {
  const c = $("chips");
  c.textContent = "";
  pending.forEach((a, i) => {
    const ch = mk("div", "chip" + (a.state === "busy" ? " busy" : a.state === "err" ? " err" : ""));
    if (a.url) { const im = mk("img"); im.src = a.url; im.alt = ""; ch.appendChild(im); }
    ch.appendChild(mk("span", "n", a.state === "busy" ? t("Uploading ", "Mengunggah ") + a.name + "…" : a.state === "err" ? a.name + ": " + a.error : a.name));
    const x = mk("button", null, "×"); x.type = "button"; x.title = t("Remove attachment", "Lepas lampiran"); x.setAttribute("aria-label", t("Remove ", "Lepas ") + a.name);
    x.onclick = () => { pending.splice(i, 1); if (a.url) URL.revokeObjectURL(a.url); renderChips(); };
    ch.appendChild(x);
    c.appendChild(ch);
  });
}
function addFiles(files) {
  [...files].forEach(f => {
    if (f.size > 25 * 1024 * 1024) {  // jangan memuat file raksasa ke memori hanya untuk ditolak server
      pending.push({ name: f.name || "file", state: "err", error: t("too large (max 25 MB)", "terlalu besar (maks 25 MB)"), url: "" }); renderChips();
      return;
    }
    const a = { name: f.name || t("image.png", "gambar.png"), state: "busy", url: (f.type || "").startsWith("image/") ? URL.createObjectURL(f) : "" };
    pending.push(a); renderChips();
    const rd = new FileReader();
    rd.onload = async () => {
      const r = await post("upload", { name: a.name, data: rd.result });
      if (r.ok) Object.assign(a, { state: "ok", path: r.path, name: r.name, image: r.image });
      else Object.assign(a, { state: "err", error: r.error || t("upload failed", "gagal diunggah") });
      renderChips();
    };
    rd.onerror = () => { Object.assign(a, { state: "err", error: t("can't be read", "tidak bisa dibaca") }); renderChips(); };
    rd.readAsDataURL(f);
  });
}

let lightboxOpener = null;
function closeLightbox() {
  $("lightbox").classList.remove("on");
  if (lightboxOpener && document.contains(lightboxOpener)) lightboxOpener.focus(); else backToBox();
  lightboxOpener = null;
}
function showImage(src, name) {
  lightboxOpener = document.activeElement;
  const lb = $("lightbox"), im = lb.querySelector("img");
  im.src = src; im.alt = name || ""; lb.classList.add("on"); lb.focus();
}
$("lightbox").onclick = closeLightbox;

// ---------- streaming: jawaban yang sedang ditulis ----------
function attachEdit(bubble, uuid) {  // "Edit dari sini": percakapan (dan file) kembali ke sebelum pesan ini
  if (!bubble || bubble.dataset.uuid) return;
  bubble.dataset.uuid = uuid;
  const row = mk("div", "uacts");
  const b = mk("button", "cpy edit"); b.type = "button"; b.dataset.tip = t("Edit from here", "Edit dari sini");
  b.setAttribute("aria-label", t("Edit from here: rewind the conversation to before this message, then change it",
    "Edit dari sini: kembalikan percakapan ke sebelum pesan ini, lalu ubah pesannya"));
  b.innerHTML = icon("pencil-simple"); b.onclick = () => sendCmd("/edit " + uuid);
  row.appendChild(b); bubble.after(row);
}
function speaker() {  // jawaban AI selalu ditandai: label "Claude" di awal tiap giliran Claude
  if (lastSpeaker === "claude") return;
  lastSpeaker = "claude";
  const s = mk("div", "speaker");
  s.innerHTML = LOGO_S;
  s.appendChild(document.createTextNode("Claude"));
  add(s);
}
function retryBtn(text) {
  const b = mk("button", "cpy retry"); b.type = "button";
  b.title = t("Resend the last request (e.g. if the answer wasn't quite right)", "Kirim ulang permintaan terakhir (mis. kalau jawabannya kurang pas)");
  b.dataset.tip = t("Retry", "Ulangi");
  b.setAttribute("aria-label", t("Retry the last request", "Ulangi permintaan terakhir"));
  b.innerHTML = icon("arrow-counter-clockwise"); b.appendChild(document.createTextNode(t("Retry", "Ulangi")));
  b.onclick = () => { b.remove(); sendCmd(text); };
  return b;
}
// ---------- formulas (KaTeX), Mermaid diagrams and HTML previews (ideas from jcode) ----------
let katexLoad = null;
function loadKatex() {  // one pinned file from the CDN, checked against its hash; loaded only when an answer has a formula
  if (window.katex) return Promise.resolve(window.katex);
  if (katexLoad) return katexLoad;
  const k = st.katex;
  if (!k) return Promise.reject(new Error("no katex"));
  katexLoad = new Promise((ok, fail) => {
    const css = document.createElement("link"); css.rel = "stylesheet"; css.href = k.css; css.integrity = k.css_sri; css.crossOrigin = "anonymous";
    document.head.appendChild(css);
    const s = document.createElement("script"); s.src = k.js; s.integrity = k.js_sri; s.crossOrigin = "anonymous";
    s.onload = () => window.katex ? ok(window.katex) : fail(new Error("katex"));
    s.onerror = () => { katexLoad = null; fail(new Error("katex")); };
    document.head.appendChild(s);
  });
  return katexLoad;
}
function renderMath(root) {
  const els = root.querySelectorAll(".math:not(.done)");
  if (!els.length) return;
  loadKatex().then(k => els.forEach(el => {
    const tex = el.textContent;
    try { k.render(tex, el, { displayMode: el.classList.contains("math-d"), throwOnError: false, output: "htmlAndMathml" }); el.classList.add("done"); el.title = tex; }
    catch (e) { /* the TeX source stays visible */ }
  })).catch(() => els.forEach(el => { el.title = t("Formula (the renderer couldn't be loaded; are you offline?)", "Rumus (penggambarnya tidak bisa dimuat; sedang offline?)"); }));
}
const isDark = () => (window.CCM_THEMES[document.documentElement.dataset.theme] || ["dark"])[0] === "dark";
let diagramsDark = null;  // the colours the diagrams on the page were drawn in
function repaintDiagrams() {  // a diagram is drawn for a dark or a light page: draw it again when the theme crosses over
  const dark = isDark();
  if (diagramsDark === null || dark === diagramsDark) return;
  diagramsDark = dark;
  document.querySelectorAll("iframe.pv.mermaid").forEach(async f => {
    const r = f._code ? await post("preview", { kind: "mermaid", code: f._code, dark }) : null;
    if (r && r.ok && dark === diagramsDark) f.src = r.url;
  });
}
function previewFrame(url, title, cls) {
  const f = mk("iframe", "pv" + (cls ? " " + cls : ""));
  f.setAttribute("sandbox", "allow-scripts"); f.setAttribute("referrerpolicy", "no-referrer");
  f.title = title; f.loading = "lazy"; f.src = url;
  return f;
}
window.addEventListener("message", (e) => {  // a preview frame says how tall it is (nothing else is read from it)
  if (!e.data || e.data.ccmPreview !== 1 || typeof e.data.h !== "number") return;
  const f = [...document.querySelectorAll("iframe.pv")].find(x => x.contentWindow === e.source);
  // exactly the content's height: a page that is 100% tall then reports the same height again (no growth loop)
  if (f) f.style.height = Math.min(Math.max(e.data.h, 32), f.classList.contains("html") ? 900 : 1600) + "px";
});
async function showPreview(kind, code, wrap, pre) {
  const dark = isDark(), r = await post("preview", { kind, code, dark });
  if (!r.ok) { toast(r.error || t("Couldn't show it", "Tidak bisa ditampilkan"), "err"); return null; }
  const f = previewFrame(r.url, kind === "html" ? t("Preview of the HTML", "Pratinjau HTML") : t("Diagram", "Diagram"), kind);
  if (kind === "mermaid") { f._code = code; diagramsDark = dark; }
  wrap.insertBefore(f, pre);
  return f;
}
// a code block that scrolls sideways can be scrolled with the keyboard too; the others are not an extra Tab stop
const codeScroll = window.ResizeObserver ? new ResizeObserver(list => list.forEach(({ target: el }) => {
  if (el.scrollWidth > el.clientWidth + 1) el.tabIndex = 0; else el.removeAttribute("tabindex");
})) : null;
function dressMarkdown(root) {  // rendered Markdown (answer, plan, file): links, copy + preview buttons on code blocks, formulas
  links(root);
  root.querySelectorAll("pre").forEach(pre => {
    const wrap = mk("div", "codewrap"), n = pre.dataset.copy;
    pre.replaceWith(wrap); wrap.appendChild(pre);
    wrap.appendChild(copyBtn(n ? t("Copy code · /copy ", "Salin kode · /copy ") + n : t("Copy code", "Salin kode"), () => codeText(pre)));
    codePreview(pre, wrap);
    if (codeScroll) codeScroll.observe(pre);
  });
  renderMath(root);
}
function codePreview(pre, wrap) {
  const code = pre.querySelector("code"), lang = code ? (code.className.match(/language-(\w+)/) || [])[1] : "";
  if (lang !== "mermaid" && lang !== "html") return;
  const src = codeText(pre);
  let frame = null, shown = lang === "mermaid";
  const b = mk("button", "cpy pvbtn"); b.type = "button";
  const paint = () => {
    const label = lang === "mermaid" ? (shown ? t("Code", "Kode") : t("Diagram", "Diagram")) : (shown ? t("Hide preview", "Tutup pratinjau") : t("Preview", "Pratinjau"));
    b.innerHTML = shown ? (lang === "mermaid" ? icon("file-text") : ICON_X) : icon("play"); b.appendChild(document.createTextNode(label));
    b.dataset.tip = lang === "html" ? t("Runs in a sealed frame: no network, no access to this page", "Jalan di bingkai tertutup: tanpa jaringan, tanpa akses ke halaman ini") : label;
    pre.hidden = lang === "mermaid" && shown && !!frame;
  };
  const show = async () => {
    if (!frame) frame = await showPreview(lang, src, wrap, pre);
    if (frame) frame.hidden = !shown;
    paint();
  };
  b.onclick = (e) => { e.stopPropagation(); shown = !shown; show(); };
  wrap.appendChild(b);
  if (shown && nearView) { shown = false; wrap._show = () => { if (!frame && !shown) { shown = true; show(); } }; nearView.observe(wrap); }
  paint();
  if (shown) show();
}
// Diagrams are drawn when they come near the screen: a long conversation doesn't load a renderer per diagram at once
const nearView = window.IntersectionObserver ? new IntersectionObserver(list => list.forEach(e => {
  if (e.isIntersecting) { nearView.unobserve(e.target); if (e.target._show) e.target._show(); }
}), { rootMargin: "800px 0px", scrollMargin: "800px 0px" }) : null;

// ---------- read answers aloud (the browser's own speech) ----------
function speakable(text) {
  return String(text || "").replace(/```[\s\S]*?```/g, " " + t("(code)", "(kode)") + " ").replace(/`([^`]*)`/g, "$1")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[#*_>|~]/g, " ").replace(/\s+/g, " ").trim();
}
function speechParts(text) {  // short pieces at sentence ends: Chrome goes silent in the middle of one long utterance
  const out = [];
  (text.match(/[^.!?]+[.!?]*\s*/g) || []).forEach(s => {
    while (s.length > 220) { const cut = s.lastIndexOf(" ", 220), at = cut > 60 ? cut : 220; out.push(s.slice(0, at)); s = s.slice(at); }
    if (out.length && out[out.length - 1].length + s.length <= 220) out[out.length - 1] += s; else out.push(s);
  });
  return out.map(x => x.trim()).filter(Boolean);
}
let speaking = null;  // { btn } of the answer being read
function stopSpeaking() {
  const was = speaking;
  speaking = null;
  if (window.speechSynthesis) window.speechSynthesis.cancel();
  if (was && was.btn) paintSpeak(was.btn, false);
}
function speak(text, btn) {
  const s = window.speechSynthesis;
  if (!s) return;
  stopSpeaking();
  const parts = speechParts(speakable(text)), me = speaking = { btn }, lang = LANG === "id" ? "id-ID" : "en-US";
  const voice = s.getVoices().find(x => x.lang && x.lang.toLowerCase().startsWith(lang.slice(0, 2)));
  if (btn) paintSpeak(btn, true);
  const next = (i) => {
    if (speaking !== me) return;  // stopped, or another answer took over
    if (i >= parts.length) { stopSpeaking(); return; }
    const u = new SpeechSynthesisUtterance(parts[i]);
    u.lang = lang; if (voice) u.voice = voice;
    u.onend = () => next(i + 1); u.onerror = () => { if (speaking === me) stopSpeaking(); };
    me.u = u;  // kept: a collected utterance never fires "end"
    s.speak(u);
  };
  next(0);
}
function paintSpeak(b, on) {
  b.innerHTML = icon(on ? "stop" : "speaker-high"); b.appendChild(document.createTextNode(on ? t("Stop", "Berhenti") : t("Listen", "Dengar")));
  b.setAttribute("aria-pressed", on ? "true" : "false");
}
function speakBtn(text) {
  const b = mk("button", "cpy wide"); b.type = "button";
  const tip = t("Read this answer aloud (again to stop) · /speak on reads every answer", "Bacakan jawaban ini (klik lagi untuk berhenti) · /speak on membacakan semua jawaban");
  b.dataset.tip = tip; b.setAttribute("aria-label", tip);
  paintSpeak(b, false);
  b.onclick = (e) => { e.stopPropagation(); if (speaking && speaking.btn === b) stopSpeaking(); else speak(text, b); };
  return b;
}

function dropDraft() { const d = chat.querySelector(".reply.draft"); if (d) d.remove(); }
function showUpdate(text) {
  if (!text) return;
  $("noticeText").textContent = "⬆ " + text;
  const c = $("noticeCopy"); c.textContent = "";
  c.appendChild(copyBtn(t("Copy command", "Salin perintah"), () => "claude-code-mini --update"));
  $("notice").hidden = false;
}

// ---------- kelompok langkah: kartu tool berturut-turut; yang sudah sukses diciutkan jadi satu baris ----------
let steps = null;  // kelompok yang masih menerima kartu (selama belum ada elemen lain sesudahnya)
const ICON_CARET = '<svg class="ic caret" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M181.66,133.66l-80,80a8,8,0,0,1-11.32-11.32L164.69,128,90.34,53.66a8,8,0,0,1,11.32-11.32l80,80A8,8,0,0,1,181.66,133.66Z"/></svg>';
function stepsGroup() {
  if (steps && steps.el === chat.lastElementChild) return steps;
  const el = mk("div", "steps open"), head = mk("button", "steps-head"), body = mk("div", "steps-body");
  head.type = "button"; head.setAttribute("aria-expanded", "true");
  head.innerHTML = ICON_CARET; head.appendChild(mk("span", "steps-sum"));
  head.onclick = () => { const o = !el.classList.contains("open"); el.classList.toggle("open", o); head.setAttribute("aria-expanded", o ? "true" : "false"); el.dataset.user = "1"; };
  el.append(head, body);
  const stick = nearBottom();
  place(el); lastLog = null;
  toBottom(stick);
  steps = { el, head, body, cards: [] };
  return steps;
}
function stepsSummary(g) {  // "3 langkah · Update ×2 · Bash" (+ "1 gagal" / "berjalan…")
  const counts = new Map();
  g.cards.forEach(c => counts.set(c.dataset.name, (counts.get(c.dataset.name) || 0) + 1));
  const names = [...counts].map(([n, k]) => n + (k > 1 ? " ×" + k : "")).join(" · ");
  const err = g.cards.filter(c => c.classList.contains("err")).length, run = g.cards.some(c => c.classList.contains("run"));
  let s = (g.cards.length === 1 ? names + (g.cards[0].dataset.sum ? " · " + g.cards[0].dataset.sum : "") : g.cards.length + t(" steps · ", " langkah · ") + names);
  if (err) s += " · " + err + t(" failed", " gagal");
  g.head.querySelector(".steps-sum").textContent = s;
  g.el.classList.toggle("err", !!err); g.el.classList.toggle("run", run);
  const open = g.el.classList.contains("open");
  g.head.title = run ? t("Running", "Sedang berjalan")
    : t(open ? "Click to hide the step details" : "Click to show the step details", "Klik untuk " + (open ? "menyembunyikan" : "melihat") + " rincian langkah");
}
function sealSteps() {  // ada elemen lain sesudah kelompok: ciutkan kalau semua langkahnya sukses
  const g = steps;
  if (!g) return;
  steps = null;
  stepsSummary(g);
  if (g.el.dataset.user) return;  // dibuka/ditutup sendiri oleh user: jangan diubah
  const ok = g.cards.every(c => !c.classList.contains("run") && !c.classList.contains("err"));
  g.el.classList.toggle("open", !ok); g.head.setAttribute("aria-expanded", ok ? "false" : "true");
}
function addTool(card) {
  const g = stepsGroup(), stick = nearBottom();
  g.body.appendChild(card); g.cards.push(card); stepsSummary(g);
  toBottom(stick);
}

// ---------- event dari claude-code-mini ----------
const H = {
  user(ev) {  // lampiran tampil sebagai label kecil, bukan daftar path
    lastSpeaker = "user"; lastUserText = ev.text || "";
    chat.querySelectorAll(".retry, .retryrow").forEach(x => x.remove());  // giliran baru: tombol ulangi lama tidak relevan
    const d = mk("div", "user"), text = ev.text || "";
    const i = attIndex(text);
    if (i < 0) d.textContent = text;
    else {
      if (i > 0) d.appendChild(document.createTextNode(text.slice(0, i)));
      const att = mk("div", "att");
      text.slice(i).split("\n").filter(l => l.startsWith("- ")).forEach(l => {
        const img = IMG_MARK.test(l), path = l.slice(2).replace(IMG_MARK, "");
        const name = path.split(/[\\/]/).pop();
        const span = mk("span"); span.innerHTML = icon(img ? "image" : "file-text"); span.appendChild(document.createTextNode(name)); span.title = path;
        if (!img) { att.appendChild(span); return; }
        const im = mk("img"); im.alt = name; im.title = name + t(" (click to enlarge)", " (klik untuk memperbesar)"); im.loading = "lazy";
        im.src = "/upload?p=" + encodeURIComponent(path);
        im.onerror = () => im.replaceWith(span);  // file sudah dihapus / bukan lampiran tersimpan: label saja
        im.onclick = () => showImage(im.src, name);
        im.tabIndex = 0; im.setAttribute("role", "button"); im.setAttribute("aria-label", t("Enlarge image ", "Perbesar gambar ") + name);
        im.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); showImage(im.src, name); } };
        att.appendChild(im);
      });
      d.appendChild(att);
    }
    add(d);
    if (ev.uuid) attachEdit(d, ev.uuid);
    stuck = true; $("tobottom").hidden = true; readerActs = -Infinity;  // pesan sendiri selalu terlihat, walau layar sedang digulir ke atas
  },
  draft(ev) {  // teks yang sedang ditulis Claude; diganti jawaban final (event assistant)
    speaker();
    let d = chat.querySelector(".reply.draft");
    const stick = nearBottom();
    if (!d) { d = mk("div", "reply draft"); d.appendChild(mk("div", "md")); add(d); }
    d.firstChild.innerHTML = ev.html; links(d.firstChild);
    toBottom(stick);
  },
  update(ev) { showUpdate(ev.text); },
  checkpoint(ev) {  // uuid prompt yang baru tercatat -> gelembung terakhir yang cocok dapat tombol Edit
    const bubbles = [...chat.querySelectorAll(".user:not([data-uuid])")];
    const b = bubbles.reverse().find(x => (x.textContent || "").startsWith((ev.text || "").slice(0, 40))) || bubbles[0];
    attachEdit(b, ev.uuid);
  },
  prefill(ev) {  // /edit: the text of the message to change (an unsent one comes back from the drafts, not from the replay)
    if (replaying) return;
    input.value = ev.text || ""; autosize(); input.focus(); toast(t("Edit the message, then send it", "Ubah pesannya lalu kirim"), "pencil-simple");
  },
  speak(ev) { st.speak = !!ev.on; if (!ev.on) stopSpeaking(); },
  notice(ev) { if (!replaying) { toast(ev.text, "info"); notify(ev.text, st.name || "claude-code-mini"); announce(ev.text); } },
  models(ev) { st.models = ev.models || {}; st.modelInfo = ev.model_info || {}; selects(); },
  lang(ev) {  // the language was switched (from this tab or another): labels from the server + every text on the page
    LANG = ev.lang === "id" ? "id" : "en";
    if (ev.modes) st.modes = ev.modes;
    if (ev.efforts) st.efforts = ev.efforts;
    if (ev.models) st.models = ev.models;
    if (ev.model_info) st.modelInfo = ev.model_info;
    relabel();
  },
  reset(ev) {  // percakapan berganti: lembar baru, bukan lanjut di bawah percakapan sebelumnya
    draftConv = sessCurrent = ev.session || "";  // the history knows at once too: the conversation just left can be clicked again
    if (!replaying) useDraft(ev.kind !== "resume");  // text typed before "+ New" goes along to the new conversation
    switching(false); stopSpeaking();
    chat.textContent = ""; tools.clear(); asks.clear(); lastLog = null; steps = null; answers.length = 0; lastSpeaker = ""; lastUserText = "";
    if (ev.kind === "resume") {
      const ct = mk("div", "convtitle"); ct.appendChild(mk("span", null, ev.title || t("Previous conversation", "Percakapan sebelumnya"))); chat.appendChild(ct);
    } else chat.appendChild(emptyState());
    main.scrollTop = lastTop = 0; stuck = true;
    if (chat.animate) chat.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }],
      { duration: 240, easing: "ease-out" });
    title();
  },
  assistant(ev) {
    speaker();
    const box = mk("div", "reply"), d = mk("div", "md");
    d.innerHTML = ev.html; dressMarkdown(d);
    box.appendChild(d);
    if (ev.text) {
      answers.push(ev.text);
      const acts = mk("div", "acts");
      acts.appendChild(copyBtn(t("Copy answer · /copy", "Salin jawaban · /copy"), () => ev.text, t("Copy", "Salin")));
      const listen = window.speechSynthesis ? speakBtn(ev.text) : null;
      if (listen) acts.appendChild(listen);
      if (st.speak && !replaying) speak(ev.text, listen);
      if (lastUserText && !lastUserText.startsWith("/")) acts.appendChild(retryBtn(lastUserText));
      box.appendChild(acts);
    }
    add(box);
  },
  copy(ev) { copyText(ev.text).then(ok => toast(ok ? ev.what + t(" copied", " disalin") : COPY_FAILED(), ok ? "ok" : "err")); },
  thinking(ev) {
    speaker();
    const d = mk("details", "thinking");
    d.appendChild(mk("summary", null, t("✻ Thinking…", "✻ Berpikir…")));
    d.appendChild(mk("div", null, ev.text));
    add(d);
  },
  tool(ev) {
    if (!ev.nested) speaker();
    const card = mk("div", "tool run" + (ev.nested ? " nested" : ""));
    card.dataset.name = ev.name || ""; card.dataset.sum = (ev.summary || "").slice(0, 80);
    const head = mk("div", "head");
    head.appendChild(mk("span", "dot", "●"));
    head.appendChild(mk("span", "name", ev.name));
    if (ev.summary) head.appendChild(mk("span", "sum", ev.summary));
    if (ev.copy) head.appendChild(copyBtn(t("Copy command", "Salin command"), () => ev.copy));
    card.appendChild(head);
    if (ev.detail) {  // satu baris (mis. keterangan command) = teks biasa; beberapa baris (diff, kode) = monospace
      const pre = mk("pre", "detail"); pre.innerHTML = ev.detail;
      if (!pre.textContent.trim().includes("\n")) pre.classList.add("prose");
      card.appendChild(pre);
    }
    tools.set(ev.id, card);
    addTool(card);
  },
  tool_result(ev) {
    const box = mk("div", "result" + (ev.error ? " err" : ""));
    const out = mk("pre", null, ev.summary || "");
    if (!(ev.summary || "").includes("\n") && !ev.full) out.classList.add("prose");
    box.appendChild(out);
    if (ev.full) {
      const d = mk("details");
      d.appendChild(mk("summary", null, t("Show full output", "Lihat output lengkap")));
      d.appendChild(mk("pre", null, ev.full));
      box.appendChild(d);
    }
    const card = tools.get(ev.id);
    if (!card) { add(box); return; }
    const stick = nearBottom();
    card.classList.remove("run");
    if (ev.error) card.classList.add("err");
    card.appendChild(box);
    const g = card.closest(".steps");
    if (g) {
      if (steps && steps.el === g) stepsSummary(steps);
      else {  // kelompok sudah ditutup (hasil datang belakangan): perbarui ringkasannya
        const cards = [...g.querySelectorAll(":scope > .steps-body > .tool")];
        stepsSummary({ el: g, head: g.querySelector(".steps-head"), cards });
        if (ev.error && !g.dataset.user) { g.classList.add("open"); g.querySelector(".steps-head").setAttribute("aria-expanded", "true"); }
      }
    }
    toBottom(stick);
  },
  log(ev) {
    // akhir giliran: "✓ Selesai" lalu "  ·  4 langkah · … · biaya: $x · total sesi: $y" (bisa datang sebagai dua event);
    // server text in either language (English: "✓ Done" / "✓ Auto-response done", "12.3s", "cost: $x")
    const tmp = mk("div"); tmp.innerHTML = ev.html;
    const txt = tmp.textContent.trim();
    const head = /^(✓ (?:Selesai|Respons otomatis selesai|Done|Auto-response done))(?:\s+·\s+(.+))?$/s.exec(txt);
    const tail = !head && lastLog && lastLog.classList.contains("donestat") && !lastLog.dataset.full
      && lastLog === chat.lastElementChild && /^·\s+(.+)$/s.exec(txt);
    if (head || tail) {
      const row = head ? mk("div", "donestat") : lastLog;
      if (head) { row.appendChild(mk("span", "ok", head[1])); row.title = head[1]; add(row, true); }
      const stats = head ? head[2] : tail[1];
      if (stats) {
        const parts = stats.split(" · ").map(x => x.trim());
        const dur = parts.find(x => / detik$|^\d+(?:\.\d+)?s$/.test(x));
        const cost = (parts.find(x => /^(?:biaya|cost): /i.test(x)) || "").replace(/^(?:biaya|cost): /i, "");
        [dur, /^\$\d+(?:\.\d+)?$/.test(cost) ? fmtUsd(Number(cost.slice(1))) : cost].filter(Boolean).forEach(x => row.appendChild(mk("span", null, x)));
        row.title = row.title + " · " + parts.join(" · ");
        row.dataset.full = "1";
      }
      return;
    }
    if (lastLog && lastLog === chat.lastElementChild) {
      const stick = nearBottom();
      lastLog.insertAdjacentHTML("beforeend", ev.html);
      toBottom(stick);
      return;
    }
    const pre = mk("pre", "log");
    pre.innerHTML = ev.html;
    add(pre, true);
    if (/✗ (Berhenti|Terjadi error|Stopped|Error:)/.test(pre.textContent) && lastUserText && !replaying) {  // pemulihan: kirim ulang
      const row = mk("div", "retryrow"); row.appendChild(mk("span", null, t("This turn stopped because of an error.", "Giliran ini berhenti karena error.")));
      const b = mk("button"); b.type = "button"; b.innerHTML = icon("arrow-counter-clockwise");
      b.appendChild(document.createTextNode(t("Resend the last message", "Kirim ulang pesan terakhir")));
      const again = lastUserText; b.onclick = () => { row.remove(); sendCmd(again); };
      row.appendChild(b); add(row);
    }
  },
  ask(ev) {
    if (ev.kind === "questions") { questionsCard(ev); return; }
    notify(t("🔐 Claude needs permission", "🔐 Claude minta izin"), (st.name ? st.name + ": " : "") + (ev.title || t("a question is waiting for your answer", "pertanyaan menunggu jawaban")));
    const card = mk("div", "ask");
    const head = mk("div", "title"); head.id = "askt-" + ev.id;
    head.innerHTML = icon(ev.kind === "plan" ? "list-checks" : ev.kind === "choice" ? "question" : "lock-simple");
    head.appendChild(document.createTextNode((ev.title || "").replace(EMOJI_LEAD, "")));
    card.appendChild(head);
    card.setAttribute("role", "group"); card.setAttribute("aria-labelledby", head.id);
    if (!replaying) announce((ev.title || "").replace(EMOJI_LEAD, "") + t(". Choose with the up and down arrows, then press Enter.", ". Pilih dengan panah atas bawah lalu Enter."));
    if (ev.body) {
      const plan = ev.kind === "plan";
      const b = mk(plan ? "div" : "pre", "body" + (plan ? " md" : ""));
      b.innerHTML = ev.body;
      if (plan) dressMarkdown(b);
      card.appendChild(b);
    }
    const opts = mk("div", "opts");
    ev.options.forEach((o, i) => {
      const btn = mk("button");
      btn.dataset.value = o.value;
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.note) btn.appendChild(mk("small", null, "(" + o.note + ")"));
      btn.onclick = () => choose(ev.id, o);
      opts.appendChild(btn);
    });
    card.appendChild(opts);
    card.appendChild(mk("div", "keyhint", t("↑↓ move · Enter select · or press 1–", "↑↓ pindah · Enter pilih · atau tekan 1–") + ev.options.length));
    asks.set(ev.id, { card, ev });
    add(card);
    if (!input.value) opts.firstChild.focus({ preventScroll: true });
    title();
  },
  answered(ev) {
    const a = asks.get(ev.id);
    if (!a) return;
    asks.delete(ev.id);
    a.card.classList.add("done");
    if (a.ev.kind === "questions") {  // tandai pilihan yang terkirim (juga di tab lain / setelah reload)
      a.card.querySelectorAll(".q").forEach(qd => {
        const ans = (ev.answers || {})[qd.dataset.q];
        const picked = ans == null ? [] : ans.split(", ");
        qd.querySelectorAll(".opts button").forEach(b => b.classList.toggle("chosen", picked.includes(b.dataset.label)));
      });
    }
    a.card.querySelectorAll(".opts button").forEach(b => {
      b.disabled = true;
      if (b.dataset.value === String(ev.value)) b.classList.add("chosen");
    });
    const r = a.card.querySelector(".reason");
    if (r) r.remove();
    // the chosen option stays on the card, highlighted; the "→ answer" line is only added when it says more than that
    // (a typed reason, "Let Claude decide", an answer given in another tab)
    const shown = [...a.card.querySelectorAll(".opts button.chosen")].map(x => x.dataset.label || (x.querySelector("span:not(.tick)") || x).textContent);
    if (!shown.length || shown.join(" · ") !== ev.label) a.card.appendChild(mk("div", "answer", "→ " + ev.label));
    if (document.activeElement === document.body || a.card.contains(document.activeElement)) backToBox();
    title();
  },
  status(s) {
    // daftar riwayat diperbarui saat percakapan berganti (/clear, lanjutkan) atau giliran selesai (judul & urutan)
    if (s.session !== st.session || (st.busy && !s.busy)) refreshSessions();
    st.lastStatus = s;
    if (st.busy && !s.busy && !s.asking) { notify(t("✓ Claude is done", "✓ Claude selesai"), st.name || "claude-code-mini"); if (!replaying) announce(t("Claude is done", "Claude selesai")); }
    chat.setAttribute("aria-busy", s.busy && !s.asking ? "true" : "false");
    st.session = s.session;
    if (s.session && s.session !== draftConv) { draftConv = s.session; if (!replaying) useDraft(true); }  // a new conversation got its id
    const stuck = s.stuck ? s.stuck_n + " " + s.stuck : "";  // only this conversation stopped (e.g. its folder is gone)
    if (stuck !== (st.stuck || "")) {
      st.stuck = stuck;
      if (stuck) banner(s.stuck, "err", [t("Try again", "Coba lagi"), () => post("reopen")]); else banner("");
    }
    st.busy = s.busy; st.asking = s.asking; st.tasks = s.tasks || []; st.mode = s.mode; st.model = s.model; st.effort = s.effort || "";
    $("working").hidden = !(s.busy || s.asking);
    $("workingText").textContent = s.working || (s.asking ? t("Waiting for your answer…", "Menunggu jawabanmu…") : t("Claude is working…", "Claude bekerja…"));
    const rows = $("rows");
    rows.textContent = "";
    (s.pending || []).forEach(x => rows.appendChild(mk("div", null, t("⏳ Claude reads this after the current step: ", "⏳ dibaca Claude setelah langkah ini: ") + x)));
    (s.queued || []).forEach(x => rows.appendChild(mk("div", null, t("⏳ after this turn: ", "⏳ setelah giliran selesai: ") + x)));
    (s.tasks || []).forEach(x => rows.appendChild(mk("div", null, x)));
    selects();
    $("edits").textContent = s.edits || "";
    $("ctx").textContent = s.ctx == null ? "" : t("context ", "konteks ") + s.ctx + "%";
    $("ctx").style.setProperty("--pct", s.ctx == null ? 0 : Math.min(100, s.ctx));
    $("ctx").classList.toggle("high", s.ctx != null && s.ctx >= 80);
    st.isGit = !!s.is_git;
    $("ci").innerHTML = s.ci ? icon("eye") : ""; if (s.ci) $("ci").appendChild(document.createTextNode("CI " + s.ci));
    $("ci").classList.toggle("fail", !!s.ci && /gagal|fail/i.test(s.ci));
    $("limit").innerHTML = s.limit ? icon("warning-circle") : ""; if (s.limit) $("limit").appendChild(document.createTextNode(s.limit));
    $("cost").textContent = (s.cost || "") + (s.cost_all ? t(" · all ", " · semua ") + s.cost_all : "");
    $("cost").title = s.cost_all ? t("This conversation's cost · total of all open conversations (--budget applies to the total)",
      "Biaya percakapan ini · total semua percakapan yang terbuka (--budget berlaku untuk totalnya)") : t("This conversation's cost", "Biaya percakapan ini");
    $("goal").innerHTML = s.goal ? icon("target") : ""; if (s.goal) $("goal").appendChild(document.createTextNode(s.goal.replace(EMOJI_LEAD, "")));
    input.placeholder = s.busy ? t("Follow-up message (Claude reads it after the current step)…", "Pesan susulan (dibaca Claude setelah langkah ini)…")
      : t("Type a message…", "Ketik pesan…");
    keyHint();
    title();
  },
  fatal(ev) { banner(ev.text, "err"); },
  bye(ev) {
    if (ev && ev.closed) { const other = st.slots.find(x => x.id !== st.slot); if (other) { switchSlot(other.id); return; } }
    closed = true;
    if (es) es.close();
    banner(t("claude-code-mini has stopped. Run it again from the terminal to continue the conversation.",
      "claude-code-mini sudah berhenti. Jalankan lagi dari terminal untuk melanjutkan percakapan."), "err");
    connLabel("stopped");
    input.disabled = true; $("send").disabled = true; $("working").hidden = true;
  },
};

let helloSlot = "", spot = null;
function readingSpot() {  // the message at the top of the view, for a reader who scrolled up
  if (stuck) return null;
  const i = [...chat.children].findIndex(n => n.offsetTop + n.offsetHeight > main.scrollTop);
  return i < 0 ? null : { i, by: main.scrollTop - chat.children[i].offsetTop };
}
function backToSpot() {
  const n = spot && chat.children[spot.i];
  if (n) {
    main.style.scrollBehavior = "auto";
    main.scrollTop = n.offsetTop + spot.by; main.scrollTop = n.offsetTop + spot.by;  // twice: the first one gives skipped messages their real height
    main.style.scrollBehavior = ""; stuck = false; lastTop = main.scrollTop; $("tobottom").hidden = false;
  }
  spot = null;
}
function handle(ev) {
  if (ev.type === "hello") {
    spot = ev.slot && ev.slot === helloSlot ? readingSpot() : null;  // connected again: the conversation is drawn anew
    helloSlot = ev.slot || "";
    if (ev.slot) st.slot = ev.slot;
    try { sessionStorage.setItem("ccmini.slot", RUN + st.slot); } catch (e) { /* no storage */ }
    st.repo = ev.repo || ""; draftConv = "";
    LANG = ev.lang === "id" ? "id" : "en";  // before anything is drawn
    st.langs = ev.langs || st.langs;
    switching(false);
    chat.textContent = ""; chat.appendChild(emptyState());
    tools.clear(); asks.clear(); lastLog = null; steps = null; answers.length = 0; lastSeq = 0; replaying = true; lastSpeaker = ""; lastUserText = "";
    st.modes = ev.modes || {}; st.cycle = ev.cycle || []; st.models = ev.models || {}; st.efforts = ev.efforts || {};
    st.modelInfo = ev.model_info || {};
    st.name = ev.name || "";
    st.katex = ev.katex || null; st.speak = !!ev.speak;
    staticLabels();
    $("repo").innerHTML = icon("folder-simple"); $("repo").appendChild(document.createTextNode(ev.repo)); $("repo").title = ev.repo;
    showUpdate(ev.update);
    title();
    return;
  }
  if (ev.type === "ready") { replaying = false; useDraft(draftKey.startsWith("new:")); backToSpot(); return; }
  if (ev.type !== "status") grew = performance.now();
  if (ev.seq) { if (ev.seq <= lastSeq) return; lastSeq = ev.seq; }
  if (!["draft", "status", "update", "copy", "models", "lang"].includes(ev.type)) dropDraft();
  const f = H[ev.type];
  if (f) f(ev);
}

let connState = "connecting";
function connLabel(state) {  // status koneksi di footer (teksnya mengikuti bahasa)
  if (state) connState = state;
  const c = $("conn");
  c.textContent = { connecting: t("connecting…", "menyambung…"), connected: t("connected", "terhubung"),
    lost: t("disconnected", "terputus"), stopped: t("stopped", "berhenti") }[connState];
  c.classList.toggle("lost", connState === "lost" || connState === "stopped");
}
// A reload stays in the conversation this tab was showing (parallel conversations), as long as the app is the same run.
const RUN = TOKEN.slice(0, 8) + ":";
try { const was = sessionStorage.getItem("ccmini.slot") || ""; if (was.startsWith(RUN)) st.slot = was.slice(RUN.length); } catch (e) { /* no storage */ }
const LOST = () => t("Lost the connection to claude-code-mini — retrying…", "Koneksi ke claude-code-mini terputus — mencoba lagi…");
let heard = 0, retryTimer = null, wakeTimer = null;  // heard: when the server last said something
function connect() {
  clearTimeout(retryTimer);
  const src = es = new EventSource("/events?t=" + encodeURIComponent(TOKEN) + (st.slot ? "&s=" + encodeURIComponent(st.slot) : ""));
  heard = Date.now();
  es.onopen = () => { heard = Date.now(); connLabel("connected"); if (!closed) { banner(""); st.stuck = ""; } };
  es.onerror = () => {
    if (closed || src !== es) return;
    connLabel("lost");
    if (src.readyState !== 2) { banner(LOST(), "err"); return; }  // the browser tries again by itself
    post("slots").then(r => {  // the browser gave up: is it still the same claude-code-mini?
      if (closed || src !== es) return;
      if (r.status !== 403) { banner(LOST(), "err"); retryTimer = setTimeout(reconnect, 3000); return; }
      banner(t("Lost the connection to claude-code-mini and can't reconnect. If you restart claude-code-mini, open the new URL printed in the terminal.",
        "Koneksi ke claude-code-mini terputus dan tidak bisa disambung lagi. Kalau claude-code-mini dijalankan ulang, buka URL baru yang dicetak di terminal."), "err");
    });
  };
  es.onmessage = (e) => {
    heard = Date.now();
    let ev;
    try { ev = JSON.parse(e.data); } catch (err) { return; }
    if (ev.type === "ping") return;
    try { handle(ev); } catch (err) { console.error(err); }
  };
}
function reconnect() {
  if (closed) return;
  if (es) es.close();
  connect();
}
// A phone whose screen was off, or that went from Wi-Fi to mobile data, often keeps a dead connection that never reports an
// error: the page said "connected" and new answers never came. The server says something every 10 seconds (PING_EVERY),
// so silence means the connection is gone.
setInterval(() => {
  if (closed || document.hidden || !es || es.readyState === 2 || Date.now() - heard < 25000) return;
  connLabel("lost"); banner(LOST(), "err"); reconnect();
}, 5000);
function awake() {  // the page is looked at again, or the network is back: don't wait for the next check
  if (closed || document.hidden || !es) return;
  if (connState === "lost") { reconnect(); return; }
  const last = heard;
  post("alive");  // a living connection answers with a ping
  clearTimeout(wakeTimer);
  wakeTimer = setTimeout(() => { if (heard === last) reconnect(); }, 2000);
}
document.addEventListener("visibilitychange", awake);
window.addEventListener("online", awake);
window.addEventListener("pageshow", awake);

// ---------- AskUserQuestion: Claude bertanya pilihan ganda ----------
function questionsCard(ev) {
  notify(t("❓ Claude asks", "❓ Claude bertanya"), (st.name ? st.name + ": " : "") + ((ev.questions[0] || {}).question || ""));
  const card = mk("div", "ask questions");
  const qt = mk("div", "title"); qt.id = "askt-" + ev.id; qt.innerHTML = icon("question");
  qt.appendChild(document.createTextNode((ev.title || "").replace(EMOJI_LEAD, "")));
  card.appendChild(qt); card.setAttribute("role", "group"); card.setAttribute("aria-labelledby", qt.id);
  if (!replaying) announce(t("Claude asks: ", "Claude bertanya: ") + ((ev.questions || [])[0] || {}).question);
  const qs = ev.questions || [], single = qs.length === 1 && !qs[0].multi;
  const blocks = qs.map((q) => {
    const qd = mk("div", "q");
    qd.dataset.q = q.question;
    const head = mk("div", "qhead");
    if (q.header) head.appendChild(mk("span", "chip", q.header));
    head.appendChild(mk("strong", null, q.question));
    if (q.multi) head.appendChild(mk("span", "multi", t("pick one or more", "boleh pilih lebih dari satu")));
    qd.appendChild(head);
    const opts = mk("div", "opts");
    q.options.forEach((o, i) => {
      const btn = mk("button");
      btn.type = "button";
      btn.dataset.label = o.label; btn.setAttribute("aria-pressed", "false");
      btn.appendChild(mk("span", "tick", "✓"));
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.description) btn.appendChild(mk("small", null, o.description));
      btn.onclick = () => pick(qd, q, btn);
      opts.appendChild(btn);
    });
    qd.appendChild(opts);
    const other = mk("input", "other");
    other.placeholder = t("Other: type your own answer…", "Lainnya: ketik jawabanmu sendiri…");
    other.setAttribute("aria-label", t("Other answer for: ", "Jawaban lain untuk: ") + q.question);
    other.oninput = () => { if (!q.multi && other.value.trim()) opts.querySelectorAll("button").forEach(b => b.classList.remove("chosen")); refresh(); };
    other.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); if (ready()) submit(); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); other.value = ""; other.blur(); refresh(); }
    };
    qd.appendChild(other);
    card.appendChild(qd);
    return { qd, q, opts, other };
  });
  const actions = mk("div", "qactions");
  const send = mk("button", "primary", t("Send answer", "Kirim jawaban"));
  send.type = "button";
  const skip = mk("button", null, t("Let Claude decide", "Biarkan Claude memutuskan"));
  skip.type = "button";
  const hint = mk("span", "hint", "");
  card.appendChild(mk("div", "keyhint", t("↑↓ move · Enter/Space select · numbers 1–9 · Tab to the Send button", "↑↓ pindah · Enter/Spasi pilih · angka 1–9 · Tab ke tombol Kirim")));
  actions.append(send, skip, hint);
  card.appendChild(actions);
  const answerOf = (b) => {
    const picked = [...b.opts.querySelectorAll("button.chosen")].map(x => x.dataset.label);
    const own = b.other.value.trim();
    if (own) picked.push(own);
    return picked.join(", ");
  };
  const ready = () => blocks.every(b => answerOf(b));
  function refresh() {
    const left = blocks.filter(b => !answerOf(b)).length;
    send.disabled = left > 0;
    hint.textContent = left ? (qs.length > 1 ? left + t(" unanswered", " pertanyaan belum dijawab") : t("pick an answer first", "pilih jawaban dulu")) : "";
  }
  function submit() {
    if (!ready()) return;
    const answers = {};
    blocks.forEach(b => { answers[b.q.question] = answerOf(b); });
    post("answer", { id: ev.id, value: JSON.stringify(answers) });
  }
  function pick(qd, q, btn) {
    if (card.classList.contains("done")) return;
    const b = blocks.find(x => x.qd === qd);
    if (q.multi) btn.classList.toggle("chosen");
    else {
      b.opts.querySelectorAll("button").forEach(x => x.classList.toggle("chosen", x === btn));
      b.other.value = "";
    }
    b.opts.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x.classList.contains("chosen") ? "true" : "false"));
    refresh();
    if (single) { submit(); return; }
    if (!q.multi) {  // lanjut ke pertanyaan berikutnya yang belum dijawab
      const next = blocks.find(x => !answerOf(x));
      if (next) (next.opts.firstChild || next.other).focus({ preventScroll: true });
      else send.focus({ preventScroll: true });
    }
  }
  send.onclick = submit;
  skip.onclick = () => post("answer", { id: ev.id, value: "skip" });
  card.pickKey = (n) => {  // tombol 1-9: pilihan di pertanyaan pertama yang belum dijawab
    const b = blocks.find(x => !answerOf(x)) || blocks[blocks.length - 1];
    const btn = b && b.opts.children[n - 1];
    if (btn) btn.click();
  };
  refresh();
  asks.set(ev.id, { card, ev });
  add(card);
  if (!input.value && blocks[0]) (blocks[0].opts.firstChild || blocks[0].other).focus({ preventScroll: true });
  title();
}

// ---------- pertanyaan izin / pilihan ----------
function choose(id, o) {
  const a = asks.get(id);
  if (!a) return;
  if (o.value === "no" && a.ev.reason) {
    if (a.card.querySelector(".reason")) { a.card.querySelector(".reason input").focus(); return; }
    const row = mk("div", "reason");
    const inp = mk("input");
    inp.placeholder = a.ev.reason; inp.setAttribute("aria-label", a.ev.reason);
    const go = mk("button", "primary", t("Send", "Kirim"));
    const submit = () => post("answer", { id, value: "no", reason: inp.value.trim() });
    go.onclick = submit;
    inp.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); submit(); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); row.remove(); }
    };
    row.appendChild(inp); row.appendChild(go);
    a.card.appendChild(row);
    inp.focus();
    return;
  }
  post("answer", { id, value: o.value });
}

// ---------- kolom chat ----------
// ---------- drafts: text that isn't sent yet stays with its conversation, also after a reload ----------
// Kept in this browser only: {conversation id, or "new:<folder>:<slot>" before it has one: {t: text, at: time}}.
const DRAFT_DAYS = 30, DRAFT_MAX = 40;
let draftConv = "", draftKey = "", draftTimer = null, draftMem = {};  // draftKey "" = not known yet (page is loading)
const draftKeyNow = () => draftConv || "new:" + (st.repo || "") + ":" + (st.slot || "");
function draftsRead() {  // read again each time: another tab may have written its own
  try {
    const v = JSON.parse(localStorage.getItem("ccmini.drafts") || "{}");
    if (v && typeof v === "object" && !Array.isArray(v)) draftMem = v;
  } catch (e) { /* no storage: only in memory */ }
  return draftMem;
}
function draftWrite(key, text) {
  const all = draftsRead();
  if (text.trim()) all[key] = { t: text, at: Date.now() }; else if (key in all) delete all[key]; else return;
  const kept = Object.entries(all).filter(([, d]) => d && typeof d.t === "string" && d.at > Date.now() - DRAFT_DAYS * 864e5)
    .sort((a, b) => b[1].at - a[1].at).slice(0, DRAFT_MAX);
  draftMem = Object.fromEntries(kept);
  try { localStorage.setItem("ccmini.drafts", JSON.stringify(draftMem)); } catch (e) { /* full or no storage */ }
}
function saveDraft() {
  clearTimeout(draftTimer);
  if (draftKey) draftWrite(draftKey, histIdx >= 0 ? "" : input.value);  // a sent message called back with ↑ isn't a draft
}
function useDraft(carry) {  // the page now shows another conversation; carry = what is in the box goes along
  const key = draftKeyNow(), old = draftKey;
  if (key === old) return;
  saveDraft();
  draftKey = key;
  if (input.value.trim() && (carry || !old)) { if (old) draftWrite(old, ""); saveDraft(); return; }
  const d = draftsRead()[key];
  input.value = (d && d.t) || ""; histIdx = -1; autosize(); keyHint();
}
window.addEventListener("pagehide", saveDraft);

function autosize() {
  clearTimeout(draftTimer); draftTimer = setTimeout(saveDraft, 250);
  input.style.height = "auto";
  // tinggi pas dengan isi (tanpa +2), supaya tombol 40px di kiri-kanan berjarak sama ke tepi atas dan bawah
  const cap = (window.visualViewport ? Math.min(window.innerHeight, window.visualViewport.height) : window.innerHeight) * 0.4, h = input.scrollHeight;
  input.style.height = Math.min(h, cap) + "px";
  input.style.overflowY = h > cap ? "auto" : "hidden";
}
// ---------- phones: the on-screen keyboard ----------
// Chrome on Android makes the page smaller for its keyboard (interactive-widget in page.html). Safari and Firefox lay the
// keyboard over the page, and scroll the top bar away to show the message box. So the page gets the height that is really
// visible, and html.kb (keyboard open) leaves out the line of settings under the message box.
let tallest = 0, vvWidth = 0;
const keyboardOpen = () => document.documentElement.classList.contains("kb");
function fitKeyboard() {
  const v = window.visualViewport, root = document.documentElement;
  if (v.scale > 1.01) return;  // zoomed in with two fingers: leave the page alone
  if (v.width !== vvWidth) { vvWidth = v.width; tallest = 0; }  // the phone was turned
  tallest = Math.max(tallest, v.height, root.clientHeight);
  const open = touch() && tallest - v.height > 120;
  root.classList.toggle("kb", open);
  root.style.setProperty("--visible", open ? v.height + "px" : "");
  if (open && (v.offsetTop > 0 || window.scrollY > 0)) window.scrollTo(0, 0);
}
if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", fitKeyboard);
  window.visualViewport.addEventListener("scroll", fitKeyboard);
}

function guard(cmd) {
  const word = cmd.split(/\s/)[0].toLowerCase();
  if (["/clear", "/resume", "/exit", "/quit"].includes(word) && (st.busy || st.tasks.length))
    return confirm(t("Claude is still working or has background tasks; " + word + " will stop them. Continue?",
      "Claude masih bekerja atau ada tugas background; " + word + " akan menghentikannya. Lanjut?"));
  return true;
}
// baris petunjuk tombol di bawah kolom pesan: tampil untuk pengguna baru, hilang setelah beberapa pesan terkirim
const HINT_SENDS = 5;
function hintCount() { try { return Number(localStorage.getItem("ccmini.hintsends") || 0); } catch (e) { return HINT_SENDS; } }
function keyHint() { $("keyhint").hidden = st.busy || hintCount() >= HINT_SENDS || !!input.value; }
function send() {
  if (rec) rec.stop();  // dikte berhenti saat pesan dikirim
  let text = input.value.trim();
  if (pending.some(a => a.state === "busy")) { toast(t("One moment, attachments are still uploading…", "Tunggu sebentar, lampiran masih diunggah…")); return; }
  const files = pending.filter(a => a.state === "ok");
  if (!text && !files.length) return;
  askNotify();  // izin notifikasi diminta saat ada klik/ketikan (aturan browser)
  if (files.length) {
    if (/^[\/!]/.test(text) || (text.startsWith("#") && !text.startsWith("##"))) {
      toast(t("Attachments can't be sent with a /command, !command, or # note", "Lampiran tidak bisa dikirim bersama /perintah, !command, atau # catatan")); return;
    }
    text = (text || t("See the attached files.", "Lihat lampiran berikut.")) + "\n\n" + t(ATT_HEADS[0], ATT_HEADS[1]) + "\n"
      + files.map(a => "- " + a.path + (a.image ? t(" (image)", " (gambar)") : "")).join("\n");
    pending.forEach(a => { if (a.url) URL.revokeObjectURL(a.url); a.url = ""; });
    pending.length = 0; renderChips();
  } else {
    if (!guard(text)) return;
    if (copyCmd(text)) { sent.push(text); histIdx = -1; input.value = ""; autosize(); hideSugg(); return; }
  }
  const typed = input.value;
  post("send", { text }, 15).then(r => {  // a phone that just lost its network would keep the message for minutes, unseen
    const why = refusal(r);
    if (!why) return;
    // tidak sampai ke claude-code-mini, atau ditolak (mis. --budget habis): kembalikan ketikan dan lampirannya, jangan hilang diam-diam
    if (!input.value) { input.value = typed; autosize(); }
    if (files.length && !pending.length) { files.forEach(a => pending.push(a)); renderChips(); }
    keyHint();
    toast(t("Message not sent: " + why + ". Your text is back in the message box.",
      "Pesan tidak terkirim: " + why + ". Ketikanmu dikembalikan ke kolom pesan."), "err");
  });
  sent.push(text); histIdx = -1;
  input.value = ""; autosize(); hideSugg();
  try { localStorage.setItem("ccmini.hintsends", String(hintCount() + 1)); } catch (e) { /* tanpa storage */ }
  keyHint();
}
function runCmd(cmd) {
  if (cmd === "/exit") {
    const busy = st.busy || st.asking || st.tasks.length;
    if (!confirm(busy ? t("Claude is still working. Close claude-code-mini and stop its work?\n\nThe conversation stays saved and can be resumed later.",
                          "Claude masih bekerja. Tutup claude-code-mini dan hentikan pekerjaannya?\n\nPercakapan tetap tersimpan dan bisa dilanjutkan nanti.")
                      : t("Close claude-code-mini? The conversation stays saved and can be resumed later.",
                          "Tutup claude-code-mini? Percakapan tetap tersimpan dan bisa dilanjutkan nanti."))) return;
    sendCmd(cmd); return;
  }
  if (cmd === "/clear") { goConversation(cmd); return; }
  if (!guard(cmd)) return;
  sendCmd(cmd);
}
$("send").onclick = send;
$("stop").onclick = () => post("stop");
function pickSetting(action, body) {
  post(action, body).then(r => { if (r.ok === false) { toast(t("Couldn't change it: ", "Tidak bisa diganti: ") + (r.error || t("rejected", "ditolak")), "err"); selects(); } });
}
$("mode").onchange = (e) => pickSetting("mode", { mode: e.target.value });
$("model").onchange = (e) => pickSetting("model", { model: e.target.value });
$("effort").onchange = (e) => pickSetting("effort", { effort: e.target.value });

function selects() {
  const m = $("mode"), want = st.cycle.slice();
  if (st.mode && !want.includes(st.mode)) want.push(st.mode);
  if (m.dataset.sig !== want.join()) {
    m.textContent = "";
    want.forEach(k => { const o = mk("option", null, st.modes[k] || k); o.value = k; m.appendChild(o); });
    m.dataset.sig = want.join();
  }
  m.value = st.mode;
  m.classList.toggle("yolo", st.mode === "bypassPermissions");
  const md = $("model"), entries = Object.entries(st.models);
  if (st.model && !entries.some(([, v]) => v === st.model)) entries.push([st.model, st.model]);
  const sig = entries.map(e => e.join("=") + ((st.modelInfo || {})[e[1]] || {}).label).join();
  if (md.dataset.sig !== sig) {
    md.textContent = "";
    const older = mk("optgroup"); older.label = t("Previous versions", "Versi sebelumnya");
    entries.forEach(([k, v]) => {
      const info = (st.modelInfo || {})[v] || {};
      const o = mk("option", null, info.label || (k === v ? v : k + " · " + v)); o.value = v; o.title = k + " · " + v;
      (info.older ? older : md).appendChild(o);
    });
    if (older.children.length) md.appendChild(older);
    md.dataset.sig = sig;
  }
  md.value = st.model;
  md.title = t("Claude model: ", "Model Claude: ") + st.model;
  const ok = ((st.modelInfo || {})[st.model] || {}).efforts || [];  // level effort yang didukung model ini
  const ef = $("effort"), levels = Object.keys(st.efforts).filter(k => !k || !ok.length || ok.includes(k));
  if (st.effort && !levels.includes(st.effort)) levels.push(st.effort);
  if (ef.dataset.sig !== levels.join()) {
    ef.textContent = "";
    levels.forEach(k => { const o = mk("option", null, st.efforts[k] || k); o.value = k; ef.appendChild(o); });
    ef.dataset.sig = levels.join();
  }
  ef.value = st.effort;
  settingsChip();
}

// saran /perintah dan @path
let suggWord = "";  // the word the shown list is for
let suggSaid = false;  // daftar saran diumumkan ke pembaca layar sekali saat muncul, tidak di tiap ketukan
function hideSugg() { sugg.hidden = true; suggItems = []; suggSaid = false; input.removeAttribute("aria-activedescendant"); }
const LASTWORD = /(?<!\S)(?:\\ |\S)*$/;  // the word before the cursor; "\ " is a space inside a file name
function scheduleSugg() { clearTimeout(suggTimer); suggTimer = setTimeout(updateSugg, 90); }
async function updateSugg() {
  const before = input.value.slice(0, input.selectionStart);
  const word = (before.match(LASTWORD) || [""])[0];
  if (!((word.startsWith("/") && before.trimStart() === word) || word.startsWith("@"))) { hideSugg(); return; }
  const r = await post("complete", { text: before });
  if (input.value.slice(0, input.selectionStart) !== before) return;  // sudah berubah lagi
  suggItems = r.items || []; suggIdx = 0; suggWord = word;
  if (!suggItems.length) { hideSugg(); return; }
  sugg.textContent = "";
  let group = "";
  suggItems.forEach((it, i) => {
    if (it.group && it.group !== group) {
      const h = mk("div", "group", it.group); h.setAttribute("role", "presentation"); sugg.appendChild(h);
      group = it.group;
    }
    const d = mk("div", i === 0 ? "on" : null);
    d.id = "sugg-" + i; d.setAttribute("role", "option"); d.setAttribute("aria-selected", i === 0 ? "true" : "false");
    d.appendChild(mk("b", null, it.label));
    if (it.meta) { d.appendChild(mk("span", null, it.meta)); d.title = it.meta; }
    d.onmousedown = (e) => { e.preventDefault(); applySugg(it); };
    sugg.appendChild(d);
  });
  sugg.hidden = false; sugg.scrollTop = 0;
  input.setAttribute("aria-activedescendant", "sugg-0");
  if (!suggSaid) announce(t("Suggestions available: up and down arrows to move, Tab to accept, Escape to close",
    "Ada saran: panah atas bawah untuk pindah, Tab untuk memilih, Escape untuk menutup"));
  suggSaid = true;
}
function moveSugg(d) {
  suggIdx = (suggIdx + d + suggItems.length) % suggItems.length;
  const rows = [...sugg.querySelectorAll('[role="option"]')];
  rows.forEach((c, i) => { c.classList.toggle("on", i === suggIdx); c.setAttribute("aria-selected", i === suggIdx ? "true" : "false"); });
  input.setAttribute("aria-activedescendant", "sugg-" + suggIdx);
  if (suggIdx === 0) sugg.scrollTop = 0; else rows[suggIdx].scrollIntoView({ block: "nearest" });  // the first one with its heading
}
function applySugg(it) {
  const pos = input.selectionStart, before = input.value.slice(0, pos), after = input.value.slice(pos);
  const word = (before.match(LASTWORD) || [""])[0], start = before.length - word.length;
  input.value = before.slice(0, start) + it.value + after;
  const np = start + it.value.length;
  input.setSelectionRange(np, np);
  hideSugg(); autosize(); input.focus();
  if (it.value.endsWith("/") || it.value.endsWith("\\")) scheduleSugg();  // folder: lanjut ke isinya
}

input.addEventListener("input", () => { if (histIdx >= 0 && input.value !== sent[histIdx]) histIdx = -1; autosize(); scheduleSugg(); keyHint(); });
input.addEventListener("blur", () => setTimeout(hideSugg, 150));
input.addEventListener("keydown", (e) => {
  if (!sugg.hidden && suggItems.length) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); moveSugg(e.key === "ArrowDown" ? 1 : -1); return; }
    if (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey)) {
      const it = suggItems[suggIdx];
      const word = (input.value.slice(0, input.selectionStart).match(LASTWORD) || [""])[0];
      if (word !== suggWord && !it.label.startsWith(word)) hideSugg();  // saran sudah basi (ketikan lebih cepat dari jawabannya)
      else if (!(e.key === "Enter" && (word === it.label || word === it.alias))) { e.preventDefault(); applySugg(it); return; }
    }
    if (e.key === "Escape") { e.preventDefault(); hideSugg(); return; }
  }
  if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
    if (keyboardOpen()) return;  // an on-screen keyboard has no Shift+Enter: its Enter starts a new line, the arrow button sends
    e.preventDefault();
    if (e.isComposing || e.keyCode === 229) return;  // Enter untuk memilih kata di IME, bukan mengirim
    if (!e.repeat) send();
    return;
  }
  if (e.key === "Tab" && e.shiftKey) { e.preventDefault(); post("mode", { mode: "cycle" }); return; }
  if (e.key === "Escape") { if ((st.busy || st.asking) && !(sideOpen() && !sideWide())) { e.preventDefault(); post("stop"); } return; }
  if (e.key === "ArrowUp" && sent.length && (!input.value || (histIdx >= 0 && input.value === sent[histIdx]))) {
    e.preventDefault(); histIdx = histIdx < 0 ? sent.length - 1 : Math.max(0, histIdx - 1);
    input.value = sent[histIdx]; autosize();
  } else if (e.key === "ArrowDown" && histIdx >= 0 && input.selectionStart === input.value.length) {
    e.preventDefault(); histIdx += 1;
    input.value = histIdx < sent.length ? sent[histIdx] : ""; if (histIdx >= sent.length) histIdx = -1; autosize();
  }
});
document.addEventListener("keydown", (e) => {
  const t = e.target, typing = t === input || t.tagName === "INPUT" || t.tagName === "SELECT";
  // Escape closes the panel the focus is in; it only stops Claude when there is nothing to close
  if (e.key === "Escape" && !dialogOpen()) {
    if (chgOpen() && $("changes").contains(t)) { e.preventDefault(); setChanges(false); $("gitbtn").focus({ preventScroll: true }); return; }
    if (sideOpen() && !sideWide() && !t.closest(".rename")) { e.preventDefault(); setSide(false, false); $("sidetoggle").focus({ preventScroll: true }); return; }
  }
  if (typing) return;
  if (e.key === "Escape" && (st.busy || st.asking) && !dialogOpen()) { e.preventDefault(); post("stop"); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;  // Ctrl/⌘+2 = pindah tab browser, bukan jawaban izin
  if (/^[1-9]$/.test(e.key) && asks.size) {
    const a = [...asks.values()].pop();
    if (a.ev.kind === "questions") { e.preventDefault(); a.card.pickKey(Number(e.key)); return; }
    const o = a.ev.options[Number(e.key) - 1];
    if (o) { e.preventDefault(); choose(a.ev.id, o); }
    return;
  }
  if (e.key.length === 1 && e.key !== " " && t.tagName !== "BUTTON") input.focus();  // mengetik di mana saja -> kolom pesan
});

$("sidetoggle").onclick = () => setSide(!sideOpen(), true);
$("sidehide").onclick = () => setSide(false, true);
document.addEventListener("keydown", (e) => {  // Ctrl+B / ⌘B: tampilkan/sembunyikan sidebar (juga saat mengetik)
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "b") {
    e.preventDefault(); setSide(!sideOpen(), sideWide());
  }
});
$("sidenew").onclick = () => goConversation("/clear");
document.addEventListener("click", (e) => {  // layar sempit: sidebar menutupi halaman, klik di luarnya = tutup
  if (sideOpen() && !sideWide() && !$("side").contains(e.target) && !e.target.closest("#sidetoggle")) setSide(false, false);
});
{
  const savedOpen = () => { try { return localStorage.getItem("ccmini.side") !== "0"; } catch (e) { return true; } };
  document.body.classList.add("no-anim");
  setSide(sideWide() && savedOpen(), false);
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove("no-anim")));
  // jendela dilebarkan/disempitkan: lebar = sidebar mengikuti pilihan terakhir, sempit = ditutup (jadi overlay)
  window.matchMedia("(min-width: 860px)").addEventListener("change", (e) => setSide(e.matches && savedOpen(), false));
}

$("sesssearch").addEventListener("input", renderSessions);
$("sesssearch").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); e.target.value = ""; renderSessions(); }
});
$("notifybtn").onclick = () => {
  try { localStorage.setItem("ccmini.notify", notifyOn() ? "0" : "1"); } catch (e) { /* tanpa storage */ }
  notifyUI(); askNotify();
  toast(notifyOn() ? t("Notifications on (while this tab is in the background)", "Notifikasi aktif (saat tab ini tidak dilihat)")
    : t("Notifications off", "Notifikasi mati"), "info");
};
notifyUI();
document.addEventListener("pointerdown", unlockAudio, { once: true });
$("noticeClose").onclick = () => { $("notice").hidden = true; };
$("attach").onclick = () => $("fileinput").click();
$("fileinput").onchange = (e) => { addFiles(e.target.files); e.target.value = ""; input.focus(); };
document.addEventListener("paste", (e) => {
  const cd = e.clipboardData, plain = cd ? cd.getData("text/plain") : "";
  const fs = plain.trim() ? [] : [...((cd && cd.files) || [])];  // teks + gambar sekaligus (Excel, Numbers): pakai teksnya
  if (fs.length) {  // gambar/screenshot/file di clipboard: jadi lampiran, di mana pun kursor berada
    e.preventDefault(); addFiles(fs); input.focus();
    const img = (fs[0].type || "").startsWith("image/");
    toast(t(fs.length > 1 ? fs.length + " files pasted as attachments" : (img ? "Image" : "File") + " pasted as an attachment",
      (fs.length > 1 ? fs.length + " file" : img ? "Gambar" : "File") + " ditempel sebagai lampiran"), "paperclip");
    return;
  }
  const tg = e.target, typing = tg === input || tg.tagName === "INPUT" || tg.tagName === "TEXTAREA" || tg.tagName === "SELECT";
  const text = cd ? cd.getData("text/plain") : "";
  if (text.length >= BIG_PASTE && (tg === input || !typing) && !pasteInline) {  // tempelan raksasa: jadi lampiran .txt
    e.preventDefault(); pasteSeq++;
    addFiles([new File([text], t("paste-", "tempelan-") + pasteSeq + ".txt", { type: "text/plain" })]); input.focus();
    const kb = Math.round(text.length / 1024);
    toast(t("Long text (" + kb + " KB) attached as a file · Ctrl+Shift+V = paste inline",
      "Teks panjang (" + kb + " KB) dilampirkan sebagai file · Ctrl+Shift+V = tempel langsung"), "paperclip");
    return;
  }
  if (!typing && text) {  // tempel teks saat fokus di luar kolom pesan: masuk ke kolom pesan
    e.preventDefault(); input.focus();
    input.setRangeText(text, input.selectionStart, input.selectionEnd, "end"); autosize();
  }
});
document.addEventListener("keydown", (e) => {
  if (!$("lightbox").classList.contains("on")) return;
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeLightbox(); }
  else if (e.key === "Tab") { e.preventDefault(); $("lightbox").focus(); }  // dialog: fokus tetap di dalam
}, true);
{
  let depth = 0;
  const hasFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  window.addEventListener("dragenter", (e) => { if (hasFiles(e)) { e.preventDefault(); depth++; document.body.classList.add("dragging"); } });
  window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; document.body.classList.remove("dragging"); } });
  window.addEventListener("drop", (e) => {
    depth = 0; document.body.classList.remove("dragging");
    if (!hasFiles(e) || !e.dataTransfer.files.length) return;
    e.preventDefault(); addFiles(e.dataTransfer.files); input.focus();
  });
}

// ---------- panel Perubahan: diff per giliran / belum masuk commit / branch + commit & PR (diadopsi dari T3 Code) ----------
const chg = { view: "turn", seq: 0, shown: "", hidSide: false, hasTurn: false, git: "" };
function chgOpen() { return document.body.classList.contains("chg-open"); }
function setChanges(open, view) {
  if (view) chg.view = view;
  if (open && innerWidth < 1400 && sideOpen()) { chg.hidSide = sideWide(); setSide(false, false); }  // layar sedang: beri ruang untuk chat + diff
  else if (!open && chg.hidSide) { chg.hidSide = false; if (sideWide() && !sideOpen()) setSide(true, false); }  // dan kembalikan setelahnya
  document.body.classList.toggle("chg-open", open);
  $("gitbtn").setAttribute("aria-pressed", open ? "true" : "false");
  $("changes").inert = !open; $("changes").setAttribute("aria-hidden", open ? "false" : "true");
  if (open) loadChanges();
}
function diffBody(path, text, canDiscard) {  // satu file: baris berwarna + nomor baris baru yang bisa diklik
  const box = mk("div", "dl");
  let newNo = 0, oldNo = 0, hunkNo = 0;
  text.replace(/\n$/, "").split("\n").forEach(line => {
    // header lines only stand before the first hunk: inside one, "--- x" is a removed line that starts with "-- " (an SQL comment)
    if (!hunkNo && /^(diff --git|index |--- |\+\+\+ |new file|deleted file|old mode|new mode|similarity|dissimilarity|rename |copy |Binary files)/.test(line)) {
      if (line.startsWith("Binary files")) { const d = mk("div", "h"); d.appendChild(mk("span", "n", "")); d.appendChild(mk("span", "c", t("(binary file)", "(file biner)"))); box.appendChild(d); }
      return;
    }
    const row = mk("div"), n = mk("span", "n"), c = mk("span", "c", line || " ");
    const hm = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);
    let hk = null;
    if (hm) {
      oldNo = +hm[1]; newNo = +hm[2]; row.className = "h";
      const no = hunkNo++;
      if (canDiscard) {  // tolak satu potongan perubahan saja
        hk = mk("button", "hk", t("Discard", "Buang")); hk.type = "button";
        hk.title = t("Discard this part of the change", "Buang bagian perubahan ini"); hk.onclick = () => discardChange(path, no);
      }
    }
    else if (line.startsWith("+")) { row.className = "a"; n.textContent = newNo; n.dataset.ln = newNo++; }
    else if (line.startsWith("-")) { row.className = "r"; n.textContent = oldNo++; n.dataset.old = "1"; }
    else if (line.startsWith("\\")) { /* \ No newline at end of file */ }
    else { n.textContent = newNo; n.dataset.ln = newNo++; oldNo++; }
    if (n.dataset.ln) {
      n.title = t("Reference ", "Rujuk ") + path + ":" + n.dataset.ln + t(" in your message", " di pesan");
      n.onclick = () => insertRef(path + ":" + n.dataset.ln);
    }
    row.appendChild(n); if (hk) row.appendChild(hk); row.appendChild(c); box.appendChild(row);
  });
  lineNav(box);
  return box;
}
function insertRef(ref) {  // seperti komentar review inline T3 Code: rujukan baris masuk ke kolom pesan
  const s = input.selectionStart, before = input.value.slice(0, s);
  const tok = (before && !/\s$/.test(before) ? " " : "") + "`" + ref + "` ";
  input.setRangeText(tok, s, input.selectionEnd, "end"); autosize(); input.focus();
  toast(ref + t(" referenced in your message", " dirujuk di pesan"), "map-pin");
}
function splitDiff(text, files) {  // urutan diff git = urutan numstat (sama-sama urut path)
  const parts = (text || "").split(/\n(?=diff --git )/).filter(p => p.trim());
  const map = new Map();
  if (parts.length === files.length) files.forEach((f, i) => map.set(f.path, parts[i]));
  else parts.forEach(p => { const f = files.find(f => p.includes(" b/" + f.path + "\n") || p.includes(" b/" + f.path)); if (f && !map.has(f.path)) map.set(f.path, p); });
  return map;
}
async function loadChanges() {
  if (!chgOpen()) return;
  const seq = ++chg.seq, view = chg.view;  // a newer request (another tab of the panel, the end of a turn) replaces this one
  document.querySelectorAll(".chg-tabs button").forEach(b => { const on = b.dataset.view === chg.view; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); b.tabIndex = on ? 0 : -1; });
  const list = $("chglist"), sum = $("chgsum");
  sum.textContent = t("loading…", "memuat…");
  if (!list.children.length || list.querySelector(".chg-empty")) { list.textContent = ""; const sk = mk("div", "chg-loading"); for (let k = 0; k < 3; k++) sk.appendChild(mk("div")); list.appendChild(sk); }
  const r = await post("changes", { view });
  if (seq !== chg.seq) return;
  // reloading the same view (a turn ended, a file was discarded): files stay open or closed and the list keeps its place
  const key = st.slot + "/" + view, same = chg.shown === key, top = list.scrollTop;
  const was = new Map(same ? [...list.querySelectorAll("details.df")].map(d => [d.dataset.path, d.open]) : []);
  chg.shown = key;
  list.textContent = "";
  chg.files = r.ok ? r.files : [];
  [...chg.off].forEach(x => { if (chg.view === "uncommitted" && !chg.files.some(f => f.path === x)) chg.off.delete(x); });
  commitLabel();
  if (!r.ok) { sum.textContent = ""; if (r.branch) { sum.insertAdjacentHTML("beforeend", ICON_BRANCH); sum.appendChild(document.createTextNode(r.branch)); } list.appendChild(mk("div", "chg-empty", r.error || t("Couldn't read the changes.", "Tidak bisa membaca perubahan."))); return; }
  sum.textContent = "";
  if (r.branch) sum.insertAdjacentHTML("beforeend", ICON_BRANCH);
  sum.appendChild(document.createTextNode((r.branch ? r.branch + " · " : "") + r.label + " · "));
  const cnt = mk("span", "cnt", r.files.length + t(r.files.length === 1 ? " file " : " files ", " file "));  // "1 file +3 −0" never splits across lines
  cnt.appendChild(mk("span", "add", "+" + r.add)); cnt.appendChild(document.createTextNode(" "));
  cnt.appendChild(mk("span", "del", "−" + r.del));
  sum.appendChild(cnt);
  if (!r.files.length) { list.appendChild(mk("div", "chg-empty", t("No changes.", "Tidak ada perubahan."))); return; }
  const parts = splitDiff(r.diff, r.files);
  r.files.forEach((f, i) => {
    const d = mk("details", "df"), s = mk("summary");
    d.dataset.path = f.path;
    s.appendChild(mk("span", "st " + f.status, f.status));
    const p = mk("span", "p", f.path); p.title = f.path; s.appendChild(p);
    if (f.binary) s.appendChild(mk("span", "del", t("binary", "biner")));
    else { s.appendChild(mk("span", "add", "+" + f.add)); s.appendChild(mk("span", "del", "−" + f.del)); }
    d.appendChild(s);
    d.open = was.has(f.path) ? was.get(f.path) : r.files.length <= 8 || i === 0;
    let filled = false;
    const fill = () => { if (filled) return; filled = true; d.appendChild(diffBody(f.path, parts.get(f.path) || "", chg.view !== "branch")); };
    if (d.open) fill();
    d.addEventListener("toggle", () => { if (d.open) fill(); });
    const row = mk("div", "dfw");  // the tick box and the buttons stand next to the <summary>, not inside it (nested controls confuse screen readers)
    row.appendChild(d); fileTools(f, row);
    list.appendChild(row);
  });
  if (r.truncated) list.appendChild(mk("div", "chg-empty", t("… the diff is too large and was cut. Narrow it down with /diff <file>.", "… diff terlalu besar, sebagian dipotong. Persempit dengan /diff <file>.")));
  list.scrollTop = same ? top : 0;
}
document.querySelectorAll(".chg-tabs button").forEach(b => b.onclick = () => { chg.view = b.dataset.view; loadChanges(); });
$("gitbtn").onclick = () => setChanges(!chgOpen(), chgOpen() ? null : (chg.hasTurn ? "turn" : "uncommitted"));
$("chgclose").onclick = () => setChanges(false);
$("scrim").onclick = () => { if (chgOpen()) setChanges(false); };  // narrow screens: tap outside the panel = close (the history panel closes the same way)
$("skip").onclick = (e) => { e.preventDefault(); input.focus(); };
$("chgrefresh").onclick = () => loadChanges();
$("chgpr").onclick = () => { if (confirm(t("Push this branch to GitHub and open a pull request? (You'll still be asked to approve the title & description first.)",
  "Push branch ini ke GitHub dan buat pull request? (Kamu tetap diminta menyetujui judul & deskripsinya dulu.)"))) sendCmd("/pr"); };
$("chgask").onclick = () => {
  const what = { turn: t("the changes from the last turn", "perubahan dari giliran terakhir"), uncommitted: t("all uncommitted changes", "semua perubahan yang belum masuk commit"),
    branch: t("all changes on this branch compared with main", "seluruh perubahan di branch ini dibanding main") }[chg.view];
  sendCmd("Review " + what + t(" (use git diff). Look for bugs, edge cases, and things to clean up; don't change any files yet, just report what you find.",
    " (pakai git diff). Cari bug, edge case, dan hal yang perlu dirapikan; jangan ubah file dulu, laporkan temuannya."));
};
document.addEventListener("keydown", (e) => {  // Ctrl+Shift+G: panel Perubahan · Esc: tutup panel
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey && e.key.toLowerCase() === "g" && !$("gitbtn").hidden) {
    e.preventDefault(); setChanges(!chgOpen(), chgOpen() ? null : (chg.hasTurn ? "turn" : "uncommitted"));
  }
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "v") { pasteInline = true; setTimeout(() => { pasteInline = false; }, 400); }
  if (e.key === "Escape" && chgOpen() && !st.busy && !st.asking && !asks.size && !dialogOpen()) { setChanges(false); }
});
H.changes = (ev) => {  // kartu "N file berubah" di bawah jawaban giliran itu
  chg.hasTurn = true;
  const card = mk("div", "changes-card");
  const lead = mk("span", "lead"); lead.innerHTML = icon("git-diff"); lead.appendChild(document.createTextNode(ev.files.length + t(ev.files.length === 1 ? " file changed" : " files changed", " file berubah")));
  card.appendChild(lead);
  card.appendChild(mk("span", "add", "+" + ev.add)); card.appendChild(mk("span", "del", "−" + ev.del));
  const names = mk("span", "files", ev.files.map(f => f.path).join(", ")); names.title = ev.files.map(f => f.status + " " + f.path).join("\n");
  card.appendChild(names);
  const b = mk("button", null, t("View changes", "Lihat perubahan")); b.onclick = () => setChanges(true, "turn"); card.appendChild(b);
  const c = mk("button", null, "Commit"); c.title = t("Commit all changes (/commit)", "Commit semua perubahan (/commit)"); c.onclick = () => sendCmd("/commit"); card.appendChild(c);
  // it arrives a moment after the turn: when the next message is already there, the card still goes under its own turn
  const done = [...chat.querySelectorAll(":scope > .donestat")].pop(), later = chat.querySelectorAll(":scope > .user");
  if (done && later.length && done.compareDocumentPosition(later[later.length - 1]) & Node.DOCUMENT_POSITION_FOLLOWING) done.after(card);
  else add(card);
  if (!replaying && chgOpen()) loadChanges();
};
H.open_changes = (ev) => { if (!replaying) setChanges(true, ev.view || "uncommitted"); };
{
  const baseStatus = H.status;
  H.status = (s) => {
    baseStatus(s);
    const g = s.git || "";
    $("gitbtn").hidden = !s.is_git;
    if (g !== chg.git) {
      chg.git = g;
      const m = /^⎇?\s*(.*?)\s*(?:±(\d+))?$/.exec(g) || [], br = m[1] || "", n = m[2] ? Number(m[2]) : 0;
      $("gittext").textContent = br || t("Changes", "Perubahan");  // ikon cabang sudah ada di tombol
      const cnt = $("gitcount"); cnt.hidden = !n; cnt.textContent = n ? n + t(" changed", " berubah") : "";
      $("gitbtn").classList.toggle("dirty", !!n);
      $("gitbtn").title = (br ? "Branch " + br + " · " : "") + (n ? n + t(n === 1 ? " file changed, not committed" : " files changed, not committed", " file berubah, belum di-commit")
        : t("no uncommitted changes", "tidak ada perubahan yang belum di-commit"))
        + t(" · click to see the diff, commit, or create a PR (Ctrl+Shift+G)", " · klik untuk melihat diff, commit, atau buat PR (Ctrl+Shift+G)");
      if (chgOpen() && !st.busy) loadChanges();
    }
  };
}
// ---------- dashboard biaya (/cost): data dari catatan lokal usage.jsonl ----------
const fmtUsd = (v) => v > 0 && v < 0.01 ? "<$0.01" : "$" + (v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2));
const fmtDay = (d) => { const [, m, dd] = d.split("-").map(Number);
  return dd + " " + (LANG === "id" ? ["Jan","Feb","Mar","Apr","Mei","Jun","Jul","Agu","Sep","Okt","Nov","Des"] : ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"])[m - 1]; };
function niceMax(v) { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const k of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * p >= v) return k * p; return 10 * p; }
const fmtTick = (v, max) => "$" + (max >= 10 ? Math.round(v) : max >= 1 ? v.toFixed(1) : v.toFixed(2));  // satu gaya per sumbu
const SVGNS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs, text) => { const e = document.createElementNS(SVGNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
function dailyChart(days) {
  // drawn at the width it is shown at, so the axis text is a real 12px on a phone too (it used to be scaled down to 5px)
  const W = Math.max(280, Math.min(712, $("usagebody").clientWidth || 640)), H = 200, L = 48, R = 8, T = 20, B = 28, ih = H - T - B, n = days.length, band = (W - L - R) / n;
  const bw = Math.min(24, band - 2), max = niceMax(Math.max(...days.map(d => d.cost)) * 1.1);  // room above the tallest bar for its label
  const box = mk("div", "ucol"), tip = mk("div", "utip"); tip.hidden = true;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": t("Cost per day, last 30 days", "Biaya per hari, 30 hari terakhir") });
  [0, 0.5, 1].forEach(f => {  // garis bantu tipis + angka sumbu yang bulat
    const y = T + ih - f * ih;
    svg.appendChild(sv("line", { class: "grid", x1: L, x2: W - R, y1: y, y2: y }));
    svg.appendChild(sv("text", { class: "axis", x: L - 8, y: y + 4, "text-anchor": "end" }, fmtTick(max * f, max)));
  });
  const peak = days.reduce((a, d, i) => d.cost > days[a].cost ? i : a, 0);
  days.forEach((d, i) => {
    const x = L + i * band + (band - bw) / 2, h = d.cost > 0 ? Math.max(2, d.cost / max * ih) : 0, y = T + ih - h, r = Math.min(4, h);
    const hit = sv("rect", { class: "hit", x: L + i * band, y: T, width: band, height: ih, role: "img", tabindex: i === n - 1 ? 0 : -1,
      "aria-label": fmtDay(d.date) + ": " + fmtUsd(d.cost) + ", " + d.turns + t(" turns", " giliran") });
    const show = () => { tip.textContent = ""; const b = mk("b", null, fmtUsd(d.cost)); tip.append(b, document.createTextNode(" · " + fmtDay(d.date) + " · " + d.turns + t(" turns", " giliran")));
      const fx = (x + bw / 2) / W; tip.style.left = (fx * 100) + "%"; tip.style.top = ((Math.min(y, T + ih - 8) - 8) / H * 100) + "%";
      tip.style.transform = fx > 0.75 ? "translate(-100%, -100%)" : fx < 0.25 ? "translate(0, -100%)" : "translate(-50%, -100%)";  // tetap di dalam kartu
      tip.hidden = false; };
    hit.addEventListener("pointerenter", show); hit.addEventListener("focus", show);
    hit.addEventListener("pointerleave", () => { tip.hidden = true; }); hit.addEventListener("blur", () => { tip.hidden = true; });
    svg.appendChild(hit);
    // ujung data membulat 4px, dasar persegi
    if (h > 0) svg.appendChild(sv("path", { class: "bar", d: `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${y + h}Z` }));
    else svg.appendChild(sv("g", {}));
    if (i === peak && d.cost > 0) svg.appendChild(sv("text", { class: "vlab", x: x + bw / 2, y: y - 6, "text-anchor": "middle" }, fmtUsd(d.cost)));
    if (i === 0 || i === n - 1 || i === Math.floor(n / 2)) svg.appendChild(sv("text", { class: "axis", x: i === 0 ? L : i === n - 1 ? W - R : x + bw / 2, y: H - 8,
      "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle" }, fmtDay(d.date)));  // first and last dates stay inside the chart
  });
  svg.addEventListener("keydown", (e) => {  // one Tab stop for the whole chart; the arrows walk through the days
    const hits = [...svg.querySelectorAll(".hit")], i = hits.indexOf(e.target), last = hits.length - 1;
    const j = { ArrowLeft: Math.max(0, i - 1), ArrowRight: Math.min(last, i + 1), Home: 0, End: last }[e.key];
    if (i < 0 || j === undefined) return;
    e.preventDefault(); hits[i].setAttribute("tabindex", -1); hits[j].setAttribute("tabindex", 0); hits[j].focus();
  });
  box.append(svg, tip);
  return box;
}
function hbars(items, total) {
  const box = mk("div", "hbars"), max = Math.max(...items.map(i => i.cost), 1e-9);
  items.forEach(it => {
    const row = mk("div", "hbar"), tr = mk("div", "track"), f = mk("div", "fill");
    f.style.width = Math.max(0.5, it.cost / max * 100) + "%"; tr.appendChild(f);
    const n = mk("span", "n", it.name); n.title = it.name;
    row.append(n, tr, mk("span", "c", fmtUsd(it.cost)));
    row.setAttribute("aria-label", it.name + ": " + fmtUsd(it.cost) + (total ? " (" + Math.round(it.cost / total * 100) + "%)" : ""));
    box.appendChild(row);
  });
  return box;
}
async function openUsage() {
  const dlg = $("usage"), body = $("usagebody");
  if (!dlg.open) { body.textContent = ""; body.appendChild(mk("p", "empty-u", t("Loading…", "Memuat…"))); dlg.showModal(); }
  const r = await post("usage", {});
  body.textContent = "";
  if (!r || !r.days) { body.appendChild(mk("p", "empty-u", t("Couldn't read the cost data.", "Data biaya tidak bisa dibaca."))); return; }
  const kp = mk("div", "kpis");
  [[t("Today", "Hari ini"), r.today], [t("7 days", "7 hari"), r.week], [t("30 days", "30 hari"), r.month], [t("Turns (30 days)", "Giliran (30 hari)"), r.turns, true]].forEach(([l, v, count]) => {
    const k = mk("div", "kpi"); k.append(mk("div", "l", l), mk("div", "v", typeof v === "number" && count ? String(v) : fmtUsd(v))); kp.appendChild(k);
  });
  body.appendChild(kp);
  body.appendChild(mk("h3", null, t("Spending limits", "Batas biaya")));
  if ((r.limits || []).length) {
    const lim = mk("div", "hbars");
    r.limits.forEach(l => {
      const row = mk("div", "hbar limit" + (l.pct >= 100 ? " over" : l.pct >= 80 ? " near" : "")), tr = mk("div", "track"), f = mk("div", "fill");
      const name = l.period === "day" ? t("Today", "Hari ini") : t("This month", "Bulan ini");
      f.style.width = Math.max(0.5, Math.min(100, l.pct)) + "%"; tr.appendChild(f);
      row.append(mk("span", "n", name), tr, mk("span", "c", fmtUsd(l.spent) + " / " + fmtUsd(l.cap)));
      row.setAttribute("aria-label", name + ": " + fmtUsd(l.spent) + t(" of ", " dari ") + fmtUsd(l.cap) + " (" + Math.round(l.pct) + "%)");
      lim.appendChild(row);
    });
    body.appendChild(lim);
  }
  body.appendChild(mk("p", "empty-u", (r.limits || []).length
    ? t("New messages are refused once a limit is reached. Change it with /budget.", "Pesan baru ditolak begitu batasnya tercapai. Ubah dengan /budget.")
    : t("No limit set. Type /budget day 5 or /budget month 50 to cap what you spend.", "Belum ada batas. Ketik /budget day 5 atau /budget month 50 untuk membatasi pengeluaran.")));
  if (!r.turns) { body.appendChild(mk("p", "empty-u", t("No costs recorded in the last 30 days. The numbers show up here after your first turn.",
    "Belum ada biaya tercatat 30 hari terakhir. Angkanya muncul di sini setelah giliran pertama."))); return; }
  body.appendChild(mk("h3", null, t("Per day", "Per hari")));
  body.appendChild(dailyChart(r.days));
  body.appendChild(mk("h3", null, "Per model"));
  body.appendChild(hbars(r.models, r.month));
  body.appendChild(mk("h3", null, t("Per project folder", "Per folder proyek")));
  body.appendChild(hbars(r.repos, r.month));
  if (r.cache && r.cache.total) {
    body.appendChild(mk("h3", null, t("Prompt cache", "Cache prompt")));
    body.appendChild(mk("p", "empty-u", r.cache.saved > 0
      ? t(r.cache.share + "% of the input tokens were read from the cache, which saved about " + fmtUsd(r.cache.saved) + ".",
        r.cache.share + "% token input dibaca dari cache, menghemat kira-kira " + fmtUsd(r.cache.saved) + ".")
      : t(r.cache.share + "% of the input tokens were read from the cache.", r.cache.share + "% token input dibaca dari cache.")));
  }
  const det = mk("details"); det.appendChild(mk("summary", null, t("View as a table", "Lihat sebagai tabel")));
  const tb = mk("table"), hd = mk("tr");
  [[t("Date", "Tanggal"), ""], [t("Cost", "Biaya"), "r"], [t("Turns", "Giliran"), "r"]].forEach(([h, c]) => { const th = mk("th", c || null, h); th.scope = "col"; hd.appendChild(th); });
  tb.appendChild(hd);
  r.days.slice().reverse().filter(d => d.turns).forEach(d => { const tr = mk("tr"); tr.append(mk("td", null, fmtDay(d.date) + " " + d.date.slice(0, 4)), mk("td", "r", "$" + d.cost.toFixed(4)), mk("td", "r", String(d.turns))); tb.appendChild(tr); });
  det.appendChild(tb); body.appendChild(det);
  body.appendChild(mk("p", "empty-u", t("From local records on this computer (usage.jsonl), across all conversations and folders. Your official bill is in the Anthropic Console.",
    "Dari catatan lokal di komputer ini (usage.jsonl), semua percakapan dan folder. Tagihan resmi ada di console Anthropic.")));
}
$("cost").onclick = openUsage;
H.open_usage = () => { if (!replaying) openUsage(); };

// ---------- percakapan paralel: beberapa percakapan jalan bersamaan, pindah tanpa menghentikan ----------
const drafts = {}, slotPrev = {};
function switchSlot(id) {
  if (!id || id === st.slot) return;
  drafts[st.slot] = input.value;  // ketikan yang belum dikirim tetap milik percakapannya
  saveDraft(); draftKey = "";
  st.slot = id; closed = false;
  if (es) es.close();
  lastSeq = 0; replaying = true;
  Object.assign(st, { busy: false, asking: false, tasks: [], stuck: "" });
  switching(true);
  input.disabled = false; $("send").disabled = false; banner("");
  input.value = drafts[id] || ""; autosize();
  connect(); renderRunning(); loadSessions(); loadPrompts(); loadActions();
  chg.git = ""; chg.hasTurn = false; if (chgOpen()) loadChanges();
  backToBox();
}
function slotState(x) {
  const wt = x.worktree ? " · worktree " + x.worktree : x.folder ? " · " + x.folder : "";
  const bg = (n) => n + t(n === 1 ? " background task" : " background tasks", " tugas background");
  if (x.asking) return ["rd-ask", t("waiting for your answer", "menunggu jawabanmu") + wt];
  if (x.stuck) return ["rd-stuck", t("stopped", "berhenti") + wt];
  if (x.busy) return ["rd-busy", t("working", "sedang bekerja") + (x.tasks ? " · " + bg(x.tasks) : "") + wt];
  return ["rd-idle", (x.tasks ? bg(x.tasks) + " · " : t("ready · ", "siap · ")) + x.cost + wt];
}
function renderRunning() {
  const many = st.slots.length > 1;
  $("running").hidden = !many;
  const badge = $("runcount");
  badge.hidden = !many; badge.textContent = st.slots.length;
  badge.classList.toggle("warn", st.slots.some(x => x.asking && x.id !== st.slot));
  if (!many) return;
  const list = $("runlist");
  list.textContent = "";
  st.slots.forEach(x => {
    const [kind, what] = slotState(x);
    const cur = x.id === st.slot;
    const row = mk("div", "sess" + (cur ? " on" : ""));
    const open = mk("button", "open"); open.type = "button"; open.title = x.title;
    const tl = mk("span", "t"); tl.appendChild(mk("span", "rdot " + kind)); tl.appendChild(document.createTextNode(x.title));
    open.append(tl, mk("span", "w", what));
    if (cur) open.setAttribute("aria-current", "true");
    open.onclick = () => { switchSlot(x.id); if (!sideWide()) setSide(false, false); };
    const acts = mk("div", "acts");
    acts.appendChild(iconBtn(ICON_X, t("Close this conversation (its process stops; the conversation stays in the history)",
      "Tutup percakapan ini (prosesnya dihentikan, percakapannya tetap tersimpan di riwayat)"), () => closeSlot(x)));
    row.append(open, acts);
    list.appendChild(row);
  });
}
function closeSlot(x) {
  if ((x.busy || x.tasks) && !confirm(t("Claude is still working in this conversation. Close it and stop its process?",
    "Claude masih bekerja di percakapan ini. Tutup dan hentikan prosesnya?"))) return;
  post("close", { id: x.id }).then(r => {
    if (!r.ok) { toast(r.error || t("Couldn't close it", "Tidak bisa ditutup"), "err"); return; }
    st.slots = r.items || st.slots.filter(y => y.id !== x.id);
    if (x.id === st.slot && st.slots.length) switchSlot(st.slots[0].id);
    renderRunning(); loadSessions();
  });
}
async function loadSlots() {
  if (closed) return;  // claude-code-mini sudah berhenti: tidak ada lagi yang ditanya
  const r = await post("slots", {});
  if (!r || !Array.isArray(r.items)) return;
  r.items.forEach(x => {  // percakapan lain selesai / butuh izin: kabari (yang sedang dilihat ditangani status biasa)
    const prev = slotPrev[x.id];
    if (prev && x.id !== st.slot) {
      const waiting = t(": Claude is waiting for your answer", ": Claude menunggu jawabanmu"), other = t("Other conversation, ", "Percakapan lain, ");
      if (!prev.asking && x.asking) { toast(x.title + waiting, "lock-simple"); announce(other + x.title + waiting); notify(t("🔐 Claude needs permission", "🔐 Claude minta izin"), x.title); }
      else if (!prev.stuck && x.stuck) { const msg = x.title + t(": stopped", ": berhenti"); toast(msg, "err"); announce(other + msg); notify(t("✗ A conversation stopped", "✗ Sebuah percakapan berhenti"), x.title + "\n" + x.stuck); }
      else if (prev.busy && !x.busy && !x.asking) { toast(x.title + t(": done", ": selesai"), "ok"); announce(other + x.title + t(": done", ": selesai")); notify(t("✓ Claude is done", "✓ Claude selesai"), x.title); }
    }
    slotPrev[x.id] = x;
  });
  const sig = JSON.stringify(r.items);
  if (sig !== st.slotsSig) { st.slotsSig = sig; st.slots = r.items; renderRunning(); if (sideOpen()) renderSessions(); }
}
setInterval(loadSlots, 1500);
$("runcount").onclick = (e) => { e.stopPropagation(); setSide(true, true); };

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
const MORE = () => [
  ["/clear", ICON_PLUS, t("New conversation", "Percakapan baru"), t("Old context is dropped (it stays in the history)", "Konteks lama dibuang (tetap ada di riwayat)")],
  ["/rewind", ICON_REWIND, "Rewind", t("Restore files to before a given prompt", "Kembalikan file ke sebelum prompt tertentu")],
  [() => openPalette(), icon("magnifying-glass"), t("Command palette", "Palet perintah"), t("Find any action, command, or conversation", "Cari aksi, perintah, atau percakapan apa pun") + " (" + PAL_KEY + ")"],
  [() => openPalette("project"), icon("folder-simple"), t("Switch project", "Ganti proyek"), t("A new conversation in another folder", "Percakapan baru di folder lain")],
  [() => openPalette("file"), icon("file-text"), t("Open a file", "Buka file"), t("View a project file with line numbers", "Lihat file proyek dengan nomor baris")],
  [openMcp, ICON_PLUG, t("MCP servers", "Server MCP"), t("See, add, switch off, or remove", "Lihat, tambah, matikan, atau hapus")],
  [openShare, ICON_PHONE, t("Open on your phone", "Buka di ponsel"), t("QR code of this window's address", "Kode QR alamat jendela ini")],
  ["/help", icon("question"), t("Help", "Bantuan"), t("Commands and shortcuts", "Perintah dan pintasan")],
  null,
  ["/exit", ICON_EXIT, t("Quit", "Keluar"), t("Close claude-code-mini; conversations stay saved", "Tutup claude-code-mini; percakapan tetap tersimpan")],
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
  buildThemes(); applyTheme(); notifyUI(); sideTips(); buildMore(); langSelect(); connLabel(); micUI(); commitLabel();
  ["mode", "model", "effort"].forEach(id => { $(id).dataset.sig = ""; });  // label opsi bisa berganti walau isinya sama
  selects();
}
function relabel() {  // bahasa berganti tanpa reload: teks statis + bagian yang digambar JS
  staticLabels();
  const empty = chat.querySelector(".empty");
  if (empty) empty.replaceWith(emptyState());
  loadSessions(); renderRunning(); renderChips(); keyHint();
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

// ---------- sheet: one dialog for the file viewer, MCP servers, and "Open on your phone" ----------
function sheet(title, wide) {
  const dlg = $("sheet"), body = $("sheetbody");
  $("sheettitle").textContent = title; $("sheettitle").title = title;
  body.textContent = "";
  dlg.classList.toggle("wide", !!wide);
  if (!dlg.open) dlg.showModal();
  return body;
}
function dialogOpen() { return !!document.querySelector("dialog[open]"); }
function fillInput(text) { input.value = text; autosize(); keyHint(); input.focus(); input.setSelectionRange(text.length, text.length); }
const clipText = (s, n) => { s = String(s || "").replace(/\s+/g, " ").trim(); return s.length > n ? s.slice(0, n - 1) + "…" : s; };

// ---------- line numbers by keyboard (diff and file viewer): Tab reaches one, ↑/↓ move, Enter/Space reference it ----------
function lineNav(box) {
  const nums = () => [...box.querySelectorAll(".n[data-ln]")];
  nums().forEach((n, i) => { n.setAttribute("role", "button"); n.tabIndex = i ? -1 : 0; if (n.title) n.setAttribute("aria-label", n.title); });
  box.addEventListener("keydown", (e) => {
    const n = e.target.closest ? e.target.closest(".n[data-ln]") : null;
    if (!n) return;
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); n.click(); return; }
    const d = { ArrowDown: 1, ArrowUp: -1, PageDown: 15, PageUp: -15 }[e.key] || 0;
    if (!d && e.key !== "Home" && e.key !== "End") return;
    e.preventDefault(); e.stopPropagation();
    const list = nums(), i = list.indexOf(n);
    const j = e.key === "Home" ? 0 : e.key === "End" ? list.length - 1 : Math.max(0, Math.min(list.length - 1, i + d));
    list.forEach(x => { x.tabIndex = -1; });
    list[j].tabIndex = 0; list[j].focus();
  });
}

// ---------- file viewer: a path in Claude's answer (or in the Changes panel) opens the file, with line numbers ----------
const FILE_EXT = /\.(?:py|pyi|js|mjs|cjs|ts|tsx|jsx|json|md|mdx|html?|css|scss|ya?ml|toml|txt|sh|bash|ps1|go|rs|java|kt|c|h|cc|cpp|hpp|cs|rb|php|sql|swift|vue|svelte|ini|cfg|conf|xml|csv|gradle|tf|proto|pdf)$/i;
function fileRef(text) {  // "src/app.py", "app.py:42", "docs/x.md:10-20" -> itself; anything else -> ""
  const s = String(text || "").trim();
  if (!s || s.length > 200 || /\s/.test(s) || /^[a-z][a-z0-9+.-]*:\/\//i.test(s)) return "";
  const path = s.replace(/:\d+(?:-\d+)?$/, "");
  if (!/^[\w.@~+\-\\/()[\]]+$/.test(path) || !/\w$/.test(path)) return "";
  if (!FILE_EXT.test(path) && !(/[\\/]/.test(path) && /\.\w{1,8}$/.test(path))) return "";
  return s;
}
function fileLinks(root) {
  root.querySelectorAll("code").forEach(c => {
    if (c.closest("pre") || c.closest("a") || c.classList.contains("fileref") || !fileRef(c.textContent)) return;
    c.classList.add("fileref"); c.setAttribute("role", "button"); c.tabIndex = 0;
    c.title = t("Open this file", "Buka file ini");
    c.onclick = () => openFile(c.textContent);
    c.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openFile(c.textContent); } };
  });
}
async function openFile(ref) {
  ref = String(ref || "").trim();
  const m = /:(\d+)(?:-\d+)?$/.exec(ref), line = m ? Number(m[1]) : 0;
  const r = await post("file", { path: m ? ref.slice(0, m.index) : ref });
  if (!r.ok) { toast(r.error || t("Couldn't open the file", "File tidak bisa dibuka"), "err"); return; }
  if (r.pdf) {
    const pb = sheet(r.path, true);
    const f = mk("iframe", "pdfview"); f.title = r.path; f.src = r.pdf; f.setAttribute("referrerpolicy", "no-referrer");
    pb.appendChild(f);
    return;
  }
  const body = sheet(r.path, true), lines = r.text.replace(/\n$/, "").split("\n");
  let md = null;
  if (r.html && !line) {  // Markdown: rendered first, the numbered source one click away
    md = mk("div", "md mdfile"); md.innerHTML = r.html; dressMarkdown(md);
    const sw = mk("button", "cpy wide mdswitch"); sw.type = "button";
    const paint = () => { const src = md.hidden; sw.innerHTML = icon(src ? "file-text" : "list-checks");
      sw.appendChild(document.createTextNode(src ? t("Rendered", "Tampilan") : t("Source with line numbers", "Sumber dengan nomor baris"))); };
    sw.onclick = () => { md.hidden = !md.hidden; box.hidden = !md.hidden; paint(); };
    body.appendChild(sw); body.appendChild(md);
    setTimeout(paint);
  }
  body.appendChild(mk("p", "empty-u", lines.length + t(lines.length === 1 ? " line" : " lines", " baris")
    + (r.truncated ? t(" (a large file: only the first part is shown)", " (file besar: hanya bagian awalnya yang ditampilkan)") : "")
    + t(" · click a line number to reference it in your message", " · klik nomor baris untuk merujuknya di pesan")));
  const box = mk("div", "dl fv");
  lines.forEach((text, i) => {
    const row = mk("div"), n = mk("span", "n", String(i + 1));
    n.dataset.ln = i + 1;
    n.title = t("Reference ", "Rujuk ") + r.path + ":" + (i + 1) + t(" in your message", " di pesan");
    n.onclick = () => { $("sheet").close(); insertRef(r.path + ":" + (i + 1)); };
    row.append(n, mk("span", "c", text || " "));
    box.appendChild(row);
  });
  lineNav(box);
  body.appendChild(box);
  if (md) box.hidden = true;
  const hit = line ? box.children[line - 1] : null;
  if (hit) { hit.classList.add("hit"); hit.scrollIntoView({ block: "center" }); }
}

// ---------- Changes panel: discard one file or one hunk, commit only the ticked files ----------
chg.off = new Set(); chg.files = null;
function discardChange(path, hunk) {
  const what = hunk == null ? t('all changes to "', 'semua perubahan di "') + path + '"' : t('this part of "', 'bagian ini dari "') + path + '"';
  if (!confirm(t("Discard ", "Buang ") + what + t("?\n\nThe file goes back to how it was before. This can't be undone.",
    "?\n\nFile kembali seperti sebelumnya. Ini tidak bisa dibatalkan."))) return;
  post("discard", { view: chg.view, path, hunk: hunk == null ? null : hunk }).then(r => {
    if (r.ok) { toast(t("Change discarded", "Perubahan dibuang"), "ok"); loadChanges(); }
    else toast(r.error || t("Couldn't discard the change", "Perubahan tidak bisa dibuang"), "err");
  });
}
function commitLabel() {
  const files = chg.view === "uncommitted" ? (chg.files || []) : [], on = files.filter(f => !chg.off.has(f.path)).length;
  const part = files.length && on < files.length;
  $("chgcommit").querySelector("span").textContent = part ? "Commit " + on + "/" + files.length : "Commit";
  $("chgcommit").title = part ? t("Commit only the ticked files; Claude writes the commit message", "Commit hanya file yang dicentang; pesan commit ditulis Claude")
    : t("Commit all changes; Claude writes the commit message (/commit)", "Commit semua perubahan; pesan commit ditulis Claude (/commit)");
}
function fileTools(f, row) {  // tick box (uncommitted), open the file, discard the file
  if (chg.view === "uncommitted") {
    const cb = mk("input", "pick"); cb.type = "checkbox"; cb.checked = !chg.off.has(f.path);
    cb.title = t("Include this file in the commit", "Ikutkan file ini di commit"); cb.setAttribute("aria-label", cb.title + ": " + f.path);
    cb.onchange = () => { if (cb.checked) chg.off.delete(f.path); else chg.off.add(f.path); commitLabel(); };
    row.prepend(cb); row.classList.add("ticks");
  }
  const acts = mk("div", "dfacts");
  if (f.status !== "D" && !f.binary) acts.appendChild(iconBtn(icon("eye"), t("Open the file", "Buka file"), () => openFile(f.path), "mini"));
  if (chg.view !== "branch") acts.appendChild(iconBtn(icon("arrow-counter-clockwise"),
    t("Discard the changes to this file", "Buang perubahan di file ini"), () => discardChange(f.path, null), "mini del"));
  acts.querySelectorAll("button").forEach(b => b.setAttribute("aria-label", b.title + ": " + f.path));
  if (acts.children.length) { row.appendChild(acts); row.style.setProperty("--acts", acts.children.length * 32 + "px"); }
}
$("chgcommit").onclick = () => {
  const files = chg.view === "uncommitted" ? (chg.files || []) : [], on = files.filter(f => !chg.off.has(f.path));
  if (files.length && on.length < files.length) {
    if (!on.length) { toast(t("Tick at least one file to commit", "Centang minimal satu file untuk di-commit")); return; }
    post("commit", { paths: on.map(f => f.path) }).then(r => { const why = refusal(r); if (why) toast(t("Not sent: ", "Tidak terkirim: ") + why, "err"); });
  } else sendCmd("/commit");
};

// ---------- sidebar: pinned conversations and search inside messages ----------
const ICON_STAR = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M239.18,97.26A16.38,16.38,0,0,0,224.92,86l-59-4.76L143.14,26.15a16.36,16.36,0,0,0-30.27,0L90.11,81.23,31.08,86a16.46,16.46,0,0,0-9.37,28.86l45,38.83L53,211.75a16.38,16.38,0,0,0,24.5,17.82L128,198.49l50.53,31.08A16.4,16.4,0,0,0,203,211.75l-13.76-58.07,45-38.83A16.43,16.43,0,0,0,239.18,97.26Zm-15.34,5.47-48.7,42a8,8,0,0,0-2.56,7.91l14.88,62.8a.37.37,0,0,1-.17.48c-.18.14-.23.11-.38,0l-54.72-33.65a8,8,0,0,0-8.38,0L69.09,215.94c-.15.09-.19.12-.38,0a.37.37,0,0,1-.17-.48l14.88-62.8a8,8,0,0,0-2.56-7.91l-48.7-42c-.12-.1-.23-.19-.13-.5s.18-.27.33-.29l63.92-5.16A8,8,0,0,0,103,91.86l24.62-59.61c.08-.17.11-.25.35-.25s.27.08.35.25L153,91.86a8,8,0,0,0,6.75,4.92l63.92,5.16c.15,0,.24,0,.33.29S224,102.63,223.84,102.73Z"/></svg>';
const ICON_STAR_ON = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M234.29,114.85l-45,38.83L203,211.75a16.4,16.4,0,0,1-24.5,17.82L128,198.49,77.47,229.57A16.4,16.4,0,0,1,53,211.75l13.76-58.07-45-38.83A16.46,16.46,0,0,1,31.08,86l59-4.76,22.76-55.08a16.36,16.36,0,0,1,30.27,0l22.75,55.08,59,4.76a16.46,16.46,0,0,1,9.37,28.86Z"/></svg>';
let sessHits = [], sessHitsFor = "", hitTimer = null;
async function togglePin(it) {
  const r = await post("pin", { id: it.id, on: !it.pinned });
  if (!r.ok) { toast(r.error || t("Couldn't pin", "Gagal menyematkan"), "err"); return; }
  it.pinned = !it.pinned; renderSessions();
  announce(it.pinned ? t("Pinned", "Disematkan") : t("Unpinned", "Sematan dilepas"));
}
function hitRow(h) {
  const row = mk("div", "sess hit"), open = mk("button", "open"); open.type = "button"; open.title = h.title;
  open.append(mk("span", "t", h.title), mk("span", "s", h.snippet),
    mk("span", "w", h.when + (h.count > 1 ? " · " + h.count + t(" matches", " cocok") : "")));
  open.onclick = () => { if (h.id !== sessCurrent) goConversation("/resume " + h.id, row); };
  row.appendChild(open);
  return row;
}
function searchMessages() {
  const q = $("sesssearch").value.trim();
  clearTimeout(hitTimer);
  if (q.length < 3) { sessHits = []; sessHitsFor = ""; return; }
  hitTimer = setTimeout(async () => {
    const r = await post("search", { q });
    if ($("sesssearch").value.trim() !== q) return;
    sessHits = (r && r.items) || []; sessHitsFor = q; renderSessions();
  }, 350);
}
$("sesssearch").addEventListener("input", searchMessages);

// ---------- start page: your saved prompts next to the built-in ideas ----------
async function loadPrompts() {
  const r = await post("prompts", {});
  st.prompts = (r && r.items) || [];
  const empty = chat.querySelector(".empty");
  if (empty && st.prompts.length) empty.replaceWith(emptyState());
}

// ---------- "Open on your phone": the address for other devices as a QR code ----------
function qrSvg(rows) {
  const n = rows.length, q = 4, size = n + 2 * q;
  let d = "";
  rows.forEach((row, y) => { for (let x = 0; x < n; x++) if (row[x] === "1") d += "M" + (x + q) + " " + (y + q) + "h1v1h-1z"; });
  const svg = sv("svg", { viewBox: "0 0 " + size + " " + size, class: "qr", role: "img", "shape-rendering": "crispEdges",
    "aria-label": t("QR code of the address below", "Kode QR untuk alamat di bawah") });
  svg.appendChild(sv("rect", { width: size, height: size, fill: "#fff" }));
  svg.appendChild(sv("path", { d, fill: "#000" }));
  return svg;
}
async function openShare() {
  const r = await post("share", {}), body = sheet(t("Open on your phone", "Buka di ponsel"));
  if (!r.urls || !r.urls.length) {
    body.appendChild(mk("p", "empty-u", t("Right now this window can only be opened on this computer. To use it from your phone, start claude-code-mini with --gui --host tailscale (or --host with this computer's LAN address); a QR code then appears here.",
      "Saat ini jendela ini hanya bisa dibuka di komputer ini. Untuk memakainya dari ponsel, jalankan claude-code-mini dengan --gui --host tailscale (atau --host dengan alamat LAN komputer ini); kode QR-nya lalu muncul di sini.")));
    return;
  }
  if (r.qr && r.qr.length) body.appendChild(qrSvg(r.qr));
  r.urls.forEach(u => {
    const row = mk("div", "share-url"); row.append(mk("code", null, u), copyBtn(t("Copy the address", "Salin alamat"), () => u));
    body.appendChild(row);
  });
  body.appendChild(mk("p", "empty-u", t("Scan the code with your phone's camera. Whoever has this address can use this session, so only open it on your own devices.",
    "Pindai kodenya dengan kamera ponsel. Siapa pun yang punya alamat ini bisa memakai sesi ini, jadi buka hanya di perangkatmu sendiri.")));
}

// ---------- MCP servers: see, switch on/off, add, remove ----------
const MCP_STATE = () => ({ connected: t("connected", "tersambung"), failed: t("failed", "gagal"), "needs-auth": t("needs sign-in", "perlu login"),
  pending: t("starting…", "memulai…"), disabled: t("off", "mati"), "new": t("loads in the next conversation", "dimuat di percakapan berikutnya") });
async function mcpCall(op) {
  const r = await post("mcp", op);
  if (r.ok === false && op.op !== "list") { toast(r.error || t("That didn't work", "Tidak berhasil"), "err"); return mcpCall({ op: "list" }); }
  mcpDraw(r);
}
function mcpDraw(r) {
  const body = sheet(t("MCP servers", "Server MCP"));
  if (!r.items) { body.appendChild(mk("p", "empty-u", r.error || t("Couldn't read the MCP servers.", "Server MCP tidak bisa dibaca."))); return; }
  if (!r.items.length) body.appendChild(mk("p", "empty-u", t("No MCP servers in this project yet. Add one below.", "Belum ada server MCP di proyek ini. Tambahkan di bawah.")));
  const names = MCP_STATE();
  r.items.forEach(sv => {
    const row = mk("div", "mcp-row"), info = mk("div", "info"), acts = mk("div", "acts");
    const head = mk("div"); head.append(mk("b", null, sv.name), mk("span", "state " + (sv.status || "none"), names[sv.status] || sv.status || "?"));
    if (sv.tools) head.appendChild(mk("span", "state", sv.tools + " tool"));
    info.appendChild(head);
    if (sv.what) { const w = mk("small", null, sv.what); w.title = sv.what; info.appendChild(w); }
    if (sv.loaded && sv.status !== "failed") { const b = mk("button", null, sv.status === "disabled" ? t("Turn on", "Nyalakan") : t("Turn off", "Matikan"));
      b.type = "button"; b.onclick = () => mcpCall({ op: "toggle", name: sv.name, enabled: sv.status === "disabled" }); acts.appendChild(b); }
    if (sv.loaded && sv.status === "failed") { const b = mk("button", null, t("Reconnect", "Sambung ulang")); b.type = "button";
      b.onclick = () => mcpCall({ op: "reconnect", name: sv.name }); acts.appendChild(b); }
    if (sv.saved) { const b = mk("button", "danger", t("Remove", "Hapus")); b.type = "button";
      b.onclick = () => { if (confirm(t('Remove the MCP server "', 'Hapus server MCP "') + sv.name + t('" from ', '" dari ') + r.file + "?")) mcpCall({ op: "remove", name: sv.name }); };
      acts.appendChild(b); }
    row.append(info, acts); body.appendChild(row);
  });
  const form = mk("form", "mcp-add"), nm = mk("input"), spec = mk("input"), go = mk("button", "primary", t("Add", "Tambah"));
  nm.placeholder = t("name", "nama"); nm.setAttribute("aria-label", t("Server name", "Nama server")); nm.maxLength = 64; nm.className = "nm";
  spec.placeholder = t("https://… or a command", "https://… atau command");
  spec.setAttribute("aria-label", t("URL or command", "URL atau perintah"));
  go.type = "submit";
  form.append(nm, spec, go);
  form.onsubmit = (e) => { e.preventDefault(); if (nm.value.trim() && spec.value.trim()) mcpCall({ op: "add", name: nm.value.trim(), spec: spec.value.trim() }); };
  body.appendChild(mk("h3", null, t("Add a server", "Tambah server")));
  body.appendChild(form);
  body.appendChild(mk("p", "empty-u", t("Saved in ", "Disimpan di ") + r.file + t(" in the project folder. A new server is loaded from the next conversation on (+ New).",
    " di folder proyek. Server baru dimuat mulai percakapan berikutnya (+ Baru).")));
}
function openMcp() { sheet(t("MCP servers", "Server MCP")).appendChild(mk("p", "empty-u", t("loading…", "memuat…"))); mcpCall({ op: "list" }); }

// ---------- voice input: dictate into the message box (the browser's own speech recognition) ----------
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
// What was said so far. Chrome on Android calls every guess final (with confidence 0) and repeats the words before it in the
// next one ("open", "open the", "open the file"): only the longest of such a row counts.
function spoken(results) {
  const list = [...results].map(r => ({ text: r[0].transcript, sure: r[0].confidence > 0 }));
  const plain = (x) => x.text.trim().toLowerCase();
  return list.filter((x, i) => x.sure || !list[i + 1] || !plain(list[i + 1]).startsWith(plain(x))).map(x => x.text).join("");
}
function micUI() {
  const b = $("mic"), on = !!rec;
  b.hidden = !SpeechRec || !window.isSecureContext; b.classList.toggle("rec", on); b.setAttribute("aria-pressed", on ? "true" : "false");
  b.title = on ? t("Stop dictating", "Berhenti mendikte") : t("Dictate your message (voice input)", "Dikte pesan (input suara)");
  b.setAttribute("aria-label", b.title);
}
function toggleMic() {
  if (rec) { rec.stop(); return; }
  let base = input.value;
  if (base && !/\s$/.test(base)) base += " ";
  const r = new SpeechRec();
  r.lang = LANG === "id" ? "id-ID" : "en-US"; r.continuous = true; r.interimResults = true;
  r.onresult = (e) => { input.value = base + spoken(e.results); autosize(); keyHint(); };
  r.onerror = (e) => {
    if (e.error === "aborted") return;
    const why = { "not-allowed": t("the microphone isn't allowed for this page (check the site settings in your browser; it needs localhost or https)",
        "mikrofon belum diizinkan untuk halaman ini (cek pengaturan situs di browser; butuh localhost atau https)"),
      "service-not-allowed": t("this browser doesn't allow speech recognition here", "browser ini tidak mengizinkan pengenalan suara di sini"),
      "no-speech": t("nothing was heard", "tidak ada suara yang terdengar"), "audio-capture": t("no microphone was found", "mikrofon tidak ditemukan"),
      network: t("the browser's speech service can't be reached", "layanan suara browser tidak bisa dihubungi") }[e.error] || e.error;
    toast(t("Voice input stopped: ", "Input suara berhenti: ") + why, "err");
  };
  r.onend = () => { rec = null; micUI(); backToBox(); };
  try { r.start(); } catch (e) { toast(t("Voice input couldn't start", "Input suara tidak bisa dimulai"), "err"); return; }
  rec = r; micUI();
  let told = true;
  try { told = localStorage.getItem("ccmini.mictold") === "1"; localStorage.setItem("ccmini.mictold", "1"); } catch (e) { /* tanpa storage */ }
  if (!told) toast(t("Listening… Your browser turns the speech into text (Chrome sends the audio to Google for that).",
    "Mendengarkan… Browser yang mengubah suara jadi teks (Chrome mengirim audionya ke Google untuk itu)."), "info");
  else announce(t("Listening", "Mendengarkan"));
}
$("mic").onclick = toggleMic;
micUI();

// ---------- command palette (Ctrl+K / ⌘K): actions, commands, conversations, prompts, files, issues, projects ----------
const PAL_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl+K";
const pal = { mode: "", all: [], shown: [], idx: 0, seq: 0, loading: false, cmds: [], timer: null };
function palEntry(label, sub, run, kw, stay) {
  return { label, sub: sub || "", run, stay: !!stay, kw: (label + " " + (sub || "") + " " + (kw || "")).toLowerCase() };
}
function palRoot() {
  const E = palEntry, out = [];
  out.push(E(t("New conversation", "Percakapan baru"), "/clear", () => goConversation("/clear"), "new baru"));
  out.push(E(t("Open a file…", "Buka file…"), t("view a project file", "lihat file proyek"), () => palMode("file"), "file viewer lihat", true));
  out.push(E(t("Switch project…", "Ganti proyek…"), t("a new conversation in another folder", "percakapan baru di folder lain"), () => palMode("project"), "project folder proyek", true));
  if (st.isGit) out.push(E(t("Work on an issue…", "Kerjakan issue…"), "/issue", () => palMode("issue"), "issue github gitlab", true));
  if (!$("gitbtn").hidden) out.push(E(t("Show changes", "Lihat perubahan"), "Ctrl+Shift+G", () => setChanges(true, chg.hasTurn ? "turn" : "uncommitted"), "diff git changes perubahan"));
  out.push(E(t("Cost dashboard", "Dashboard biaya"), "/cost", openUsage, "cost budget biaya usage"));
  out.push(E(t("MCP servers", "Server MCP"), "/mcp", openMcp, "mcp tools"));
  out.push(E(t("Open on your phone (QR code)", "Buka di ponsel (kode QR)"), "--host", openShare, "qr phone ponsel hp share"));
  out.push(E(t("Show or hide chat history", "Tampilkan atau sembunyikan riwayat obrolan"), SIDE_KEY, () => setSide(!sideOpen(), true), "sidebar history riwayat"));
  if (st.busy) out.push(E(t("Stop Claude", "Hentikan Claude"), "Esc", () => post("stop"), "stop cancel batal"));
  Object.keys(THEMES).forEach(id => out.push(E(t("Theme: ", "Tema: ") + THEMES[id][0](), "", () => setTheme(id), "theme tema " + id)));
  (st.prompts || []).forEach(p => out.push(E("Prompt: " + p.name, p.description || clipText(p.prompt, 80), () => fillInput(p.prompt), "prompt saved simpanan")));
  actItems.forEach((a, i) => out.push(E(t("Run: ", "Jalankan: ") + a.name, a.command, () => sendCmd("/run " + (i + 1)), "action aksi run")));
  pal.cmds.forEach(c => out.push(E(c.label, c.meta, () => fillInput(c.label + " "), "command perintah " + (c.group || ""))));
  sessItems.forEach(s => out.push(E(s.title, t("conversation · ", "percakapan · ") + s.when, () => goConversation("/resume " + s.id), "conversation percakapan resume")));
  return out;
}
async function palFiles(q) {
  const r = await post("complete", { text: "@" + q.replace(/ /g, "\\ ") });
  return ((r && r.items) || []).map(it => {
    const path = String(it.label || "").replace(/^@/, "").replace(/\\ /g, " ");
    return /[\\/]$/.test(path) ? palEntry(path, t("folder", "folder"), () => { $("palinput").value = path; palInput(); }, "", true)
      : palEntry(path, "", () => openFile(path));
  });
}
async function palMode(mode) {
  const inp = $("palinput"), seq = ++pal.seq;
  Object.assign(pal, { mode, idx: 0, all: [], loading: true });
  inp.value = "";
  inp.placeholder = { file: t("File name or path…", "Nama atau path file…"), project: t("A recent project, or type a folder path…", "Proyek terakhir, atau ketik path folder…"),
    issue: t("Search open issues…", "Cari issue terbuka…") }[mode] || t("Type a command, a conversation, a prompt…", "Ketik perintah, percakapan, prompt…");
  $("palhint").textContent = mode ? t("↑↓ choose · Enter open · Backspace on an empty box: back · Esc close", "↑↓ pilih · Enter buka · Backspace di kotak kosong: kembali · Esc tutup")
    : t("↑↓ choose · Enter run · Esc close", "↑↓ pilih · Enter jalankan · Esc tutup");
  palRender();
  let all = [];
  if (!mode) all = palRoot();
  else if (mode === "file") all = await palFiles("");
  else if (mode === "project") {
    const r = await post("projects", {});
    all = ((r && r.items) || []).map(p => palEntry(p.name + (p.current ? t(" (this one)", " (yang ini)") : ""), p.path, () => openProject(p.path)));
  } else if (mode === "issue") {
    const r = await post("issues", {});
    all = ((r && r.items) || []).map(i => palEntry("#" + i.number + " " + i.title, "/issue " + i.number, () => sendCmd("/issue " + i.number)));
    if (!all.length) all = [Object.assign(palEntry(r && r.ready ? t("No open issues.", "Tidak ada issue terbuka.")
      : t("Needs the GitHub CLI (gh) or GitLab CLI (glab), signed in.", "Butuh GitHub CLI (gh) atau GitLab CLI (glab) yang sudah login."), "", null), { fixed: true })];
  }
  if (seq !== pal.seq) return;
  pal.all = all; pal.loading = false; palRender();
}
function palRender() {
  const list = $("pallist"), raw = $("palinput").value.trim(), terms = raw.toLowerCase().split(/\s+/).filter(Boolean);
  let items = pal.mode === "file" ? pal.all : pal.all.filter(it => it.fixed || terms.every(w => it.kw.includes(w)));
  if (pal.mode === "project" && /^(~|\/|[A-Za-z]:[\\/])/.test(raw))
    items = [palEntry(t("Open the folder ", "Buka folder ") + raw, t("new conversation there", "percakapan baru di sana"), () => openProject(raw))].concat(items);
  pal.shown = items.slice(0, 80);
  pal.idx = Math.max(0, Math.min(pal.idx, pal.shown.length - 1));
  list.textContent = "";
  if (!pal.shown.length) list.appendChild(mk("div", "pal-empty", pal.loading ? t("loading…", "memuat…") : t("Nothing matches.", "Tidak ada yang cocok.")));
  pal.shown.forEach((it, i) => {
    const d = mk("div", "pal-it"); d.id = "pal-" + i; d.setAttribute("role", "option");
    d.append(mk("b", null, it.label), mk("span", null, it.sub));
    d.onmousemove = () => { if (pal.idx !== i) { pal.idx = i; palMark(); } };
    d.onclick = () => palRun(it);
    list.appendChild(d);
  });
  palMark();
}
function palMark() {
  const inp = $("palinput");
  pal.shown.forEach((_, i) => $("pal-" + i).setAttribute("aria-selected", i === pal.idx ? "true" : "false"));
  const cur = pal.shown.length ? $("pal-" + pal.idx) : null;
  if (cur) { inp.setAttribute("aria-activedescendant", cur.id); cur.scrollIntoView({ block: "nearest" }); }
  else inp.removeAttribute("aria-activedescendant");
}
function palRun(it) {
  if (!it || !it.run) return;
  if (!it.stay) $("palette").close();
  it.run();
}
function palInput() {
  pal.idx = 0;
  if (pal.mode !== "file") { palRender(); return; }
  clearTimeout(pal.timer);
  const seq = pal.seq, q = $("palinput").value.trim();
  pal.timer = setTimeout(async () => {
    const all = await palFiles(q);
    if (seq !== pal.seq || $("palinput").value.trim() !== q) return;
    pal.all = all; palRender();
  }, 120);
}
async function openPalette(mode) {
  const dlg = $("palette");
  if (dlg.open) { dlg.close(); return; }
  if (dialogOpen()) return;
  dlg.showModal();
  palMode(mode || "");
  $("palinput").focus();
  const seq = pal.seq;
  const [c, s] = await Promise.all([post("complete", { text: "/" }), sessItems.length ? null : post("sessions"), st.prompts ? null : loadPrompts()]);
  pal.cmds = (c && c.items) || pal.cmds;
  if (s && Array.isArray(s.items)) { sessCurrent = s.current || ""; sessItems = s.items; }
  if (seq === pal.seq && !pal.mode && dlg.open) { pal.all = palRoot(); palRender(); }
}
async function openProject(path) {
  const r = await post("spawn", { project: path });
  if (r.ok) { switchSlot(r.slot); toast(t("New conversation in ", "Percakapan baru di ") + r.project, "ok"); }
  else toast(r.error || t("Couldn't open that folder", "Folder itu tidak bisa dibuka"), "err");
}
$("palinput").addEventListener("input", palInput);
$("palinput").addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (pal.shown.length) { pal.idx = (pal.idx + (e.key === "ArrowDown" ? 1 : -1) + pal.shown.length) % pal.shown.length; palMark(); }
  } else if (e.key === "Enter") { e.preventDefault(); palRun(pal.shown[pal.idx]); }
  else if (e.key === "Backspace" && !e.target.value && pal.mode) { e.preventDefault(); palMode(""); }
});
$("palette").addEventListener("click", (e) => { if (e.target === $("palette")) $("palette").close(); });  // click on the backdrop = close
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
}, true);
H.open_file = (ev) => { if (!replaying && ev.path) openFile(ev.path); };

buildThemes();
applyTheme();
langSelect();
buildMore();
chat.appendChild(emptyState());
autosize();
setChanges(false);
connect();
loadActions();
loadPrompts();
})();
