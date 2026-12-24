// ---------- the update from the GUI: the bar at the top, and the restart that brings the conversations back ----------
ICONS["download-simple"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M224,144v64a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8V144a8,8,0,0,1,16,0v56H208V144a8,8,0,0,1,16,0Zm-101.66,5.66a8,8,0,0,0,11.32,0l40-40a8,8,0,0,0-11.32-11.32L136,124.69V32a8,8,0,0,0-16,0v92.69L93.66,98.34a8,8,0,0,0-11.32,11.32Z"/></svg>';
const upd = { run: "", closed: "", timer: null, said: "" };  // run: the app process this page belongs to; closed: the state whose bar was closed
function updateNow(op, body) {
  return post("update", Object.assign({ op }, body || {})).then(r => {
    if (r.state !== undefined) showUpdate(r);
    if (r.ok === false) toast(r.error || t("That didn't work", "Tidak berhasil"), "err");
    return r;
  });
}
async function checkUpdate() {
  toast(t("Looking for a new version…", "Mencari versi baru…"), "magnifying-glass");
  upd.closed = "";
  const r = await updateNow("check");
  if (r.ok && !r.state) toast(t("You have the newest version (", "Kamu sudah memakai versi terbaru (") + r.current + ")", "ok");
}
function busyConversations() { return st.slots.filter(x => x.busy || x.asking || x.tasks).length || (st.busy || st.asking || st.tasks.length ? 1 : 0); }
function restartNow() {
  if (busyConversations() && !confirm(t("Claude is still working. Restart now and interrupt it? The conversation comes back, and you can tell Claude to continue.",
    "Claude masih bekerja. Mulai ulang sekarang dan hentikan? Percakapannya kembali, dan kamu bisa menyuruh Claude melanjutkan."))) return;
  saveDraft();
  updateNow("restart", { now: true });
}
function showUpdate(u) {  // u: GuiUpdate.snapshot() (85_gui_update.py)
  if (!u) return;
  st.update = u;
  const bar = $("notice"), acts = $("noticeCopy"), key = u.state + " " + u.version;
  const had = acts.contains(document.activeElement) ? document.activeElement.dataset.act : "";
  if (u.state === "restarting") { restarting(u.version); return; }
  if (!u.state) upd.closed = "";
  bar.hidden = !u.state || upd.closed === key;
  if (bar.hidden) return;
  const btn = (act, label, run, main) => {
    const b = mk("button", main ? "primary" : "", label); b.type = "button"; b.dataset.act = act;
    b.onclick = () => { b.disabled = true; Promise.resolve(run()).then(() => { b.disabled = false; }); };
    acts.appendChild(b);
  };
  const v = u.version, busy = busyConversations();
  let text = "", mark = icon("download-simple");
  acts.textContent = "";
  bar.classList.toggle("err", u.state === "failed");
  if (u.state === "available") {
    text = t("Version " + v + " is available (you have " + u.current + ").", "Versi " + v + " tersedia (versimu " + u.current + ").");
    if (u.can) btn("start", t("Update now", "Update sekarang"), () => updateNow("start"), true);
    else acts.appendChild(copyBtn(t("Copy command", "Salin perintah"), () => "claude-code-mini --update", "claude-code-mini --update"));
    if (u.url) {
      const a = mk("a", "", t("What's new", "Apa yang baru")); a.href = u.url; a.target = "_blank"; a.rel = "noopener noreferrer";
      acts.appendChild(a);
    }
  } else if (u.state === "running") {
    mark = '<span class="spin" aria-hidden="true"></span>';
    text = t("Updating", "Memperbarui") + (v ? t(" to version ", " ke versi ") + v : "") + t(". You can keep working. ", ". Kamu bisa terus bekerja. ") + (u.line || "");
  } else if (u.state === "ready") {
    mark = icon("check-circle");
    text = t("Version " + v + " is installed. Restart to use it: your conversations and their address stay the same.",
      "Versi " + v + " sudah terpasang. Mulai ulang untuk memakainya: percakapan dan alamatnya tetap sama.");
    if (busy) btn("wait", t("Restart when Claude is done", "Mulai ulang setelah Claude selesai"), () => updateNow("restart"), true);
    btn("now", t("Restart now", "Mulai ulang sekarang"), restartNow, !busy);
  } else if (u.state === "waiting") {
    mark = '<span class="spin" aria-hidden="true"></span>';
    text = t("Restarts with version " + v + " as soon as this is done: ", "Dimulai ulang dengan versi " + v + " begitu ini selesai: ") + (u.waiting || []).map(x => clipText(x, 40)).join(", ");
    btn("now", t("Restart now", "Mulai ulang sekarang"), restartNow);
    btn("cancel", t("Not now", "Nanti saja"), () => updateNow("cancel"));
  } else if (u.state === "failed") {
    mark = icon("warning-circle");
    text = t("The update didn't work: ", "Update tidak berhasil: ") + (u.line || "");
    btn("log", t("Details", "Rincian"), () => { const b = sheet(t("Update", "Update"), true); b.appendChild(mk("pre", "updlog", u.log || u.line)); });
    btn("start", t("Try again", "Coba lagi"), () => updateNow("start"), true);
  }
  $("noticeText").innerHTML = mark; $("noticeText").appendChild(document.createTextNode(" " + text));
  $("noticeClose").hidden = u.state === "waiting";
  const again = had && acts.querySelector('[data-act="' + had + '"]');
  if (again) again.focus({ preventScroll: true });
  if (upd.said !== key) { upd.said = key; if (!replaying || u.state !== "available") announce(text); }  // once per state, not for every line of output
}
$("noticeClose").onclick = () => { $("notice").hidden = true; if (st.update) upd.closed = st.update.state + " " + st.update.version; };

// The app closes and the new version starts on the same address: wait until it answers, then load the page again. Every
// open tab and phone does this by itself; the conversation, its place in the list and unsent text are still there.
function restarting(version) {
  if (upd.timer) return;
  closed = true; saveDraft();
  if (es) es.close();
  $("notice").hidden = true; banner("");
  const box = mk("div", "restart"); box.id = "restart"; box.setAttribute("role", "alertdialog"); box.setAttribute("aria-modal", "true"); box.tabIndex = -1;
  const h = mk("h2", null, t("Restarting with version ", "Memulai ulang dengan versi ") + version + "…"), hint = mk("p", null, t("Your conversations come back by themselves.", "Percakapanmu kembali sendiri."));
  h.id = "restarttitle"; box.setAttribute("aria-labelledby", "restarttitle");
  const spin = mk("span", "spin"); spin.setAttribute("aria-hidden", "true");
  box.append(spin, h, hint);
  document.querySelectorAll("dialog[open]").forEach(d => d.close());
  document.body.appendChild(box); box.focus();
  const since = Date.now(), old = upd.run;
  const look = async () => {
    const r = await post("update", { op: "status" });
    if (r.run && r.run !== old) { location.reload(); return; }
    if (Date.now() - since > 40000 && !box.dataset.late) {
      box.dataset.late = "1"; spin.remove();
      h.textContent = t("The new version hasn't answered yet", "Versi baru belum menjawab");
      if (DESKTOP) hint.textContent = t("This page keeps trying. If it stays like this, close the app and open it again.", "Halaman ini terus mencoba. Kalau tetap begini, tutup aplikasinya lalu buka lagi.");
      else hint.textContent = t("Look at the terminal window where claude-code-mini runs: it says what is wrong, or prints a new address. This page keeps trying. To go back to the version you had: ",
        "Lihat jendela terminal tempat claude-code-mini jalan: di sana tertulis masalahnya, atau alamat yang baru. Halaman ini terus mencoba. Untuk kembali ke versi tadi: ");
      if (!DESKTOP) hint.appendChild(mk("code", null, "claude-code-mini --rollback"));
    }
    upd.timer = setTimeout(look, box.dataset.late ? 3000 : 700);
  };
  upd.timer = setTimeout(look, 700);
}
