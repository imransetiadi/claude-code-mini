// ---------- steps: what Claude does, one line each on a timeline; a finished group folds into one sentence ----------
// div.steps(.live = still growing)(.open = every line shown)
//   button.steps-head            "Read 3 files, edited 2, ran 1 command"
//   div.steps-body > div.tool    icon, verb, target, short result; .show = its details are open
let steps = null;  // the group that still takes steps (as long as nothing else came after it)
const LIVE_ROWS = 6;  // a growing group shows its newest lines; the earlier ones are one click away
const ICON_CARET = '<svg class="ic caret" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M181.66,133.66l-80,80a8,8,0,0,1-11.32-11.32L164.69,128,90.34,53.66a8,8,0,0,1,11.32-11.32l80,80A8,8,0,0,1,181.66,133.66Z"/></svg>';
const stepIcon = (d) => '<svg class="ic" viewBox="0 0 256 256" fill="none" stroke="currentColor" stroke-width="16" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + d + '"/></svg>';
const STEP_ICON = {
  read: stepIcon("M128 72c-16-16-40-24-88-24v144c48 0 72 8 88 24 16-16 40-24 88-24V48c-48 0-72 8-88 24zM128 72v144"),
  edit: stepIcon("M160 48l48 48L96 208H48v-48zM136 72l48 48"),
  write: stepIcon("M152 32H64v192h128V72zM152 32v40h40M128 120v64M96 152h64"),
  run: stepIcon("M48 72l56 56-56 56M128 184h80"),
  find: stepIcon("M112 176a64 64 0 1 0 0-128 64 64 0 0 0 0 128zM160 160l52 52"),
  web: stepIcon("M128 220a92 92 0 1 0 0-184 92 92 0 0 0 0 184zM36 128h184M128 36c-52 52-52 132 0 184M128 36c52 52 52 132 0 184"),
  agent: stepIcon("M64 40v112M64 152a28 28 0 1 0 0 56 28 28 0 0 0 0-56zM192 48a28 28 0 1 0 0 56 28 28 0 0 0 0-56zM192 104c0 40-40 48-128 48"),
  think: stepIcon("M88 192h80M100 224h56M128 32a72 72 0 0 0-44 129c4 3 4 7 4 11h80c0-4 0-8 4-11a72 72 0 0 0-44-129z"),
  other: stepIcon("M128 40l76 44v88l-76 44-76-44V84zM128 128l76-44M128 128v88M128 128L52 84"),
};
const STEP_KIND = { Read: "read", Edit: "edit", MultiEdit: "edit", NotebookEdit: "edit", Write: "write", Bash: "run", PowerShell: "run",
  Grep: "find", Glob: "find", WebSearch: "web", WebFetch: "web", Task: "agent", Agent: "agent", Thinking: "think" };
