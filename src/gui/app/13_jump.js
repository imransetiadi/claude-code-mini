// ---------- your questions in a long conversation: the one you are reading about stays in view, ↑ ↓ jump between them ----------
const qnav = { at: -1, busy: false, to: null, top: 0, timer: 0 };  // to, top = where a jump that is still scrolling goes
function questions() { return [...chat.querySelectorAll(":scope > .user")]; }
const questionText = (el) => clipText(el.firstChild && el.firstChild.nodeType === 3 ? el.firstChild.textContent : el.textContent, 160);
function drawNav() {
  qnav.busy = false;
  const box = $("qnav"), list = questions(), top = main.scrollTop;
  let at = -1;
  for (let i = list.length - 1; i >= 0; i--) if (list[i].offsetTop + list[i].offsetHeight - 8 <= top) { at = i; break; }
  const next = list[at + 1], covered = next && next.offsetTop < top + 56;  // the next question is arriving at the top: it speaks for itself
  box.hidden = at < 0 || covered;
  if (box.hidden) { qnav.at = -1; return; }
  if (qnav.at === at && qnav.n === list.length) return;
  qnav.at = at; qnav.n = list.length;
  const text = questionText(list[at]) || t("(attachment)", "(lampiran)");
  $("qtext").textContent = text; $("qtext").title = t("Go to this question", "Ke pertanyaan ini") + ": " + text;
  $("qcount").textContent = (at + 1) + "/" + list.length;
  box.classList.toggle("one", list.length === 1);
  $("qnext").disabled = at >= list.length - 1;
}
function navSoon() { if (!qnav.busy) { qnav.busy = true; requestAnimationFrame(drawNav); } }
function toQuestion(el) {
  if (!el) return;
  stuck = false; readerScrolls = performance.now();
  qnav.to = el; qnav.top = Math.max(0, el.offsetTop - 12); clearTimeout(qnav.timer); qnav.timer = setTimeout(arrived, 1200);
  main.scrollTo({ top: qnav.top, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  el.classList.remove("found"); void el.offsetWidth; el.classList.add("found");
}
function arrived() {  // from here on the view follows new text again only when the page can't scroll any further down
  clearTimeout(qnav.timer); qnav.to = null;
  stuck = main.scrollHeight - main.scrollTop - main.clientHeight < 2; $("tobottom").hidden = stuck || atBottom();
}
main.addEventListener("scrollend", () => { if (qnav.to && Math.abs(main.scrollTop - qnav.top) < 3) arrived(); });
function stepQuestion(d) {  // -1 = the question above what is in view, 1 = the next one below
  const list = questions(), top = main.scrollTop + 16;
  if (qnav.to && qnav.to.isConnected) { toQuestion(list[list.indexOf(qnav.to) + d]); return; }  // pressed again before the page got there
  toQuestion(d < 0 ? list.filter(q => q.offsetTop < top - 8).pop() : list.find(q => q.offsetTop > top + 8));
}
main.addEventListener("scroll", navSoon, { passive: true });
if (window.ResizeObserver) new ResizeObserver(navSoon).observe(chat);
$("qtext").onclick = () => toQuestion(questions()[qnav.at]);
$("qprev").onclick = () => stepQuestion(-1);
$("qnext").onclick = () => stepQuestion(1);
document.addEventListener("keydown", (e) => {  // Alt+↑ / Alt+↓, also while typing
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown") || dialogOpen()) return;
  if (!questions().length) return;
  e.preventDefault(); e.stopPropagation(); stepQuestion(e.key === "ArrowUp" ? -1 : 1);
}, true);  // before the message box, where ↑ alone brings back an earlier message
