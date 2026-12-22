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
    hlBlock(pre);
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

