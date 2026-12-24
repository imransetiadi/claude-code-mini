// ---------- a conversation that is drawn again: the newest messages first ----------
// After a reload, a switch to another conversation or /resume, the server sends the conversation from its start. Drawing
// hundreds of messages takes seconds on a phone, and the newest ones came last. So the events are held until all of them
// are in. Then the end of the conversation is drawn, and what is above it becomes parts that wait (div.part.wait, with a
// guessed height): each draws itself when the page has time for it, or as soon as you come near.
let held = null;  // the events that came in so far, null = draw each one as it comes
let stale = false;  // the page still shows what it showed before "hello": it is cleared when the new events are all in
let opening = false;  // the held events are an older conversation being opened (up to "history_end"), not a new connection
let into = null;  // the waiting part that is being drawn
let bulk = false;  // many events are drawn in one go: what sums them up is worked out once, at the end
let waiting = [];  // the parts that wait, in order
let drawing = 0;  // the number (seq) of the event that is being drawn
const DRAWN = new Set(["user", "assistant", "thinking", "tool", "tool_result", "log", "ask", "answered", "answer_note", "facts", "changes", "checkpoint"]);
const AT_ONCE = new Set(["update", "models", "lang"]);
const noPicture = [];  // attached pictures that didn't load: [the name shown instead, the picture]
const NEWEST = 150, PIECE = 90;  // events that are drawn at once, and in one waiting part (about five questions)

