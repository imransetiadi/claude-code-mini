// Follow the newest message: `stuck` = the reader is at the bottom. It is worked out when they scroll, not at every new
// message (measuring a long page each time is what made long conversations slow to open); when the page then grows, for
// a message or for a diagram or picture that arrives later, the observer below brings the bottom back into view.
let stuck = true, readerActs = -Infinity, readerScrolls = -Infinity, grew = 0, lastTop = 0;
const atBottom = () => main.scrollHeight - main.scrollTop - main.clientHeight < 160;
function nearBottom() { return stuck; }
function jump() { const sb = main.style.scrollBehavior; main.style.scrollBehavior = "auto"; main.scrollTop = main.scrollHeight; main.style.scrollBehavior = sb; }
function toBottom(stick) { if (!stick && !into) { $("tobottom").hidden = false; $("tobottom").classList.add("new"); } }
if (window.ResizeObserver) {
  const ro = new ResizeObserver(() => {
    grew = performance.now();
    if (performance.now() - readerActs < 400) { stuck = atBottom(); return; }  // the reader opened something: leave the view where it is
    const field = document.activeElement;  // on a phone: what is being typed into a card stays in view when the keyboard opens
    if (touch() && chat.contains(field) && field.matches("input, textarea")) { field.scrollIntoView({ block: "center", behavior: "instant" }); return; }
    if (stuck && !startPage()) jump();
  });
  ro.observe(chat); ro.observe(main);
  chat.addEventListener("click", ev => {  // answering a card is not opening something: what comes next must be followed
    if (!ev.target.closest(".ask")) readerActs = performance.now();
  }, true);
}
// In a conversation of hundreds of messages a search through the whole page for each new event is what takes the time. So
// what is at a known place is looked up there: the start page is the first element, the answer being written the last.
const startPage = () => { const e = chat.firstElementChild; return e && e.classList.contains("empty") ? e : null; };
const lastNode = () => {
  if (into) return into.lastElementChild;
  let e = chat.lastElementChild;
  if (e && !e.children.length && e.previousElementSibling) e = e.previousElementSibling;  // a new part whose only element, a draft, is gone again
  return e && e.classList.contains("part") ? e.lastElementChild : e;
};
const draftReply = () => { const e = lastNode(); return e && e.classList.contains("draft") ? e : null; };
const asked = [];  // your messages on the page, in order (.user)
let retries = [];  // the retry buttons and rows: they go away with the next message
let lastDone = null;  // the newest "Done" line
function clearChat() { waiting.forEach(p => { p._events = null; }); waiting = []; chat.textContent = ""; asked.length = 0; retries = []; lastDone = null; }
// The messages are kept in parts of PART_SIZE elements (div.part). The browser skips a part that is far from the screen as a
// whole (.far in the CSS), so scrolling and typing take the same time after ten messages and after a thousand. The two
// newest parts are never skipped: they have their real height, so "to the bottom" lands exactly.
const PART_SIZE = 30;
// A part above the view gets another height when the browser draws it after all. Safari then doesn't keep the text you are
// reading in its place (overflow-anchor), so the page does it there.
const heights = window.ResizeObserver && !(window.CSS && window.CSS.supports("overflow-anchor", "auto")) ? new ResizeObserver(list => list.forEach(({ target: p }) => {
  const was = p._height, now = p._height = p.offsetHeight;
  if (was == null || was === now || stuck || !p.isConnected || topOf(p) + was > main.scrollTop + 1) return;
  main.style.scrollBehavior = "auto"; main.scrollTop += now - was; main.style.scrollBehavior = ""; lastTop = main.scrollTop;
})) : null;
function keepView(part) { if (heights) heights.observe(part); }
function place(node) {
  let part = into || chat.lastElementChild;
  if (!into && (!part || !part.matches(".part:not(.far)") || part.children.length >= PART_SIZE)) {
    const old = part && part.previousElementSibling;
    if (old && old.classList.contains("part")) old.classList.add("far");
    part = mk("div", "part"); part._n = chat.children.length;
    chat.appendChild(part); keepView(part);
  }
  if (replaying) node.classList.add("still");
  node._seq = drawing;  // the event it was drawn for (readingSpot)
  part.appendChild(node);
}
function add(node, isLog) {
  const stick = nearBottom();
  sealSteps();
  const empty = startPage();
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
  if (near && !qnav.to) stuck = true;  // a jump to a question starts at the bottom, but leaves it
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
let startFacts = null;  // conversations to pick up again and uncommitted changes (action "start"), for the project shown
function emptyState() {
  const d = mk("div", "empty"), f = startFacts || {}, recent = f.recent || [], ch = f.changes;
  const big = mk("div", "big"); big.innerHTML = LOGO; d.appendChild(big);
  d.appendChild(mk("h2", null, t("What should we work on?", "Apa yang mau dikerjakan?")));
  d.appendChild(mk("p", null, t("Claude works right in your project folder: reading, editing, and running commands.",
    "Claude bekerja langsung di folder proyekmu: membaca, mengedit, dan menjalankan command.")));
  if (recent.length || ch) {
    d.classList.add("known");
    const now = mk("div", "now");
    if (recent.length) now.appendChild(startRecent(recent));
    if (ch) now.appendChild(startChanges(ch));
    d.appendChild(now);
  }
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
  if (recent.length || ch) d.appendChild(mk("h3", null, t("Or start something new", "Atau mulai yang baru")));
  d.appendChild(ideas);
  const tips = mk("small");
  // the keys for sending, commands and files are under the message box; here only what that line does not say
  [[PAL_KEY, t(" every action and conversation · ", " semua aksi dan percakapan · ")],
   ["Ctrl+V", t(" paste an image, or drag files here", " tempel gambar, atau seret file ke sini")]]
    .forEach(([k, t]) => { tips.appendChild(mk("kbd", null, k)); tips.appendChild(document.createTextNode(t)); });
  d.appendChild(tips);
  return d;
}
function startRecent(items) {
  const box = mk("section", "startbox"); box.appendChild(mk("h3", null, t("Continue a conversation", "Lanjutkan percakapan")));
  items.forEach(it => {
    const b = mk("button", "again"); b.type = "button"; b.title = it.title + " · " + it.when;
    b.append(mk("span", "t", it.title), mk("span", "w", shortAgo(it.ts) || it.when));
    b.onclick = () => goConversation("/resume " + it.id);
    box.appendChild(b);
  });
  return box;
}
function startChanges(ch) {
  const box = mk("section", "startbox"), n = ch.count;
  box.appendChild(mk("h3", null, t("Not committed yet", "Belum di-commit")));
  const sum = mk("p", "sum"); sum.append(mk("b", null, n + t(n === 1 ? " file changed" : " files changed", " file berubah")), sumEl(ch.add, ch.del));
  box.appendChild(sum);
  const files = mk("p", "files", ch.files.map(f => f.split("/").pop()).join(", ") + (n > ch.files.length ? ", …" : "")); files.title = ch.files.join("\n");
  box.appendChild(files);
  const acts = mk("div", "row"), see = mk("button", null, t("View changes", "Lihat perubahan")), save = mk("button", null, "Commit");
  see.type = save.type = "button";
  see.onclick = () => setChanges(true, "uncommitted");
  save.title = t("Commit all changes; Claude writes the commit message (/commit)", "Commit semua perubahan; pesan commit ditulis Claude (/commit)");
  save.onclick = () => sendCmd("/commit");
  acts.append(see, save); box.appendChild(acts);
  return box;
}
function redrawStart() { const e = startPage(); if (e) e.replaceWith(emptyState()); }
async function loadStart() {
  if (!startPage()) return;
  const slot = st.slot, r = await post("start");
  if (!r.ok || slot !== st.slot) return;
  startFacts = r; redrawStart();
}
