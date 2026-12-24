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
      n.onclick = () => { window.focus(); if (DESKTOP) DESKTOP.focus(); n.close(); };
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