function draw(ev) {
  drawing = ev.seq || drawing;
  if (!["draft", "status", "update", "copy", "models", "lang"].includes(ev.type)) dropDraft();
  if (H[ev.type]) H[ev.type](ev);
}
function drawAll(events) {
  bulk = true;
  events.forEach(ev => { try { draw(ev); } catch (err) { console.error(err); } });  // one bad event doesn't cost the rest
  bulk = false;
}
// Where the events can be divided: at a question, or at something Claude says in a long turn, when nothing below it still
// belongs to what is above it. A message that was sent while Claude worked can stand between a step and its result, or
// between a turn and its "files changed" card.
function dividers(events) {
  const ends = new Map(), cuts = [], loose = [];
  events.forEach((ev, i) => { if (ev.type === "tool_result" || ev.type === "answered") ends.set(ev.id, i); });
  let open = -1, done = -1, answered = -1, claude = false;  // claude: the last one to say something was Claude
  const back = (i) => { while (cuts.length && cuts[cuts.length - 1] > i) cuts.pop(); };
  events.forEach((ev, i) => {
    if (ev.type === "tool") open = Math.max(open, ends.has(ev.id) ? ends.get(ev.id) : -1);
    else if (ev.type === "ask") open = Math.max(open, ends.has(ev.id) ? ends.get(ev.id) : Infinity);  // it still waits for you
    else if (ev.type === "log" && String(ev.html).includes("✓")) done = i;
    else if (ev.type === "answered") answered = i;
    else if (ev.type === "changes") back(done);
    else if (ev.type === "answer_note") back(answered);
    else if (ev.type === "checkpoint") {  // the same choice as in H.checkpoint
      const mine = loose.filter(k => String(events[k].text || "").startsWith((ev.text || "").slice(0, 40))).pop(), k = mine == null ? loose[loose.length - 1] : mine;
      if (k != null) { back(k); loose.splice(loose.indexOf(k), 1); }
    } else if ((ev.type === "user" || (ev.type === "assistant" && claude)) && i > open) cuts.push(i);
    if (ev.type === "user") { claude = false; if (!ev.uuid) loose.push(i); }
    else if (ev.type === "assistant" || ev.type === "thinking" || (ev.type === "tool" && !ev.nested)) claude = true;
  });
  return cuts;
}
function guessHeight(events) {  // of a part that isn't drawn yet, in pixels: close enough for the scroll bar
  const wide = Math.max(20, Math.min(928, main.clientWidth - 32) / 7.4), lines = (s) => String(s || "").split("\n").reduce((n, l) => n + Math.max(0.6, Math.ceil(l.length / wide)), 0);
  let h = 0, steps1 = false;
  events.forEach(ev => {
    const step = ev.type === "tool" || ev.type === "thinking" || ev.type === "tool_result";
    if (ev.type === "user") h += 80 + 24 * lines(ev.text) * 1.2;
    else if (ev.type === "assistant") h += 60 + 22 * lines(ev.text);
    else if (ev.type === "tool_result") h += ev.error ? 28 : 0;
    else if (step && !steps1) h += 44;
    else if (ev.type === "log") h += 32;
    else if (ev.type === "changes" || ev.type === "ask") h += 60;
    steps1 = step;
  });
  return Math.round(h);
}
function newPage() {  // nothing of the conversation that was shown stays
  clearChat(); tools.clear(); asks.clear(); answers.length = 0; setPlan([]);
  lastLog = steps = lastAsk = null; lastSpeaker = lastUserText = "";
  stale = false; closeFind(false);
}
function drawHeld() {
  const events = held;
  held = null; opening = false;
  if (!events) return;
  if (stale) {
    spot = redrawn ? readingSpot() : null;
    newPage(); chat.appendChild(emptyState());
  }
  switching(false);
  const cuts = dividers(events), from = cuts.filter(c => events.length - c >= NEWEST).pop() || 0;
  let start = 0;
  if (from >= PIECE) {
    cuts.filter(c => c <= from).forEach(c => {
      if (c - start < PIECE && c !== from) return;
      waitingPart(events.slice(start, c)); start = c;
    });
    if (events[start].type !== "user") lastSpeaker = "claude";
    lastUserText = events.slice(0, start).reduce((s, ev) => ev.type === "user" ? ev.text || "" : s, "");
  }
  drawAll(events.slice(start));
  if (steps) stepsSummary(steps);
  fillLater();
}
function waitingPart(events) {
  const part = mk("div", "part far wait");
  part._events = [];
  events.forEach(ev => {
    if (!DRAWN.has(ev.type)) { drawAll([ev]); return; }  // it says how things are (the plan, for example): that can't wait
    if (ev.type === "user" && planOver()) setPlan([]);
    part._events.push(ev);
  });
  part._asked = part._events.filter(ev => ev.type === "user").length;
  part.style.containIntrinsicSize = "auto " + guessHeight(part._events) + "px";
  part._show = () => fillPart(part);
  if (startPage()) startPage().remove();
  part._n = chat.children.length;
  chat.appendChild(part); waiting.push(part); keepView(part);
  if (nearView) nearView.observe(part);
}
function fillPart(part) {
  const events = part._events;
  if (!events) return;
  part._events = null; waiting = waiting.filter(x => x !== part);
  if (nearView) nearView.unobserve(part);
  const now = { steps, lastLog, lastDone, lastAsk, lastSpeaker, lastUserText, retries, replaying, drawing }, below = asked.splice(0);
  steps = lastLog = lastDone = lastAsk = null; lastSpeaker = events[0].type === "assistant" ? "claude" : ""; lastUserText = ""; retries = []; replaying = true;
  into = part;
  drawAll(events); sealSteps(); retries.forEach(x => x.remove());
  into = null;
  ({ steps, lastLog, lastDone, lastAsk, lastSpeaker, lastUserText, retries, replaying, drawing } = now);
  const at = below.findIndex(q => q.parentNode._n > part._n);  // the questions stay in order, whichever part is drawn first
  asked.unshift(...below.splice(0, at < 0 ? below.length : at)); asked.push(...below);
  part.classList.remove("wait");
  navSoon();
}
function fillAll() { while (waiting.length) fillPart(waiting[waiting.length - 1]); }
function fillWith(test) { waiting.filter(p => p._events.some(test)).forEach(fillPart); }
const whenIdle = window.requestIdleCallback ? (f) => window.requestIdleCallback(f, { timeout: 500 }) : (f) => setTimeout(f, 30);
let filling = false;
function fillLater() {
  if (filling || !waiting.length) return;
  filling = true;
  whenIdle(() => { filling = false; if (waiting.length) fillPart(waiting[waiting.length - 1]); fillLater(); });
}
document.addEventListener("keydown", (e) => {  // the browser's own search only finds what is drawn
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "f") fillAll();
}, true);

