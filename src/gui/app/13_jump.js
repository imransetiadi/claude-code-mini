// ---------- your questions in a long conversation: the one you are reading about stays in view, ↑ ↓ jump between them ----------
const qnav = { at: -1, busy: false, to: null, top: 0, timer: 0 };  // to, top = where a jump that is still scrolling goes
const questions = () => asked;
// Where things are. Asking a skipped part where its messages are makes the browser lay it out after all, so the part that
// is at that height is looked up first, and only the messages in it are measured.
const topOf = (el) => el.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop;
function partAt(y) {  // the part (or start page, or title) at this height; the last one when it is below everything
  const list = chat.children;
  let a = 0, b = list.length - 1;
  while (a < b) { const m = (a + b) >> 1; if (topOf(list[m]) + list[m].offsetHeight > y) b = m; else a = m + 1; }
  if (list[a]) fillPart(list[a]);
  return list[a] || null;
}
function lastAbove(y, edge) {  // the index of the last question whose top (or edge(question)) is at or above y, -1 = none
  const p = partAt(y);
  if (!p) return -1;
  let i = asked.length - 1;
  while (i >= 0 && (asked[i].parentNode._n > p._n || (asked[i].parentNode === p && (edge || topOf)(asked[i]) > y))) i--;
  const above = p.previousElementSibling;
  if (above && above._events && (i < 0 || asked[i].parentNode !== p)) { fillPart(above); return lastAbove(y, edge); }  // it is in there
  return i;
}
let shown = [];
function showPart(el) {  // its part and the one above get their real height now, not while the view is on its way there
  const p = el.closest(".part");
  [p, p && p.previousElementSibling].forEach(x => { if (x && x.classList.contains("far")) { x.classList.remove("far"); shown.push(x); } });
}
function hideParts() { shown.splice(0).forEach(x => x.classList.add("far")); }  // the browser remembers their height now
const questionText = (el) => clipText(el.firstChild && el.firstChild.nodeType === 3 ? el.firstChild.textContent : el.textContent, 160);
function drawNav() {
  qnav.busy = false;
  const box = $("qnav"), top = main.scrollTop, list = questions();
  const at = lastAbove(top, el => topOf(el) + el.offsetHeight - 8);
  const next = list[at + 1], covered = next && topOf(next.parentNode) < top + 56 && topOf(next) < top + 56;  // the next question is arriving at the top: it speaks for itself
  box.hidden = at < 0 || covered;
  if (box.hidden) { qnav.at = -1; return; }
  const above = waiting.reduce((n, p) => n + (p._n < list[at].parentNode._n ? p._asked : 0), 0), all = waiting.reduce((n, p) => n + p._asked, list.length);
  if (qnav.at === at && qnav.n === list.length) return;
  qnav.at = at; qnav.n = list.length;
  const text = questionText(list[at]) || t("(attachment)", "(lampiran)");
  $("qtext").textContent = text; $("qtext").title = t("Go to this question", "Ke pertanyaan ini") + ": " + text;
  $("qcount").textContent = (above + at + 1) + "/" + all;
  box.classList.toggle("one", all === 1);
  $("qnext").disabled = at >= list.length - 1;
}
function navSoon() { if (!qnav.busy) { qnav.busy = true; requestAnimationFrame(drawNav); } }
function toQuestion(el) {
  if (!el) return;
  stuck = false; readerScrolls = performance.now();
  qnav.to = el; showPart(el); qnav.top = Math.max(0, topOf(el) - 12); clearTimeout(qnav.timer); qnav.timer = setTimeout(arrived, 1200);
  main.scrollTo({ top: qnav.top, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  el.classList.remove("found"); void el.offsetWidth; el.classList.add("found");
}
function arrived() {  // from here on the view follows new text again only when the page can't scroll any further down
  const el = qnav.to, there = Math.abs(main.scrollTop - qnav.top) < 3;
  clearTimeout(qnav.timer); qnav.to = null;
  if (el && there && el.isConnected && Math.abs(topOf(el) - 12 - qnav.top) > 2) {  // a picture above it came in on the way
    main.style.scrollBehavior = "auto"; main.scrollTop = topOf(el) - 12; main.style.scrollBehavior = "";
  }
  hideParts();
  stuck = main.scrollHeight - main.scrollTop - main.clientHeight < 2; $("tobottom").hidden = stuck || atBottom();
}
main.addEventListener("scrollend", () => { if (qnav.to && Math.abs(main.scrollTop - qnav.top) < 3) arrived(); });
function stepQuestion(d) {  // -1 = the question above what is in view, 1 = the next one below
  const top = main.scrollTop + 16, list = questions(), from = qnav.to && qnav.to.isConnected ? qnav.to : null, part = from ? from.parentNode : partAt(top);
  const beside = part && (d < 0 ? part.previousElementSibling : part.nextElementSibling);
  if (beside) fillPart(beside);  // the question can be in a part that isn't drawn yet
  if (from) { toQuestion(list[list.indexOf(from) + d]); return; }  // pressed again before the page got there
  toQuestion(d < 0 ? list[lastAbove(top - 9)] : list[lastAbove(top + 8) + 1]);
}
main.addEventListener("scroll", navSoon, { passive: true });
if (window.ResizeObserver) new ResizeObserver(navSoon).observe(chat);
$("qtext").onclick = () => toQuestion(questions()[qnav.at]);
$("qprev").onclick = () => stepQuestion(-1);
$("qnext").onclick = () => stepQuestion(1);
document.addEventListener("keydown", (e) => {  // Alt+↑ / Alt+↓, also while typing
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown") || dialogOpen()) return;
  if (!questions().length && !waiting.length) return;
  e.preventDefault(); e.stopPropagation(); stepQuestion(e.key === "ArrowUp" ? -1 : 1);
}, true);  // before the message box, where ↑ alone brings back an earlier message
