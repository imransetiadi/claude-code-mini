// ---------- kolom chat ----------
// ---------- drafts: text that isn't sent yet stays with its conversation, also after a reload ----------
// Kept in this browser only: {conversation id, or "new:<folder>:<slot>" before it has one: {t: text, at: time}}.
// Two tabs can show the same conversation: a tab only writes what was typed in it, and only takes away what it wrote or
// read itself. Text typed here is also kept for this tab alone, so it is back after a reload when another tab wrote its own.
const DRAFT_DAYS = 30, DRAFT_MAX = 40;
let draftConv = "", draftKey = "", draftTimer = null, draftMem = {};  // draftKey "" = not known yet (page is loading)
let draftSeen = "", draftMine = false;  // the text this tab last read or wrote (null = unknown); true = it was typed in this tab
let draftOwn = {};  // {conversation: text typed in this tab}
try { draftOwn = JSON.parse(sessionStorage.getItem("ccmini.owndrafts") || "{}") || {}; } catch (e) { /* no storage */ }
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
const draftStored = (key) => { const d = draftsRead()[key]; return (d && d.t) || ""; };
const draftText = () => histIdx < 0 && input.value.trim() ? input.value : "";  // a sent message called back with ↑ isn't a draft
function keepOwn(key, text) {
  if (text) draftOwn[key] = text; else delete draftOwn[key];
  try { sessionStorage.setItem("ccmini.owndrafts", JSON.stringify(draftOwn)); } catch (e) { /* full or no storage */ }
}
function saveDraft() {
  clearTimeout(draftTimer);
  if (!draftKey) return;
  const text = draftText(), there = draftStored(draftKey);
  if (text !== draftSeen) { draftMine = !!text; keepOwn(draftKey, text); }
  else if (!draftMine || there) return;  // nothing new was typed here
  if (text || there === draftSeen) draftWrite(draftKey, text);
  draftSeen = text;
}
function useDraft(carry) {  // the page now shows another conversation; carry = what is in the box goes along
  const key = draftKeyNow(), old = draftKey;
  if (key === old) return;
  saveDraft();
  const text = draftText();
  if (text && (carry || !old)) {
    if (old) { if (draftStored(old) === text) draftWrite(old, ""); keepOwn(old, ""); }
    draftKey = key;
    const mine = draftMine || !old, there = draftStored(key);  // !old: typed while the page was loading, or kept by switchSlot()
    if (there === text || (there && !mine)) draftSeen = text; else { draftSeen = null; saveDraft(); }
    draftMine = mine; keepOwn(key, mine ? text : ""); return;
  }
  draftKey = key; draftMine = !!draftOwn[key];
  input.value = draftSeen = draftOwn[key] || draftStored(key); histIdx = -1; autosize(); keyHint();
}
window.addEventListener("pagehide", saveDraft);
// Messages Claude didn't get because the app closed or restarted go back to the message box, in front of what is typed
// there: in every tab where something is typed (the last one to write is what stays stored), otherwise in one tab. The
// event is part of the conversation's replay, so every reload brings it again: each tab takes it once.
let givenBack = [], giveLater = null;
function giveBack(ev) {
  if (!draftKey) { givenBack.push(ev); return; }  // the page is still loading: after its draft is in the box (see "ready")
  saveDraft();
  if (draftMine) { takeBack(ev); return; }
  // Nothing is typed here: tabs where something is go first. Tabs see each other's storage a moment later.
  const slot = st.slot, timer = setTimeout(() => giveLater && giveLater(), 600);
  giveLater = () => { clearTimeout(timer); giveLater = null; if (draftKey && st.slot === slot) takeBack(ev); };
}
function takeBack(ev) {
  const id = [upd.run, st.slot, ev.seq].join(":");
  const before = (store) => {  // was it given back already? From now on it was
    try {
      const ids = JSON.parse(store().getItem("ccmini.givenback") || "[]");
      if (ids.includes(id)) return true;
      store().setItem("ccmini.givenback", JSON.stringify(ids.concat(id).slice(-20)));
    } catch (e) { /* no storage */ }
    return false;
  };
  const here = before(() => sessionStorage), anywhere = before(() => localStorage);
  saveDraft();
  if (here || (anywhere && !draftMine)) return;
  const typed = draftText() || draftStored(draftKey);
  input.value = ev.text + (typed ? "\n\n" + typed : ""); histIdx = -1; autosize(); saveDraft();
}
window.addEventListener("pagehide", () => { if (giveLater) giveLater(); });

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
  // the height first: asking for v.height lays the page out, and with html.kb but no height yet it got as long as the whole
  // conversation, so the place where you were reading was lost
  if (open) root.style.setProperty("--visible", v.height + "px");
  root.classList.toggle("kb", open);
  if (open && (v.offsetTop > 0 || window.scrollY > 0)) window.scrollTo(0, 0);
}
if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", fitKeyboard);
  window.visualViewport.addEventListener("scroll", fitKeyboard);
  fitKeyboard();  // how high the page is without the keyboard: the first event may only come when it is open already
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
    const plain = (name) => touch() ? name.replace(/^[^\p{L}\p{N}]+/u, "") : name;  // Android has no ⏵ in its fonts: two empty boxes
    want.forEach(k => { const o = mk("option", null, plain(st.modes[k] || k)); o.value = k; m.appendChild(o); });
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