let helloSlot = "", lastId = "", redrawn = false, spot = null;  // lastId: names the last event this page got, for the next connection
function hello(ev) {
  const sameSlot = !!ev.slot && ev.slot === helloSlot;
  helloSlot = ev.slot || "";
  if (ev.slot) st.slot = ev.slot;
  try { sessionStorage.setItem("ccmini.slot", RUN + st.slot); } catch (e) { /* no storage */ }
  replaying = true;
  if (ev.resume) {  // connected again: only what this page missed follows, and the conversation stays as it is
    switching(false);
    if ((ev.lang === "id" ? "id" : "en") !== LANG) H.lang(ev); else H.models(ev);
    st.speak = !!ev.speak; showUpdate(ev.update);
    noPicture.splice(0).forEach(([span, im]) => { if (span.isConnected) { span.replaceWith(im); im.src = im.getAttribute("src"); } });  // they may only have failed because the connection was gone
    return;
  }
  redrawn = sameSlot; stale = true; held = []; opening = false;
  st.repo = ev.repo || ""; draftConv = ""; givenBack = []; lastSeq = 0;
  LANG = ev.lang === "id" ? "id" : "en";  // before anything is drawn
  st.langs = ev.langs || st.langs;
  if (ev.replay && startPage()) startPage().remove();  // a conversation is on its way: not "What should we work on?"
  st.modes = ev.modes || {}; st.cycle = ev.cycle || []; st.models = ev.models || {}; st.efforts = ev.efforts || {};
  st.modelInfo = ev.model_info || {};
  st.name = ev.name || "";
  st.katex = ev.katex || null; st.speak = !!ev.speak;
  staticLabels();
  $("repo").innerHTML = icon("folder-simple"); $("repo").appendChild(document.createTextNode(ev.repo)); $("repo").title = ev.repo;
  if (ev.update && ev.update.run) {
    if (upd.run && upd.run !== ev.update.run) { location.reload(); return; }  // the app restarted while this page wasn't connected (a sleeping phone)
    upd.run = ev.update.run;
  }
  showUpdate(ev.update);
  title();
}
function handle(ev) {
  if (ev.type === "hello") { hello(ev); return; }
  if (ev.type === "ready") {
    drawHeld(); replaying = false;
    loadStart(); useDraft(draftKey.startsWith("new:")); givenBack.splice(0).forEach(giveBack); backToSpot();
    return;
  }
  if (ev.type !== "status") grew = performance.now();
  if (ev.seq) { if (ev.seq <= lastSeq) return; lastSeq = ev.seq; }
  if (ev.type === "history_end") {
    if (opening) { drawHeld(); replaying = false; }
    return;
  }
  if (held && !AT_ONCE.has(ev.type)) {
    if (ev.type === "reset") held = [];  // what came before it belongs to another conversation
    if (ev.type !== "bye" && ev.type !== "fatal") { if (ev.type !== "draft") held.push(ev); return; }
    drawHeld();
  }
  draw(ev);
  if (ev.type === "reset" && ev.history && !held) { held = []; opening = replaying = true; }
}

const drawnFor = (seq) => [...chat.querySelectorAll(":scope > .part > *")].filter(x => x._seq === seq);
function readingSpot() {  // the message at the top of the view, for a reader who scrolled up
  if (stuck) return null;
  const part = partAt(main.scrollTop);
  const n = part && [...part.children].find(x => x._seq && topOf(x) + x.offsetHeight > main.scrollTop);
  return n ? { seq: n._seq, nth: drawnFor(n._seq).indexOf(n), by: main.scrollTop - topOf(n) } : null;
}
function backToSpot() {
  if (spot) fillWith(ev => ev.seq === spot.seq);
  const n = spot && drawnFor(spot.seq)[spot.nth];
  if (n) {
    showPart(n);
    main.style.scrollBehavior = "auto";
    main.scrollTop = topOf(n) + spot.by; main.scrollTop = topOf(n) + spot.by;  // twice: the first one gives skipped messages their real height
    main.style.scrollBehavior = ""; stuck = false; lastTop = main.scrollTop; $("tobottom").hidden = false;
    requestAnimationFrame(() => setTimeout(hideParts));
  }
  spot = null;
}
