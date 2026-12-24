// ---------- command palette (Ctrl+K / ⌘K): actions, commands, conversations, prompts, files, issues, projects ----------
const PAL_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl+K";
const pal = { mode: "", all: [], shown: [], idx: 0, seq: 0, loading: false, cmds: [], timer: null };
function palEntry(label, sub, run, kw, stay) {
  return { label, sub: sub || "", run, stay: !!stay, kw: (label + " " + (sub || "") + " " + (kw || "")).toLowerCase() };
}
function palRoot() {
  const E = palEntry, out = [];
  out.push(E(t("New conversation", "Percakapan baru"), "/clear", () => goConversation("/clear"), "new baru"));
  out.push(E(t("Find in this conversation", "Cari di percakapan ini"), "Ctrl+F", openFind, "search find cari teks text"));
  out.push(E(t("Open a file…", "Buka file…"), t("view a project file", "lihat file proyek"), () => palMode("file"), "file viewer lihat", true));
  out.push(E(t("Switch project…", "Ganti proyek…"), t("a new conversation in another folder", "percakapan baru di folder lain"), () => palMode("project"), "project folder proyek", true));
  if (st.isGit) out.push(E(t("Work on an issue…", "Kerjakan issue…"), "/issue", () => palMode("issue"), "issue github gitlab", true));
  if (!$("gitbtn").hidden) out.push(E(t("Show changes", "Lihat perubahan"), "Ctrl+Shift+G", () => setChanges(true, chg.hasTurn ? "turn" : "uncommitted"), "diff git changes perubahan"));
  out.push(E(t("Cost dashboard", "Dashboard biaya"), "/cost", openUsage, "cost budget biaya usage"));
  out.push(E(t("MCP servers", "Server MCP"), "/mcp", openMcp, "mcp tools"));
  out.push(E(t("Open on your phone (QR code)", "Buka di ponsel (kode QR)"), "--host", openShare, "qr phone ponsel hp share"));
  out.push(E(t("Back up and restore", "Backup dan pulihkan"), "--backup", openBackup, "backup restore export import move computer pindah komputer cadangan pulihkan"));
  if (DESKTOP) out.push(E(t("This app", "Aplikasi ini"), t("API key, previous version, log", "API key, versi sebelumnya, log"), () => DESKTOP.about(), "about tentang api key rollback version log"));
  out.push(E(t("Help", "Bantuan"), "/help", openHelp, "help bantuan keys shortcuts pintasan tombol commands perintah"));
  out.push(E(t("Check for updates", "Cek versi baru"), "--update", checkUpdate, "update version versi baru"));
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
    if (DESKTOP) all.push(palEntry(t("Choose a folder…", "Pilih folder…"), t("another project", "proyek lain"), chooseFolder));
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
// The desktop app (desktop/preload.js): the system's own folder dialog, and folders that come from its menu or its icon
async function chooseFolder() { const path = await DESKTOP.pickFolder(); if (path) openProject(path); }
if (DESKTOP) DESKTOP.onOpenFolder(openProject);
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

