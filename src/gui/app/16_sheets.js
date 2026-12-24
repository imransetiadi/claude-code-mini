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
  const box = mk("div", "dl fv"), paint = [];
  lines.forEach((text, i) => {
    const row = mk("div"), n = mk("span", "n", String(i + 1));
    n.dataset.ln = i + 1;
    n.title = t("Reference ", "Rujuk ") + r.path + ":" + (i + 1) + t(" in your message", " di pesan");
    n.onclick = () => { $("sheet").close(); insertRef(r.path + ":" + (i + 1)); };
    const c = mk("span", "c", text || " ");
    row.append(n, c); paint.push({ sign: " ", text, el: c });
    box.appendChild(row);
  });
  if (lines.length <= 6000) paintRows(paint, hlLang(r.path));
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
  if (st.prompts.length) redrawStart();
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
    body.appendChild(mk("p", "empty-u", t("Right now this window can only be opened on this computer. To use CodeBoy from your phone, start it in a terminal like this. The QR code then appears here.",
      "Saat ini jendela ini hanya bisa dibuka di komputer ini. Untuk memakai CodeBoy dari ponsel, jalankan lewat terminal seperti ini. Kode QR-nya lalu muncul di sini.")));
    const start = "codeboy --gui --host tailscale", row = mk("div", "share-url");
    row.append(mk("code", null, start), copyBtn(t("Copy the command", "Salin perintahnya"), () => start));
    body.append(row, mk("p", "empty-u", t("That needs the Tailscale app on both devices. In a network you trust, this computer's LAN address works in place of the word tailscale.",
      "Ini perlu aplikasi Tailscale di kedua perangkat. Di jaringan yang kamu percaya, alamat LAN komputer ini bisa dipakai sebagai ganti kata tailscale.")));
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

// ---------- help: every key and command, with a search box ----------
const macKeys = (keys) => (/Mac|iPhone|iPad/.test(navigator.platform) ? keys.replace(/Ctrl\+Shift\+/g, "⇧⌘").replace(/Ctrl\+/g, "⌘").replace(/Alt\+/g, "⌥").replace(/Shift\+/g, "⇧") : keys);
async function openHelp() {
  const r = await post("help", {}), body = sheet(t("Help", "Bantuan"), true);
  if (!r.ok) { body.appendChild(mk("p", "empty-u", r.error || t("That didn't work", "Tidak berhasil"))); return; }
  const q = mk("input", "field"), none = mk("p", "empty-u", t("Nothing matches.", "Tidak ada yang cocok.")), parts = [];
  q.type = "search"; q.placeholder = t("Search keys and commands…", "Cari tombol dan perintah…"); q.setAttribute("aria-label", q.placeholder);
  none.hidden = true; body.append(q, none);
  const part = (title, rows, kind) => {
    const box = mk("section", "help " + kind), list = mk("dl");
    box.append(mk("h3", null, title), list); body.appendChild(box);
    parts.push({ box, rows: rows.map(([name, text, find]) => { const d = mk("div"); d.append(name, text); list.appendChild(d); return { d, find: find.toLowerCase() }; }) });
  };
  r.keys.forEach(g => part(g.title, g.rows.filter(x => DESKTOP || x[0] !== "Ctrl+F").map(([keys, text]) => {
    const dt = mk("dt");
    macKeys(keys).split(" · ").forEach(k => dt.appendChild(mk("kbd", null, k)));
    return [dt, mk("dd", null, text), keys + " " + text];
  }), "keys"));
  r.commands.forEach(g => part(g.title, g.rows.map(c => {
    const dt = mk("dt"), dd = mk("dd", null, c.text), b = mk("button", "cmdname", c.name);
    b.type = "button"; b.title = t("Put it in the message box", "Masukkan ke kotak pesan");
    b.onclick = () => { $("sheet").close(); fillInput(c.name + " "); };
    dt.appendChild(b);
    if (c.also) dd.appendChild(mk("small", null, t(" also ", " juga ") + c.also));
    if (c.usage) dd.appendChild(mk("code", null, c.usage));
    return [dt, dd, [c.name, c.text, c.usage, c.also].join(" ")];
  }), "cmds"));
  q.oninput = () => {
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    let any = false;
    parts.forEach(({ box, rows }) => {
      let here = false;
      rows.forEach(({ d, find }) => { d.hidden = !words.every(w => find.includes(w)); here = here || !d.hidden; });
      box.hidden = !here; any = any || here;
    });
    none.hidden = any;
  };
  if (!touch()) q.focus();
}
H.open_help = () => { if (!replaying) openHelp(); };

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

