// ---------- find in the conversation: for the desktop app, whose window has no search of its own, and for phones ----------
// The words are marked with the browser's highlights, so nothing in the messages is changed. A browser without those
// still goes from one to the next (the one it is at is selected).
const find = { ranges: [], at: -1, text: "" };
const MARKS = window.CSS && window.CSS.highlights && window.Highlight ? window.CSS.highlights : null;
const BLOCKS = "p,li,td,th,pre,h1,h2,h3,h4,h5,h6,dt,dd,summary,div";
// What isn't on the page, or isn't text of the conversation. A list, because checkVisibility() takes seconds in a long one.
const UNREAD = "[hidden],.acts,.uacts,button,textarea,annotation,.tool:not(.show) > .more,.dl.folded .rest,"
  + ".steps.live:not(.open) > .steps-body > .early,details:not([open]) > :not(summary)";
function findRanges(text) {
  const out = [], q = text.toLowerCase();
  if (!q) return out;
  let block = null, nodes = [], all = "";
  const look = () => {  // one paragraph, list item or cell: a match may begin in one element of it and end in another
    const low = all.toLowerCase();
    if (low.length === all.length) for (let i = low.indexOf(q); i >= 0; i = low.indexOf(q, i + q.length)) {
      const at = (pos, end) => { const n = nodes.findLast(x => (end ? x.from < pos : x.from <= pos)); return [n.node, pos - n.from]; };
      const r = document.createRange();
      r.setStart(...at(i)); r.setEnd(...at(i + q.length, true)); out.push(r);
    }
    nodes = []; all = "";
  };
  const known = new Map(), readable = (el) => { if (!known.has(el)) known.set(el, !el.closest(UNREAD)); return known.get(el); };
  const walk = document.createTreeWalker(chat, window.NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.data || !readable(n.parentElement)) continue;
    const b = n.parentElement.closest(BLOCKS);
    if (b !== block) { look(); block = b; }
    nodes.push({ node: n, from: all.length }); all += n.data;
  }
  look();
  return out;
}
function findShow() {
  const n = find.ranges.length, r = find.ranges[find.at];
  $("findcount").textContent = !find.text ? "" : n ? (find.at + 1) + "/" + n : t("not found", "tidak ada");
  $("findcount").classList.toggle("none", !!find.text && !n);
  $("findprev").disabled = $("findnext").disabled = !n;
  if (MARKS) {
    MARKS.delete("found"); MARKS.delete("found-here");
    if (n) { MARKS.set("found", new window.Highlight(...find.ranges)); const here = new window.Highlight(r); here.priority = 1; MARKS.set("found-here", here); }
  }
  if (!r) return;
  const el = r.startContainer.parentElement;
  stuck = false; readerScrolls = performance.now(); showPart(el);
  el.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "instant" });  // sideways too, in a long line of code
  const box = r.getBoundingClientRect(), view = main.getBoundingClientRect();
  if (box.top < view.top + 48 || box.bottom > view.bottom - 24) main.scrollTo({ top: main.scrollTop + box.top - view.top - view.height / 3, behavior: "instant" });
  hideParts();
  if (!MARKS) { const s = window.getSelection(); s.removeAllRanges(); s.addRange(r); }
}
function findNow(step) {  // step: 1 next, -1 the one before, 0 the text has changed
  const text = $("findtext").value, same = text === find.text, from = find.at;
  find.text = text; find.ranges = findRanges(text);  // again each time: the conversation may have grown
  const n = find.ranges.length;
  if (!n) find.at = -1;
  else if (step && same) find.at = (from + step + n) % n;
  else {  // the first one in view or below it, found by halves: where a word is takes long to ask in a long conversation
    const top = main.getBoundingClientRect().top;
    let lo = 0, hi = n - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (find.ranges[mid].getBoundingClientRect().bottom > top) hi = mid; else lo = mid + 1; }
    find.at = lo;
  }
  findShow();
}
function openFind() {
  if (dialogOpen()) return;
  fillAll();
  $("find").hidden = false;
  const chosen = String(window.getSelection()).trim();
  if (chosen && chosen.length < 100 && !chosen.includes("\n") && chat.contains(window.getSelection().anchorNode)) $("findtext").value = chosen;
  $("findtext").focus(); $("findtext").select();
  findNow(0);
}
function closeFind(back) {
  if ($("find").hidden) return;
  $("find").hidden = true; find.ranges = []; find.at = -1; find.text = "";
  if (MARKS) { MARKS.delete("found"); MARKS.delete("found-here"); }
  if (back !== false && !touch()) input.focus({ preventScroll: true });
}
let findSoon = 0;
$("findtext").addEventListener("input", () => { clearTimeout(findSoon); findSoon = setTimeout(findNow, 120, 0); });
$("find").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeFind(); }
  else if (e.key === "Enter" && e.target === $("findtext")) { e.preventDefault(); clearTimeout(findSoon); findNow(e.shiftKey ? -1 : 1); }
});
$("findprev").onclick = () => findNow(-1);
$("findnext").onclick = () => findNow(1);
$("findclose").onclick = () => closeFind();
document.addEventListener("keydown", (e) => {  // a browser has its own search, which looks better there
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "f" && DESKTOP) { e.preventDefault(); openFind(); }
  else if (e.key === "F3" && !$("find").hidden) { e.preventDefault(); findNow(e.shiftKey ? -1 : 1); }
});
if (DESKTOP && DESKTOP.onFind) DESKTOP.onFind(openFind);