function stepVerb(tool, running) {  // "" = a tool without a verb of its own: its name is shown instead
  const v = { Read: ["Reading", "Read", "Membaca"], Write: ["Writing", "Wrote", "Menulis"], Edit: ["Editing", "Edited", "Mengedit"],
    MultiEdit: ["Editing", "Edited", "Mengedit"], NotebookEdit: ["Editing", "Edited", "Mengedit"], Bash: ["Running", "Ran", "Menjalankan"],
    PowerShell: ["Running", "Ran", "Menjalankan"], Grep: ["Searching for", "Searched for", "Mencari"], Glob: ["Finding files", "Found files", "Mencari file"],
    WebSearch: ["Searching the web for", "Searched the web for", "Mencari di web"], WebFetch: ["Opening", "Opened", "Membuka"],
    Task: ["Agent", "Agent", "Agent"], Agent: ["Agent", "Agent", "Agent"], Skill: ["Using the skill", "Used the skill", "Memakai skill"],
    Thinking: ["Thinking", "Thought", "Berpikir"] }[tool];
  return v ? t(v[running ? 0 : 1], v[2]) : "";
}
function stepCount(kind, n) {  // a part of the sentence above a folded group
  const s = n === 1 ? "" : "s";
  return { read: t("read " + n + " file" + s, "membaca " + n + " file"), edit: t("edited " + n + " file" + s, "mengedit " + n + " file"),
    write: t("wrote " + n + " file" + s, "menulis " + n + " file"), run: t("ran " + n + " command" + s, "menjalankan " + n + " command"),
    find: t("searched " + (n === 1 ? "once" : n + " times"), "mencari " + n + " kali"), web: t("looked at " + n + " web source" + s, "melihat " + n + " sumber web"),
    agent: t("used " + n + " agent" + s, "memakai " + n + " agent"), think: t("thought", "berpikir"),
    other: t("used " + n + " other tool" + s, "memakai " + n + " tool lain") }[kind];
}
function stepsSentence(cards) {  // "Read 3 files, edited 2 files, ran 1 command · 1 failed"
  const seen = new Map();  // kind -> what it touched: the same file read twice is one file
  cards.filter(c => !c.classList.contains("nested")).forEach((c, i) => {
    const kind = c.dataset.kind, what = ["read", "edit", "write"].includes(kind) && c.dataset.path ? c.dataset.path : "#" + i;
    if (!seen.has(kind)) seen.set(kind, new Set());
    seen.get(kind).add(what);
  });
  if (seen.size > 1) seen.delete("think");
  const s = [...seen].map(([kind, set]) => stepCount(kind, set.size)).join(", ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
function stepsGroup() {
  if (steps && steps.el === lastNode()) return steps;
  sealSteps();
  const el = mk("div", "steps live"), head = mk("button", "steps-head"), body = mk("div", "steps-body");
  head.type = "button"; head.innerHTML = ICON_CARET; head.append(mk("span", "steps-sum"), mk("span", "steps-bad"));
  const g = steps = { el, head, body, cards: [] };
  head.onclick = () => { el.classList.toggle("open"); el.dataset.user = "1"; stepsSummary(g); };
  el.append(head, body);
  const stick = nearBottom(), empty = startPage();
  if (empty) empty.remove();
  place(el); lastLog = null;
  toBottom(stick);
  return g;
}
function stepsSummary(g) {
  if (bulk && g === steps) return;  // more steps follow: once is enough, when the group is complete
  const live = g.el.classList.contains("live"), open = g.el.classList.contains("open"), n = g.cards.length;
  const early = live ? g.cards.slice(0, -LIVE_ROWS) : [];
  g.cards.forEach((c, i) => c.classList.toggle("early", i < early.length && !c.classList.contains("run")));
  g.el.classList.toggle("single", live ? !early.length : n === 1);
  g.head.querySelector(".steps-sum").textContent = live ? t(early.length + " earlier step" + (early.length === 1 ? "" : "s"), early.length + " langkah sebelumnya")
    : stepsSentence(g.cards);
  // a command that failed and later worked is part of the way there: only what still fails stays in sight
  const wins = new Map(); g.cards.forEach((c, i) => { if (!c.classList.contains("err") && !c.classList.contains("run")) wins.set(stepKey(c), i); });
  g.cards.forEach((c, i) => c.classList.toggle("fixed", c.classList.contains("err") && wins.get(stepKey(c)) > i));
  const bad = g.cards.filter(c => c.classList.contains("err") && !c.classList.contains("fixed")).length;
  g.head.querySelector(".steps-bad").textContent = bad ? bad + t(" failed", " gagal") : "";
  g.head.setAttribute("aria-expanded", open ? "true" : "false");
  g.head.title = open ? t("Hide the steps", "Sembunyikan langkah") : t("Show every step", "Tampilkan semua langkah");
}
const stepKey = (c) => c.dataset.tool + " " + (c.dataset.path || c.querySelector(".what").title);
function sealSteps() {  // something else came after the group: fold it (what failed stays in sight)
  const g = steps;
  if (!g) return;
  steps = null;
  g.el.classList.remove("live");
  if (!g.el.dataset.user) g.cards.forEach(c => { if (!c.dataset.user) { stepShow(c, false); stepForget(c); } });
  stepsSummary(g);
}
function groupOf(card) {  // a result can come after its group was folded
  const el = card.closest(".steps");
  if (!el) return null;
  return steps && steps.el === el ? steps : { el, head: el.querySelector(".steps-head"), cards: [...el.querySelectorAll(":scope > .steps-body > .tool")] };
}
function addTool(card) {
  const g = stepsGroup(), stick = nearBottom();
  g.body.appendChild(card); g.cards.push(card); stepsSummary(g);
  toBottom(stick);
}
// The details of a step (a diff, the whole output) are drawn when it is opened, not before: a long conversation has
// thousands of steps, and nearly all of them stay closed.
function stepShow(card, on) {
  const line = card.querySelector(".line"), more = card.querySelector(".more"), parts = card._more || [];
  if (!parts.length) on = false;
  if (on) while (more.children.length < parts.length) more.appendChild(parts[more.children.length]());
  card.classList.toggle("show", on);
  if (parts.length) line.setAttribute("aria-expanded", on ? "true" : "false");
}
function stepForget(card) { card.querySelector(".more").textContent = ""; }  // a folded step: its details are drawn again when it is opened
function stepRow(tool, what, opts) {  // -> div.tool; opts: name, nested, kind
  const card = mk("div", "tool run" + (opts.nested ? " nested" : "")), head = mk("div", "head"), line = mk("button", "line");
  const kind = opts.kind || STEP_KIND[tool] || "other";
  card.dataset.kind = kind; card.dataset.tool = tool; card.dataset.name = opts.name || tool;
  line.type = "button"; line.disabled = true;
  const ic = mk("span", "tic"); ic.innerHTML = STEP_ICON[kind];
  const w = mk("span", "what", what); if (what) w.title = what;
  line.append(ic, mk("span", "verb", stepVerb(tool, true) || opts.name || tool), w, mk("span", "note"), mk("span", "took"));
  head.appendChild(line);
  const more = mk("div", "more");
  card.append(head, more);
  line.onclick = () => { card.dataset.user = "1"; if (card._open) card._open(); else stepShow(card, !card.classList.contains("show")); };
  return card;
}
function stepMore(card, draw) {  // something to open: the line becomes a button that does something. draw() -> one element
  (card._more = card._more || []).push(draw);
  if (card.classList.contains("show")) card.querySelector(".more").appendChild(draw());
  const line = card.querySelector(".line"); line.disabled = false;
  if (!line.hasAttribute("aria-expanded")) line.setAttribute("aria-expanded", "false");
}
function stepDone(card, ev) {
  card.classList.remove("run");
  if (ev.error) card.classList.add("err");
  const verb = stepVerb(card.dataset.tool, false);
  if (verb) card.querySelector(".verb").textContent = verb;
  if (ev.note) card.querySelector(".note").textContent = ev.note;
  if (ev.took) card.querySelector(".took").textContent = ev.took;
}
const DIFF_FOLD = 16;  // rows of an edit shown at first
function diffView(path, diff) {  // rows from the server: [[number, sign, text], …]
  const box = mk("div", "dl step-diff"), rows = [];
  diff.rows.forEach(([no, sign, text], i) => {
    const row = mk("div", sign === "+" ? "a" : sign === "-" ? "r" : sign === "@" ? "gap" : ""), c = mk("span", "c", text || " ");
    row.append(mk("span", "n", no == null ? "" : String(no)), mk("span", "sg", sign === "@" ? "⋯" : sign.trim()), c);
    if (i >= DIFF_FOLD) row.classList.add("rest");
    if (sign !== "@") rows.push({ sign, text, el: c });
    box.appendChild(row);
  });
  paintRows(rows, hlLang(path));
  const wrap = mk("div", "diffwrap"); wrap.appendChild(box);
  const hidden = Math.max(0, diff.rows.length - DIFF_FOLD);
  if (hidden > 3) {
    box.classList.add("folded");
    const b = mk("button", "morerows", t("Show " + hidden + " more lines", "Tampilkan " + hidden + " baris lagi")); b.type = "button";
    b.onclick = () => { box.classList.remove("folded"); b.remove(); };
    wrap.appendChild(b);
  }
  if (diff.more) wrap.appendChild(mk("div", "cutrows", t("… and " + diff.more + " more lines (open the file to see them)", "… dan " + diff.more + " baris lagi (buka filenya untuk melihat)")));
  return wrap;
}
function sumEl(add, del) {
  const s = mk("span", "pm");
  if (add) s.appendChild(mk("span", "add", "+" + add));
  if (del) s.appendChild(mk("span", "del", "−" + del));
  return s;
}
const oneLine = (s) => String(s || "").split("\n").map(x => x.trim()).filter(Boolean).join(" ⏎ ");
function toolRow(ev) {  // event "tool" -> its line
  const tool = ev.tool || ev.name || "", shell = tool === "Bash" || tool === "PowerShell";
  const card = stepRow(tool, shell ? oneLine(ev.copy) || ev.summary : ev.path || ev.summary || "", { name: ev.name, nested: ev.nested });
  if (ev.path) card.dataset.path = ev.path;
  if (shell) {
    card.dataset.desc = ev.desc || "";
    if (ev.desc) stepMore(card, () => mk("p", "desc", ev.desc));
    if (ev.copy) {
      if (ev.copy.length > 72 || ev.copy.includes("\n")) {  // a short one is already on the line itself
        stepMore(card, () => { const cmd = mk("pre", "cmd"); cmd.appendChild(mk("code", "language-sh", ev.copy)); hlBlock(cmd); return cmd; });
      }
      card.querySelector(".head").appendChild(copyBtn(t("Copy command", "Salin command"), () => ev.copy));
    }
  }
  if (ev.add || ev.del) card.querySelector(".note").replaceWith(sumEl(ev.add, ev.del));
  if (ev.diff && ev.diff.rows.length) {
    stepMore(card, () => diffView(ev.path || "", ev.diff));
    if (!replaying) stepShow(card, true);  // an edit is what you want to see as it happens; it folds with its group
  } else if (ev.detail && !shell && !ev.diff && ev.add == null) {
    stepMore(card, () => { const pre = mk("pre", "detail"); pre.innerHTML = ev.detail; return pre; });
  }
  if (tool === "Read" && ev.path) {
    const line = card.querySelector(".line"); line.disabled = false; line.title = t("Open this file", "Buka file ini");
    card._open = () => openFile(ev.path);
  }
  return card;
}
function outView(text, error) {
  const lines = text.split("\n"), long = error && lines.length > 14;
  const out = mk("pre", "out" + (error ? " err" : ""), long ? "…\n" + lines.slice(-12).join("\n") : text);
  if (!long) return out;
  const box = mk("div", "outwrap"), all = mk("button", "morerows", t("Show the full output", "Tampilkan output lengkap")); all.type = "button";
  all.onclick = () => { out.textContent = text; all.remove(); };
  box.append(all, out);
  return box;
}
function toolResult(card, ev) {
  const quiet = card.dataset.kind === "read" || card.dataset.kind === "edit" || card.dataset.kind === "write";
  const text = ev.full || ev.summary || "";
  const denied = ev.error && card.dataset.denied === "1";
  stepDone(card, denied ? { error: true, note: t("not allowed", "tidak diizinkan") } : ev);
  if (denied) card.querySelector(".verb").textContent = stepVerb(card.dataset.tool, true) || card.dataset.name;  // it was never run
  else if (ev.error || (!quiet && text)) {
    if (ev.error) card._open = null;
    stepMore(card, () => outView(text, ev.error));
  }
  const g = groupOf(card);
  if (ev.error && !denied && !replaying && g && g.el.classList.contains("live")) stepShow(card, true);
  if (g) stepsSummary(g);
}
function askCall(ev) { return ev.facts && ev.facts.call ? tools.get(ev.facts.call) : null; }
function placeAsk(ev, card) {  // a permission belongs to its step: under that line, not after the group
  const row = askCall(ev), g = row && groupOf(row);
  if (!g || !g.el.classList.contains("live")) { add(card); return; }
  const stick = nearBottom();
  stepShow(row, false);
  row.classList.add("asking"); row.after(card);
  toBottom(stick);
}
function askDone(ev, no) {
  const row = askCall(ev);
  if (!row) return;
  row.classList.remove("asking");
  if (no) row.dataset.denied = "1";
  const g = groupOf(row);
  if (!no && g && g.el.classList.contains("live") && ev.facts.diff) stepShow(row, true);
}
function askBody(ev) {  // what the permission is about: the command, or the change itself
  const f = ev.facts, box = mk("div", "body facts");
  if (f.command != null) {
    if (f.desc) box.appendChild(mk("p", "desc", f.desc));
    const pre = mk("pre", "cmd"); pre.appendChild(mk("code", "language-sh", f.command)); hlBlock(pre); box.appendChild(pre);
  } else if (f.diff && f.diff.rows.length) {
    const head = mk("div", "fhead"); head.append(mk("span", "p", f.path || ""), sumEl(f.add, f.del)); box.append(head, diffView(f.path || "", f.diff));
  } else return null;
  (f.why || []).forEach(x => box.appendChild(mk("p", "why", x)));
  return box;
}
function nowDoing() {  // for the line above the message box: the step that is running, in words
  const row = [...tools.values()].reverse().find(c => c.classList.contains("run") && c.isConnected && !c.closest(".far"));
  if (row) return row.querySelector(".verb").textContent + " " + (row.dataset.desc || row.querySelector(".what").textContent);
  return draftReply() ? t("Writing the answer", "Menulis jawaban") : t("Thinking", "Berpikir");
}
