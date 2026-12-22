// ---------- percakapan paralel: beberapa percakapan jalan bersamaan, pindah tanpa menghentikan ----------
const drafts = {}, slotPrev = {};
function switchSlot(id) {
  if (!id || id === st.slot) return;
  saveDraft(); draftKey = "";
  drafts[st.slot] = draftMine ? input.value : "";  // ketikan yang belum dikirim tetap milik percakapannya
  st.slot = id; closed = false;
  if (es) es.close();
  lastSeq = 0; replaying = true;
  startFacts = null;  // the other conversation can live in another folder (a worktree)
  Object.assign(st, { busy: false, asking: false, tasks: [], stuck: "" });
  switching(true);
  input.disabled = false; $("send").disabled = false; banner("");
  input.value = drafts[id] || ""; histIdx = -1; autosize();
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
  if (sig !== st.slotsSig) {
    st.slotsSig = sig; st.slots = r.items; renderRunning(); if (sideOpen()) renderSessions();
    if (st.update && st.update.state === "ready") showUpdate(st.update);  // "Restart when Claude is done" only while it works
  }
}
setInterval(loadSlots, 1500);
$("runcount").onclick = (e) => { e.stopPropagation(); setSide(true, true); };

