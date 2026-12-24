// ---------- back up and restore: settings, saved prompts and conversations in one file (86_backup.py) ----------
ICONS["archive"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M224,48H32A16,16,0,0,0,16,64V88a16,16,0,0,0,16,16v88a16,16,0,0,0,16,16H208a16,16,0,0,0,16-16V104a16,16,0,0,0,16-16V64A16,16,0,0,0,224,48ZM208,192H48V104H208ZM224,88H32V64H224V88ZM96,136a8,8,0,0,1,8-8h48a8,8,0,0,1,0,16H104A8,8,0,0,1,96,136Z"/></svg>';
const backupTitle = () => t("Back up and restore", "Backup dan pulihkan");
function backupCheck(text, on, sub) {  // a checkbox with its text; .box is the checkbox
  const row = mk("label", "bk-check"), box = mk("input"), txt = mk("span");
  box.type = "checkbox"; box.checked = !!on;
  txt.appendChild(mk("span", null, text));
  if (sub) txt.appendChild(mk("small", null, sub));
  row.append(box, txt); row.box = box;
  return row;
}
function backupWork(body, text) {  // something that can take a while: say so, also to a screen reader
  const p = mk("p", "bk-work"); p.setAttribute("role", "status");
  p.innerHTML = '<span class="spin" aria-hidden="true"></span>'; p.appendChild(document.createTextNode(" " + text));
  body.appendChild(p);
  return p;
}
async function openBackup() {
  const body = sheet(backupTitle());
  const wait = backupWork(body, t("Looking at your conversations…", "Melihat percakapanmu…"));
  const r = await post("backup", { op: "info" });
  if (!wait.isConnected) return;  // the sheet shows something else by now
  wait.remove();
  if (r.ok === false) { body.appendChild(mk("p", "empty-u", r.error)); return; }
  body.appendChild(mk("h3", "first", t("Make a backup", "Buat backup")));
  body.appendChild(mk("p", "empty-u", t("Your settings, saved prompts and the conversations of these projects in one file, to keep or to take to another computer.",
    "Setelan, prompt simpanan, dan percakapan dari proyek-proyek ini dalam satu file, untuk disimpan atau dibawa ke komputer lain.")));
  const list = mk("div", "bk-list"), rows = r.projects.map(p => {
    const row = backupCheck(p.name, true, p.count + t(p.count === 1 ? " conversation · " : " conversations · ", " percakapan · ") + p.size + " · " + p.path);
    row.title = p.path; row.path = p.path; list.appendChild(row);
    return row;
  });
  if (rows.length > 1) {
    const all = backupCheck(t("All projects", "Semua proyek"), true);
    const sync = () => { const n = rows.filter(x => x.box.checked).length; all.box.checked = n === rows.length; all.box.indeterminate = n > 0 && n < rows.length; };
    all.box.onchange = () => rows.forEach(x => { x.box.checked = all.box.checked; });
    rows.forEach(x => { x.box.onchange = sync; });
    all.classList.add("all"); list.prepend(all);
  }
  if (rows.length) body.appendChild(list);
  else body.appendChild(mk("p", "empty-u", t("No conversations yet; the backup holds your settings and prompts.", "Belum ada percakapan; backup berisi setelan dan prompt-mu.")));
  const out = mk("ul", "bk-out"); r.left_out.forEach(x => out.appendChild(mk("li", null, x)));
  body.append(mk("p", "bk-sub", t("Not in the file:", "Tidak ada di dalam file:")), out);
  const go = mk("button", "primary", t("Download the backup", "Unduh backup")); go.type = "button";
  const acts = mk("div", "bk-acts"); acts.appendChild(go); body.appendChild(acts);
  go.onclick = async () => {
    go.disabled = true;
    const w = backupWork(acts, t("Making the file…", "Membuat file…"));
    const b = await post("backup", { op: "create", projects: rows.filter(x => x.box.checked).map(x => x.path) });
    w.remove(); go.disabled = false;
    if (b.ok === false) { toast(b.error, "err"); return; }
    const a = mk("a"); a.href = "/backup/" + b.id; a.download = b.name; document.body.appendChild(a); a.click(); a.remove();
    toast(t("Backup ready: ", "Backup siap: ") + b.name + " (" + b.size + ")", "ok");
    acts.querySelectorAll(".empty-u").forEach(x => x.remove());
    acts.appendChild(mk("p", "empty-u", (b.secrets ? t(b.secrets + " keys or tokens inside conversations were removed. ", b.secrets + " key atau token di dalam percakapan dihapus. ") : "")
      + t("Keep the file to yourself: conversations can still hold private things you typed or that Claude read.",
        "Simpan file ini untuk dirimu sendiri: percakapan masih bisa memuat hal pribadi yang kamu ketik atau dibaca Claude.")));
  };
  body.appendChild(mk("h3", null, t("Restore a backup", "Pulihkan backup")));
  body.appendChild(mk("p", "empty-u", t("You see what is in the file first. Nothing that is here gets deleted or replaced. Only use a file you made yourself.",
    "Isinya ditampilkan dulu. Tidak ada yang di sini dihapus atau diganti. Pakai hanya file buatanmu sendiri.")));
  const pick = mk("button", null, t("Choose a backup file…", "Pilih file backup…")), file = mk("input");
  pick.type = "button"; file.type = "file"; file.accept = ".zip,application/zip"; file.hidden = true; file.id = "backupfile";
  pick.onclick = () => file.click();
  file.onchange = () => { if (file.files[0]) readBackup(file.files[0]); };
  const acts2 = mk("div", "bk-acts"); acts2.append(pick, file); body.appendChild(acts2);
}
async function readBackup(file) {
  const body = sheet(backupTitle()), wait = backupWork(body, t("Checking the file…", "Memeriksa file…"));
  const r = await fetch("/restore", { method: "POST", headers: { "Content-Type": "application/zip", "X-CCMini-Token": TOKEN }, body: file })
    .then(x => x.json()).catch(() => ({ ok: false, error: t("The file couldn't be read.", "File tidak bisa dibaca.") }));
  if (!wait.isConnected) { if (r.id) post("backup", { op: "forget", id: r.id }); return; }
  if (r.ok === false) {
    wait.remove(); body.appendChild(mk("p", "empty-u", r.error));
    const back = mk("button", null, t("Back", "Kembali")); back.type = "button"; back.onclick = openBackup; body.appendChild(back);
    return;
  }
  showBackup(r);
}
function showBackup(r) {  // what is in the file, and where it goes
  const body = sheet(backupTitle());
  const when = r.created ? new Date(r.created * 1000).toLocaleString(LANG === "id" ? "id-ID" : "en-GB", { dateStyle: "medium", timeStyle: "short" }) : "?";
  body.appendChild(mk("p", "empty-u", t("Backup from ", "Backup dari ") + when + " (claude-code-mini " + r.app + ", " + r.system + ")"));
  const rows = r.projects.map(p => {
    const box = mk("div", "bk-proj"), to = mk("input");
    const row = backupCheck(p.path, true, p.count + t(p.count === 1 ? " conversation" : " conversations", " percakapan"));
    to.value = p.target; to.spellcheck = false; to.setAttribute("aria-label", t("Folder on this computer for ", "Folder di komputer ini untuk ") + p.path);
    const at = mk("label", "bk-to"); at.append(mk("span", null, t("Folder here", "Folder di sini")), to);
    box.append(row, at);
    if (!p.there) box.appendChild(mk("small", "bk-note", t("This folder isn't here yet. The conversations show up once you open a project in it, or change the folder now.",
      "Folder ini belum ada di sini. Percakapannya muncul begitu kamu membuka proyek di sana, atau ganti foldernya sekarang.")));
    row.box.onchange = () => { to.disabled = !row.box.checked; };
    body.appendChild(box);
    return { id: p.id, on: row.box, to };
  });
  const fresh = r.settings.filter(x => !x.risky && !x.differs), differ = r.settings.filter(x => !x.risky && x.differs), risky = r.settings.filter(x => x.risky);
  const items = (arr) => { const ul = mk("ul", "bk-out"); arr.forEach(x => ul.appendChild(mk("li", null, x))); return ul; };
  if (r.prompts || fresh.length) {
    body.appendChild(mk("p", "bk-sub", t("Also restored:", "Ikut dipulihkan:")));
    body.appendChild(items([...(r.prompts ? [r.prompts + t(r.prompts === 1 ? " saved prompt" : " saved prompts", " prompt simpanan")] : []), ...fresh.map(x => x.text)]));
  }
  let theirs = null;
  if (differ.length) {
    theirs = backupCheck(t("Replace my settings where the backup's are different", "Ganti setelanku yang berbeda dengan isi backup"), false);
    body.append(theirs, items(differ.map(x => x.text)));
  }
  const allow = risky.map(x => {
    const row = backupCheck(x.text, false, x.key === "jev" ? t("Sends commands to another company (TypeSafe). Only tick it if you set this yourself.",
      "Mengirim command ke perusahaan lain (TypeSafe). Centang hanya kalau kamu yang mengaturnya.")
      : t("Makes Claude ask less, or runs a command by itself. Only tick it if you set this yourself.",
      "Membuat Claude lebih jarang bertanya, atau menjalankan command sendiri. Centang hanya kalau kamu yang mengaturnya."));
    body.appendChild(row);
    return { key: x.key, on: row.box };
  });
  const go = mk("button", "primary", t("Restore", "Pulihkan")), no = mk("button", null, t("Cancel", "Batal")), acts = mk("div", "bk-acts");
  go.type = no.type = "button"; acts.append(go, no); body.appendChild(acts);
  no.onclick = () => { post("backup", { op: "forget", id: r.id }); openBackup(); };
  go.onclick = async () => {
    go.disabled = no.disabled = true;
    const w = backupWork(acts, t("Restoring…", "Memulihkan…"));
    const targets = {}; rows.forEach(x => { targets[x.id] = x.on.checked ? x.to.value : ""; });
    const d = await post("backup", { op: "restore", id: r.id, targets, theirs: !!(theirs && theirs.box.checked), allow: allow.filter(x => x.on.checked).map(x => x.key) });
    w.remove(); go.disabled = no.disabled = false;
    if (d.ok === false) { toast(d.error, "err"); return; }
    loadSessions(); loadPrompts();
    if (!acts.isConnected) { toast(d.lines[0], "ok"); return; }
    const done = sheet(backupTitle());
    done.appendChild(items(d.lines)); done.lastChild.classList.add("ok");
    if (d.failed.length) { done.appendChild(mk("p", "bk-sub", t("Not restored:", "Tidak dipulihkan:"))); done.appendChild(items(d.failed)); }
    if (d.waiting) done.appendChild(mk("p", "bk-sub", d.waiting + "."));
    done.appendChild(mk("p", "empty-u", t("Open a project to see its conversations in the list on the left. Settings count from the next conversation on.",
      "Buka proyeknya untuk melihat percakapannya di daftar kiri. Setelan berlaku mulai percakapan berikutnya.")));
    const ok = mk("button", "primary", t("Done", "Selesai")); ok.type = "button"; ok.onclick = () => $("sheet").close(); done.appendChild(ok); ok.focus();
    announce([...d.lines, ...(d.waiting ? [d.waiting] : [])].join(". "));
  };
}
