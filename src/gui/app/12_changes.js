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
  const paint = [];
  text.replace(/\n$/, "").split("\n").forEach(line => {
    // header lines only stand before the first hunk: inside one, "--- x" is a removed line that starts with "-- " (an SQL comment)
    if (!hunkNo && /^(diff --git|index |--- |\+\+\+ |new file|deleted file|old mode|new mode|similarity|dissimilarity|rename |copy |Binary files)/.test(line)) {
      if (line.startsWith("Binary files")) { const d = mk("div", "h"); d.appendChild(mk("span", "n", "")); d.appendChild(mk("span", "c", t("(binary file)", "(file biner)"))); box.appendChild(d); }
      return;
    }
    const row = mk("div"), n = mk("span", "n"), c = mk("span", "c", line.slice(1) || " "), sg = mk("span", "sg", /^[+-]/.test(line) ? line[0] : "");
    const hm = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);
    let hk = null;
    if (hm) {
      c.textContent = /^@@[^@]*@@\s?(.*)$/.exec(line)[1] || "⋯"; sg.textContent = ""; row.title = hm[0] + " @@";
      oldNo = +hm[1]; newNo = +hm[2]; row.className = "h";
      const no = hunkNo++;
      if (canDiscard) {  // tolak satu potongan perubahan saja
        hk = mk("button", "hk", t("Discard", "Buang")); hk.type = "button";
        hk.title = t("Discard this part of the change", "Buang bagian perubahan ini"); hk.onclick = () => discardChange(path, no);
      }
    }
    else if (line.startsWith("+")) { row.className = "a"; n.textContent = newNo; n.dataset.ln = newNo++; }
    else if (line.startsWith("-")) { row.className = "r"; n.textContent = oldNo++; n.dataset.old = "1"; }
    else if (line.startsWith("\\")) { c.textContent = line; }  // "\ No newline at end of file"
    else { n.textContent = newNo; n.dataset.ln = newNo++; oldNo++; }
    if (n.dataset.ln) {
      n.title = t("Reference ", "Rujuk ") + path + ":" + n.dataset.ln + t(" in your message", " di pesan");
      n.onclick = () => insertRef(path + ":" + n.dataset.ln);
    }
    if (n.textContent && row.className !== "h") paint.push({ sign: line[0] || " ", text: line.slice(1), el: c });
    row.append(n, sg); if (hk) row.appendChild(hk); row.appendChild(c); box.appendChild(row);
  });
  paintRows(paint, hlLang(path));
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
      const m = /^⎇?\s*(.*?)\s*(?:±(\d+))?$/.exec(g) || [], br = chg.branch = m[1] || "", n = m[2] ? Number(m[2]) : 0;
      $("gittext").textContent = br || t("Changes", "Perubahan");  // ikon cabang sudah ada di tombol
      const cnt = $("gitcount"); cnt.hidden = !n; cnt.textContent = n ? n + t(" changed", " berubah") : "";
      $("gitbtn").classList.toggle("dirty", !!n);
      $("gitbtn").title = (br ? "Branch " + br + " · " : "") + (n ? n + t(n === 1 ? " file changed, not committed" : " files changed, not committed", " file berubah, belum di-commit")
        : t("no uncommitted changes", "tidak ada perubahan yang belum di-commit"))
        + t(" · click to see the diff, commit, or create a PR (Ctrl+Shift+G)", " · klik untuk melihat diff, commit, atau buat PR (Ctrl+Shift+G)");
      if (chgOpen() && !st.busy) loadChanges();
      if (sessItems.length) renderSessions();
      if (!replaying) loadStart();
    }
  };
}
