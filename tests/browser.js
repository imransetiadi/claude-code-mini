// The page itself in a real browser (Chromium through Playwright), started by tests/browser.py:
//   node browser.js <url> <output folder> <facts as JSON>
// Prints "ok   name" / "FAIL name" lines, like the other suites. A failed check also leaves a screenshot.
"use strict";
const net = require("net");
const path = require("path");
const { chromium, devices } = require("playwright");

const [url, out, factsJson] = process.argv.slice(2);
const facts = JSON.parse(factsJson);  // what browser.py prepared: {old: number of older conversations, pinned: id, ...}
let page, failed = 0, shots = 0;

async function check(name, test) {  // test: async function; it passes unless it throws or returns false
  let why = "";
  try { if (await test() === false) why = "not true"; } catch (e) { why = String((e && e.message) || e).split("\n").slice(0, 6).join(" | "); }
  console.log((why ? "FAIL " : "ok   ") + name + (why ? "  [" + why + "]" : ""));
  if (why) {
    failed += 1;
    await page.screenshot({ path: path.join(out, "browser-fail-" + (shots += 1) + ".png") }).catch(() => {});
  }
}
function same(got, want, what) {
  if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error((what || "value") + ": " + JSON.stringify(got) + ", expected " + JSON.stringify(want));
}
const box = () => page.locator("#input");
const idle = () => page.waitForFunction(() => document.getElementById("working").hidden, null, { timeout: 60000 });
async function say(text) {
  await box().fill(text);
  await box().press("Enter");
}
async function answered(text) {
  await page.locator("#chat .reply .md", { hasText: text }).last().waitFor({ timeout: 60000 });
  await idle();
}
async function openPage() {
  await page.goto(url);
  await page.locator("#conn", { hasText: "connected" }).waitFor({ timeout: 30000 });
}
async function reload() {
  await page.reload();
  await page.locator("#conn", { hasText: "connected" }).waitFor({ timeout: 30000 });
  await page.waitForTimeout(300);  // the replay of the conversation
}
// A connection to the app that can go silent the way it does for a phone whose screen is off: nothing arrives any more, and
// nobody is told (no FIN, no RST). wake() lets new connections through; the old ones stay dead.
function sleepyConnection(port) {
  let asleep = false;
  const pairs = new Set();
  const server = net.createServer((phone) => {
    const app = net.connect(port, "127.0.0.1"), pair = { dead: false };
    pairs.add(pair);
    phone.on("data", (d) => { if (!pair.dead && !asleep) app.write(d); });
    app.on("data", (d) => { if (!pair.dead && !asleep) phone.write(d); });
    phone.on("close", () => app.destroy());
    app.on("close", () => { if (!pair.dead) phone.destroy(); });
    for (const s of [phone, app]) s.on("error", () => { /* closed by the other side */ });
  });
  return new Promise((done) => server.listen(0, "127.0.0.1", () => done({
    port: server.address().port, sleep() { asleep = true; for (const p of pairs) p.dead = true; }, wake() { asleep = false; }, close() { server.close(); } })));
}
const rows = () => page.locator("#sessions .sess").count();
const row = (title) => page.locator("#sessions .sess .open", { hasText: title }).first();

(async () => {
  const browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));  // CI: the installed Chrome also does
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: "en-US" });
  page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("dialog", (d) => d.accept());
  const foreign = [];
  page.on("request", (r) => { if (/^(https?|wss?):/.test(r.url()) && new URL(r.url()).host !== new URL(url).host) foreign.push(r.url()); });

  await openPage();
  await check("B1 the page connects and shows the start page", async () => {
    await page.locator("#chat .empty").waitFor();
    same(await box().inputValue(), "", "message box");
  });

  // ---- send a message, answer a permission, look at the changes
  await check("B2 a typed message gets its answer, and the box is empty again", async () => {
    await say("[[say:Hello **world**]]");
    await answered("Hello world");
    same(await page.locator("#chat .reply .md strong").last().innerText(), "world", "markdown");
    same(await box().inputValue(), "", "message box");
  });
  await check("B3 a permission card is answered with the keyboard, and the command runs", async () => {
    await say("[[sh:echo one > from-browser.txt]]");
    const card = page.locator(".ask:not(.done)");
    await card.waitFor({ timeout: 60000 });
    if (!(await card.innerText()).includes("from-browser.txt")) throw new Error("the card doesn't show the command");
    await page.keyboard.press("Enter");  // the focus is on "Yes"
    await answered("SELESAI");
    same(await page.locator(".ask.done .chosen").count(), 1, "chosen answers");
  });
  await check("B4 No with a reason: the reason field opens and is sent", async () => {
    await say("[[sh:echo two > refused.txt]]");
    const card = page.locator(".ask:not(.done)");
    await card.waitFor({ timeout: 60000 });
    await card.locator('.opts button[data-value="no"]').click();
    await card.locator(".reason input").fill("not that file");
    await card.locator(".reason input").press("Enter");
    await page.locator(".ask.done .answer", { hasText: "not that file" }).waitFor({ timeout: 30000 });
    await idle();
    await page.locator(".tool", { hasText: "refused.txt" }).filter({ hasText: "not allowed" }).waitFor();  // it never ran, so it did not fail
  });
  await check("B5 an edit shows up in the Changes panel with its diff", async () => {
    await say("[[edit:" + facts.file + '|"halo"|"hello there"]]');
    await page.locator(".ask:not(.done)").waitFor({ timeout: 60000 });
    await page.keyboard.press("Enter");
    await answered("SELESAI");
    await page.locator("#gitbtn").click();
    await page.locator("#changes", { hasText: "hello there" }).waitFor({ timeout: 30000 });
    await page.locator("#chgclose").click();
  });

  // ---- history and switching conversations
  await check("B6 a conversation gets another name in the history", async () => {
    const cur = page.locator("#sessions .sess.on");
    await cur.hover();
    await cur.locator('.acts button[title="Rename"]').click();
    await page.locator("#sessions .rename").fill("First chat");
    await page.locator("#sessions .rename").press("Enter");
    await row("First chat").waitFor({ timeout: 30000 });
  });
  await check("B6b + New starts an empty conversation, the history opens the old one again", async () => {
    await page.locator("#sidenew").click();
    await page.locator("#chat .empty").waitFor({ timeout: 60000 });
    await row("First chat").click();
    await page.locator("#chat .reply .md", { hasText: "Hello world" }).waitFor({ timeout: 60000 });
    await page.locator("#chat .empty").waitFor({ state: "detached" });
  });
  await check("B7 the history lists the newest conversations plus the pinned old one", async () => {
    await page.locator("#sessions .sess-group", { hasText: "Pinned" }).waitFor();
    await page.locator("#sessions .sess .open", { hasText: facts.pinnedTitle }).waitFor();
    if (await rows() >= facts.old) throw new Error("everything was loaded at once: " + await rows());
  });
  await check("B8 scrolling to the bottom loads the older ones, and the list stays where it was", async () => {
    const top = await page.evaluate(() => { const n = document.getElementById("sessions"); n.scrollTop = n.scrollHeight; return n.scrollTop; });
    await page.waitForFunction((n) => document.querySelectorAll("#sessions .sess").length >= n, facts.old, { timeout: 30000 });
    const now = await page.evaluate(() => document.getElementById("sessions").scrollTop);
    if (Math.abs(now - top) > 5) throw new Error("scrolled from " + top + " to " + now);
    await row(facts.oldestTitle).waitFor();
    same(await page.locator("#sessolder").count(), 0, "buttons for older conversations");
  });
  await check("B9 searching covers conversations that aren't loaded yet", async () => {
    await reload();
    await page.locator("#sessolder").waitFor({ state: "attached" });
    await page.locator("#sesssearch").fill(facts.oldestTitle);
    await row(facts.oldestTitle).waitFor({ timeout: 30000 });
    await page.locator("#sesssearch").fill("");
  });

  // ---- text that isn't sent yet
  await check("B10 unsent text survives a reload", async () => {
    await box().fill("draft one\nsecond line");
    await reload();
    same(await box().inputValue(), "draft one\nsecond line", "message box");
  });
  await check("B11 every conversation keeps its own unsent text", async () => {
    await row(facts.pinnedTitle).click();
    await page.locator("#chat .convtitle", { hasText: facts.pinnedTitle }).waitFor({ timeout: 60000 });
    same(await box().inputValue(), "", "message box of the other conversation");
    await box().fill("draft two");
    await row("First chat").click();
    await page.locator("#chat .reply .md", { hasText: "Hello world" }).waitFor({ timeout: 60000 });
    same(await box().inputValue(), "draft one\nsecond line", "message box after going back");
    same(await page.locator("#runlist .sess").count(), 0, "conversations opened in parallel by quick clicks");
  });
  await check("B12 text that was sent doesn't come back", async () => {
    await box().press("End");
    await say("[[say:sent now]]");
    await answered("sent now");
    await reload();
    same(await box().inputValue(), "", "message box");
  });

  // ---- the "/" menu
  const menu = () => page.locator('#sugg [role="option"]');
  const chosen = () => page.locator('#sugg [aria-selected="true"] b').innerText();
  await check("B13 / shows what is used often first, then groups; removed commands stay out", async () => {
    await box().pressSequentially("/");
    await menu().first().waitFor();
    const heads = await page.locator("#sugg .group").allInnerTexts(), names = await page.locator('#sugg [role="option"] b').allInnerTexts();
    same(heads.slice(0, 3), ["Often used", "Conversation", "Changes and Git"], "headings");
    same(names.length, new Set(names).size, "every command once");
    for (const gone of ["/agents", "/heapdump"]) if (names.includes(gone)) throw new Error(gone + " is in the menu");
    for (const there of ["/clear", "/model", "/wrapped", "/code-review"]) if (!names.includes(there)) throw new Error(there + " is missing");
  });
  await check("B14 the arrows walk over the headings, Enter picks", async () => {
    for (let i = 0; i < 8; i++) await box().press("ArrowDown");  // eight often used ones, then the next group
    const name = await chosen();
    await box().press("Enter");
    same(await box().inputValue(), name + " ", "message box");
    same(await page.locator("#sugg").isHidden(), true, "menu closed");
    await box().fill("");
  });
  await check("B15 letters narrow the list down: names that start with them first", async () => {
    await box().pressSequentially("/rev");
    await page.waitForFunction(() => { const b = document.querySelectorAll('#sugg [role="option"] b'); return b.length && [...b].every(x => x.textContent.includes("rev")); });
    await box().fill("");
    await box().pressSequentially("/mod");
    await page.waitForFunction(() => { const b = document.querySelector('#sugg [aria-selected="true"] b'); return b && b.textContent.startsWith("/mod"); });
    await box().press("Escape");
    same(await page.locator("#sugg").isHidden(), true, "menu closed");
    await box().fill("");
  });
  await check("B16 another name of a command runs with one Enter", async () => {
    await box().pressSequentially("/new");
    await menu().first().waitFor();
    same(await chosen(), "/clear", "suggested command");
    await box().press("Enter");
    await page.locator("#chat .empty").waitFor({ timeout: 60000 });
  });

  // ---- two conversations at the same time
  await check("B17 a new conversation while Claude waits for an answer runs next to it, and a reload stays in it", async () => {
    await say("[[sh:echo three > parallel.txt]]");
    await page.locator(".ask:not(.done)").waitFor({ timeout: 60000 });
    await page.locator("#sidenew").click();
    await page.locator('#choiceopts button[value="same"]').click();
    await page.locator("#runlist .sess").nth(1).waitFor({ timeout: 30000 });
    await page.locator("#chat .empty").waitFor({ timeout: 60000 });
    await reload();
    same(await page.locator("#chat .empty").count(), 1, "start page after the reload");
    await page.locator("#runlist .sess:not(.on) .open").click();
    await page.locator(".ask:not(.done)").waitFor({ timeout: 30000 });
    await page.keyboard.press("1");
    await answered("SELESAI");
  });

  // ---- what Claude does: its plan, its steps, the colours; the start page; jumping between questions
  await check("B40 the plan is in view while Claude works, and lists its items", async () => {
    await page.locator("#sidenew").click();
    await page.locator("#chat .empty").waitFor({ timeout: 60000 });
    await say("Work through the plan");
    await page.locator("#plan .plan-line", { hasText: "1 of 2" }).filter({ hasText: "Adding the tax" }).waitFor({ timeout: 60000 });
    await page.locator("#plan .plan-line").click();
    same(await page.locator("#plan li.completed .txt").allInnerTexts(), ["Read the code"], "finished items");
  });
  await check("B41 a permission stands under its step and shows the change, with the changed words marked", async () => {
    const card = page.locator(".steps .tool[data-kind='edit'] + .ask:not(.done)");
    await card.waitFor({ timeout: 60000 });
    same(await card.locator(".dl .r .c").innerText(), "    result = sum(prices)  # no tax yet", "removed line");
    if (!(await card.locator(".dl .a .ch").allInnerTexts()).join("").includes("1.11")) throw new Error("1.11 isn't marked as changed");
    await page.waitForFunction(() => { const m = document.getElementById("main"); return m.scrollHeight - m.scrollTop - m.clientHeight < 4; }, null, { timeout: 5000 });  // the whole card is in view
    await card.locator('.opts button[data-value="yes"]').click();
  });
  await check("B42 finished steps fold into one sentence; a failed one stays in sight", async () => {
    await answered("The tax is in");
    const groups = page.locator(".steps");
    same(await groups.nth(0).locator(".steps-sum").innerText(), "Read 1 file, edited 1 file", "first group");
    same(await groups.nth(0).locator(".tool:visible").count(), 0, "lines of the folded group");
    same(await groups.nth(1).locator(".tool.err:visible").count(), 1, "the failed command");
    same(await page.locator("#chat .tool", { hasText: /TaskCreate|TaskUpdate|Plan/ }).count(), 0, "steps for the plan's own tools");
    await groups.nth(0).locator(".steps-head").click();
    same(await groups.nth(0).locator(".tool:visible .verb").allInnerTexts(), ["Thought", "Read", "Edited"], "lines after a click");
  });
  await check("B43 a click on a read step opens the file, in colour", async () => {
    await page.locator('.tool[data-kind="read"] .line').first().click();
    await page.locator("#sheet .fv .xk", { hasText: "def" }).waitFor({ timeout: 30000 });
    same(await page.locator("#sheet .fv .c").first().innerText(), "def total(prices):", "first line");
    await page.keyboard.press("Escape");
  });
  await check("B44 code in an answer has colours and keeps its exact text", async () => {
    const pre = page.locator(".reply .md pre").last();
    same(await pre.innerText(), "def total(prices):  # with tax\n    return sum(prices) * 1.11", "code");
    same([await pre.locator(".xk").count(), await pre.locator(".xc").innerText()], [2, "# with tax"], "keywords and comment");
  });
  await check("B45 a finished plan goes away with the next message; Alt+arrows jump between questions", async () => {
    await page.locator("#plan", { hasText: "Plan finished" }).waitFor();
    await page.setViewportSize({ width: 1280, height: 420 });
    await say("[[say:Second answer]]"); await answered("Second answer");
    same(await page.locator("#plan").isHidden(), true, "plan hidden");
    await say("[[say:Third answer]]"); await answered("Third answer");
    await box().fill("half a message");
    await page.evaluate(async () => {  // pressed quickly, while the page still grows as it does when Claude is writing
      const frame = () => new Promise((done) => window.requestAnimationFrame(done)), last = document.getElementById("chat").lastElementChild;
      const up = () => document.getElementById("input").dispatchEvent(new window.KeyboardEvent("keydown", { key: "ArrowUp", altKey: true, bubbles: true, cancelable: true }));
      up();
      for (let i = 1; i <= 12; i++) { await frame(); last.style.paddingBottom = 6 * i + "px"; if (i === 2 || i === 4) up(); }
    });
    const inView = (text) => page.waitForFunction((want) => {
      const q = [...document.querySelectorAll("#chat .user")].find(x => x.textContent.includes(want)), r = q.getBoundingClientRect();
      return r.top >= document.getElementById("main").getBoundingClientRect().top && r.top < 200;
    }, text, { timeout: 10000 });
    await inView("Work through the plan");
    same(await box().inputValue(), "half a message", "message box");
    await page.evaluate(() => { document.getElementById("main").scrollTop += 160; });
    await page.locator("#qtext", { hasText: "Work through the plan" }).waitFor();
    await page.locator("#qtext").click();
    await inView("Work through the plan");
    await box().fill(""); await page.setViewportSize({ width: 1280, height: 800 });
  });
  await check("B46 the start page offers the last conversations and what is not committed", async () => {
    await page.locator("#sidenew").click();
    await page.locator("#chat .startbox", { hasText: "Not committed yet" }).filter({ hasText: "total.py" }).waitFor({ timeout: 60000 });
    await page.locator("#chat .startbox .again", { hasText: "Third answer" }).click();  // the history names a conversation after its latest message
    await page.locator("#chat .steps-sum", { hasText: "Read 1 file, edited 1 file" }).waitFor({ timeout: 60000 });  // told again from the history
    same(await page.locator("#plan").isHidden(), true, "the finished plan");
  });
  await check("B47 a conversation takes one line in the history", async () => {
    const tall = await page.evaluate(() => Math.max(...[...document.querySelectorAll("#sessions .sess")].slice(0, 12).map(x => x.offsetHeight)));
    if (tall > 40) throw new Error("a row is " + tall + " px high");
  });

  // ---- a long conversation: the newest messages are drawn first, the ones above when the page has time or you come near
  const num = (n) => String(n).padStart(3, "0");
  await context.addInitScript(() => {  // "hold": the page never finds time to draw what waits, so the checks below don't depend on speed
    try { if (window.sessionStorage.getItem("hold")) window.requestIdleCallback = () => 0; } catch (e) { /* the frame of a diagram has no storage */ }
  });
  const hold = async (on) => { await page.evaluate((v) => window.sessionStorage.setItem("hold", v), on ? "1" : ""); await reload(); };
  const parts = () => page.locator("#chat .part.wait").count();
  const drawnQuestions = () => page.evaluate(() => [...document.querySelectorAll("#chat .user")].map((q) => q.textContent.slice(0, 17)));
  const everyQuestion = Array.from({ length: facts.long }, (_, i) => "Long question " + num(i + 1));
  await check("B51 a long conversation from the history: the newest answer comes first, then every question is there, in order", async () => {
    await page.locator("#sesssearch").fill("Long question " + num(facts.long));
    await page.evaluate(() => {  // what the page shows the moment the conversation is there
      new window.MutationObserver((_, me) => {
        const all = [...document.querySelectorAll("#chat .user")];
        if (!all.length || !all[0].textContent.startsWith("Long")) return;
        window.firstLook = { last: all[all.length - 1].textContent.slice(0, 17), waiting: document.querySelectorAll("#chat .part.wait").length }; me.disconnect();
      }).observe(document.getElementById("chat"), { childList: true, subtree: true });
    });
    await row("Long question").click({ timeout: 30000 });
    await page.locator("#chat .reply .md", { hasText: "Long answer " + num(facts.long) }).waitFor({ timeout: 60000 });
    await page.locator("#sesssearch").fill("");
    const look = await page.evaluate(() => window.firstLook);
    same(look.last, "Long question " + num(facts.long), "last question at the first look");
    if (!look.waiting) throw new Error("everything was drawn at once");
    await page.waitForFunction(() => !document.querySelector("#chat .part.wait"), null, { timeout: 30000 });
    same(await drawnQuestions(), everyQuestion, "questions");
    const gap = await page.evaluate(() => { const m = document.getElementById("main"); return m.scrollHeight - m.scrollTop - m.clientHeight; });
    if (gap > 2) throw new Error("not at the newest message: " + gap + " px above it");
  });
  await check("B52 Alt+up goes back question by question, also to those that weren't drawn yet, and each stands at the top", async () => {
    await hold(true);
    if (!await parts()) throw new Error("nothing waits");
    const before = (await drawnQuestions()).length, last = facts.long - before - 3;  // three that aren't drawn yet
    await box().press("Alt+ArrowUp");  // to the first one above what is in view
    const from = await (await page.waitForFunction(() => { const q = document.querySelector("#chat .user.found"); return q && +q.textContent.slice(14, 17); }, null, { timeout: 10000 })).jsonValue();
    for (let n = from; n >= last; n -= 1) {
      if (n !== from) await box().press("Alt+ArrowUp");
      await page.waitForFunction((want) => {
        const q = [...document.querySelectorAll("#chat .user")].find((x) => x.textContent.startsWith(want));
        return q && Math.abs(q.getBoundingClientRect().top - document.getElementById("main").getBoundingClientRect().top - 12) < 3;
      }, "Long question " + num(n), { timeout: 10000 });
    }
    if (!await parts()) throw new Error("nothing waits any more");
    await page.evaluate(() => { document.getElementById("main").scrollTop += 160; });
    await page.locator("#qcount", { hasText: last + "/" + facts.long }).waitFor({ timeout: 10000 });  // those that wait count too
  });
  await check("B53 the browser's own search and /copy N reach what wasn't drawn yet", async () => {
    await hold(true);
    const blocks = await page.locator("#chat pre[data-copy]").count();
    if (!await parts() || blocks >= facts.long) throw new Error("nothing waits: " + blocks);
    await page.evaluate(() => document.dispatchEvent(new window.KeyboardEvent("keydown", { key: "f", ctrlKey: true, bubbles: true })));
    same(await parts(), 0, "parts that still wait");
    same(await drawnQuestions(), everyQuestion, "questions");
    same(await page.evaluate(() => { window.getSelection().removeAllRanges(); return window.find("Long answer 001"); }), true, "found by the browser");
    await page.evaluate(() => { window.getSelection().removeAllRanges(); });
    await hold(true);
    const first = await page.evaluate(() => Math.min(...[...document.querySelectorAll("#chat pre[data-copy]")].map((x) => +x.dataset.copy)));
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    await say("/copy " + (first - 1));  // the block just above what is drawn
    await page.waitForFunction(() => window.navigator.clipboard.readText().then((x) => /^step = \d+\s*$/.test(x)), null, { timeout: 10000 });
  });
  await check("B54 the output of a step is drawn when you open the step", async () => {
    const group = page.locator("#chat .steps").last();
    same(await group.locator("pre.out").count(), 0, "outputs drawn before anyone looks");
    await group.locator(".steps-head").click();
    await group.locator(".tool", { hasText: "step" + num(facts.long) }).locator(".line").click();
    await group.locator("pre.out", { hasText: "Long output " + num(facts.long) + " line 4" }).waitFor();
    await hold(false);
    await row("Third answer").click();
    await page.locator("#chat .reply .md", { hasText: "Third answer" }).waitFor({ timeout: 60000 });
  });

  // ---- the update bar (the update itself runs in tests/install.py; here the server's answers are made up)
  await check("B56 find in the conversation: every place once, on to the next and back, nothing that can't be seen", async () => {
    await say("[[say:pebble one\\n\\n- **peb**ble two\\n\\n```python\\npebble = 3\\n```\\n]]");
    await answered("pebble one");
    await page.locator("#morebtn").click();
    await page.locator("#moremenu button", { hasText: "Find in this conversation" }).click();
    await page.locator("#findtext").fill("Pebble");
    const count = async (want) => { await page.waitForFunction((w) => document.getElementById("findcount").textContent === w, want, { timeout: 5000 }); };
    await page.waitForFunction(() => /^\d+\/\d+$/.test(document.getElementById("findcount").textContent));
    const [at, all] = (await page.locator("#findcount").textContent()).split("/").map(Number);
    same(all, 5, "places");  // two in the question, three in the answer, one of those half bold
    await page.locator("#findtext").press("Enter"); await count(at % all + 1 + "/" + all);
    await page.locator("#findprev").click(); await count(at + "/" + all);
    await page.locator("#findtext").fill("[[say:");  // everywhere in this long page: only what is on it
    await page.waitForFunction(() => / not found|\d+\/\d+/.test(" " + document.getElementById("findcount").textContent));
    const unseen = await page.evaluate(() => [...(window.CSS.highlights.get("found") || [])].filter((r) => !r.startContainer.parentElement.checkVisibility()).length);
    same(unseen, 0, "found where nothing can be seen");
    await page.locator("#findtext").press("Escape");
    same(await page.locator("#find").isVisible(), false, "bar after Esc");
    same(await page.evaluate(() => window.CSS.highlights.size), 0, "marks after Esc");
  });
  await check("B57 the help window: /help opens it, a word narrows it down, a click puts the command in the message box", async () => {
    await say("/help");
    const help = page.locator("#sheet"), rows = help.locator("dl > div:visible");
    await help.locator(".cmdname", { hasText: "/diff" }).first().waitFor();
    const all = await rows.count();
    if (all < 60) throw new Error("only " + all + " rows");
    await help.locator("input").fill("worktree");
    const some = await rows.count();
    if (!some || some > 12) throw new Error(some + " rows for worktree");
    await help.locator("input").fill("nothing has this");
    same(await help.getByText("Nothing matches.").isVisible(), true, "says that nothing matches");
    await help.locator("input").fill("/diff");
    await help.locator(".cmdname", { hasText: "/diff" }).first().click();
    same([await help.isVisible(), await box().inputValue()], [false, "/diff "], "after the click");
    await box().fill("");
  });
  await check("B58 /status: a name and a value on every row", async () => {
    await say("/status");
    const facts = page.locator("#chat dl.facts").last();
    await facts.waitFor();
    const names = await facts.locator("dt").allTextContents(), values = await facts.locator("dd").allTextContents();
    same(names.length === values.length && names.includes("Model") && values.every((v) => v.trim()), true, names.join() + " " + values.join());
  });
  await check("B18 the update bar: from the menu to the restart, then the page comes back with the draft", async () => {
    const answers = { check: { state: "available", url: "https://github.com/x/y/releases/tag/v99.0.0" }, start: { state: "ready" }, restart: { state: "restarting" }, status: { state: "" } };
    const asked = [];
    await page.route("**/api/update", (route) => {
      const op = route.request().postDataJSON().op;
      asked.push(op);
      route.fulfill({ json: { ok: true, version: "99.0.0", current: "1.0.0", can: true, line: "", log: "", waiting: [], run: "another process", ...answers[op] } });
    });
    await page.locator("#morebtn").click();
    await page.locator("#moremenu button", { hasText: "Check for updates" }).click();
    await page.locator("#noticeText", { hasText: "Version 99.0.0 is available (you have 1.0.0)" }).waitFor();
    same(await page.locator("#noticeCopy a").getAttribute("rel"), "noopener noreferrer", "link to the release");
    await page.locator("#noticeCopy button", { hasText: "Update now" }).click();
    await page.locator("#noticeText", { hasText: "Version 99.0.0 is installed" }).waitFor();
    await box().fill("typed before the restart");
    const back = page.waitForEvent("load", { timeout: 30000 });
    await page.locator("#noticeCopy button", { hasText: "Restart now" }).click();
    await page.locator("#restart", { hasText: "Restarting with version 99.0.0" }).waitFor();
    await back;
    await page.unroute("**/api/update");
    await page.locator("#conn", { hasText: "connected" }).waitFor({ timeout: 30000 });
    await page.waitForTimeout(300);
    same(await box().inputValue(), "typed before the restart", "message box");
    same(await page.locator("#notice").isHidden(), true, "bar closed");
    same(asked, ["check", "start", "restart", "status"], "questions to the server");
    await box().fill("");
  });

  // ---- back up and restore
  await check("B19 the backup is a download, and its own conversations aren't restored twice", async () => {
    await page.locator("#morebtn").click();
    await page.locator("#moremenu button", { hasText: "Back up and restore" }).click();
    await page.locator("#sheet .bk-list .bk-check").first().waitFor();
    if (!(await page.locator("#sheet .bk-out").first().innerText()).includes("API key")) throw new Error("doesn't say what is left out");
    const download = page.waitForEvent("download");
    await page.locator("#sheet button", { hasText: "Download the backup" }).click();
    const file = path.join(out, "from-browser.zip");
    await (await download).saveAs(file);
    await page.setInputFiles("#backupfile", file);
    await page.locator("#sheet button.primary", { hasText: "Restore" }).click();
    await page.locator("#sheet .bk-out.ok", { hasText: "0 conversations restored" }).waitFor();
    if (!/(\d+) conversations were here already/.test(await page.locator("#sheet .bk-out.ok").innerText())) throw new Error("doesn't say they are here");
    await page.locator("#sheet button.primary", { hasText: "Done" }).click();
    same(await page.locator("#sheet").isVisible(), false, "dialog open");
  });
  await check("B26 a file from another computer: folder to choose, risky settings one by one, and its names are only text", async () => {
    await page.locator("#morebtn").click();
    await page.locator("#moremenu button", { hasText: "Back up and restore" }).click();
    await page.locator("#sheet button", { hasText: "Choose a backup file" }).waitFor();
    await page.setInputFiles("#backupfile", facts.file);
    await page.locator("#sheet .empty-u", { hasText: "can't be restored" }).waitFor();
    await page.locator("#sheet button", { hasText: "Back" }).click();
    await page.locator("#sheet button", { hasText: "Choose a backup file" }).waitFor();
    await page.setInputFiles("#backupfile", facts.backup);
    const folder = page.locator("#sheet .bk-to input");
    await folder.waitFor();
    same(await folder.inputValue(), path.join(facts.home, "shop"), "proposed folder");
    await folder.fill(path.join(facts.home, "shop two"));
    const risky = page.locator("#sheet .bk-check", { hasText: "Makes Claude ask less" });
    same(await risky.count(), 2, "risky settings");
    same(await risky.locator("input").evaluateAll((l) => l.map((x) => x.checked)), [false, false], "ticked by themselves");
    await risky.filter({ hasText: "/guard" }).locator("input").check();
    await page.locator("#sheet button.primary", { hasText: "Restore" }).click();
    await page.locator("#sheet .bk-out.ok", { hasText: "1 conversation restored" }).waitFor();
    same(await page.locator("#sheet img").count(), 0, "pictures from a name");
    await page.locator("#sheet button.primary", { hasText: "Done" }).click();
  });

  await check("B48 two tabs with the same conversation don't take each other's unsent text", async () => {
    const first = page, second = await context.newPage();
    second.on("dialog", (d) => d.accept());
    // "connected" comes before the unsent text is in the box; an empty box is only sure after a while
    const has = async (text, what) => {
      if (text) await page.waitForFunction((v) => document.getElementById("input").value === v, text, { timeout: 5000 }).catch(() => 0);
      else await page.waitForTimeout(1000);
      same(await box().inputValue(), text, what);
    };
    const other = async (text, what) => { page = second; await reload(); await has(text, what); page = first; };
    try {
      page = second; await openPage(); page = first;
      await box().fill("typed in the first tab");
      await page.waitForTimeout(500);
      await second.evaluate(() => window.dispatchEvent(new Event("pagehide")));  // nothing was typed there: nothing to save, nothing to delete
      await reload();
      await has("typed in the first tab", "first tab");
      await other("typed in the first tab", "second tab after a reload");
      page = second; await box().fill("typed in the second tab"); await page.waitForTimeout(500); page = first;
      await reload();
      await has("typed in the first tab", "first tab, after typing in both");
      await other("typed in the second tab", "second tab, after typing in both");
      page = second; await say("[[say:sent from the second tab]]"); await answered("sent from the second tab"); page = first;
      await reload();
      await has("typed in the first tab", "first tab, after sending from the second");
      await other("typed in the first tab", "second tab, after sending: what is still unsent");
    } finally { page = first; await second.close(); }
    await box().fill("");
    await page.waitForTimeout(500);
    await reload();
    await has("", "message box after clearing it");
  });

  // ---- formulas and diagrams come from the app: the browser asks no other site for anything
  await check("B27 a formula and a diagram are drawn without internet", async () => {
    await say("[[say:The area is $\\pi r^2$.\\n\\n```mermaid\\ngraph TD; Alpha-->Beta\\n```\\n]]");
    await page.locator("#chat .math.done .katex-html").last().waitFor({ timeout: 60000 });
    const frame = page.frameLocator("iframe.pv.mermaid").last();
    await frame.locator("svg .node", { hasText: "Alpha" }).waitFor({ timeout: 60000 });
    await idle();
    await page.waitForFunction(() => [...document.fonts].some((f) => f.family.includes("KaTeX_Main") && f.status === "loaded"));
    same(foreign, [], "requests to other sites");
  });

  await check("B49 the buttons of a diagram and of a code block don't cover it, on a phone neither", async () => {
    await say("[[say:```mermaid\\ngraph LR; First-->Second-->Third-->Fourth-->Fifth\\n```\\n\\n```html\\n<b>" + "wide ".repeat(30) + "</b>\\n```\\n]]");
    await answered("wide");
    for (const width of [390, 1280]) {
      await page.setViewportSize({ width, height: 844 });
      await page.locator("iframe.pv.mermaid").last().scrollIntoViewIfNeeded();
      await page.frameLocator("iframe.pv.mermaid").last().locator("svg .node", { hasText: "Fifth" }).waitFor({ timeout: 60000 });
      const covered = () => page.evaluate(() => [...document.querySelectorAll(".codewrap.bar")].flatMap((w) => {
        const box = (e) => e.getBoundingClientRect(), under = [...w.querySelectorAll("iframe.pv, pre")].filter((e) => !e.hidden).map(box);
        return [...w.querySelectorAll(":scope > .cpy")].map(box).filter((b) => under.some((u) => b.left < u.right && b.right > u.left && b.top < u.bottom && b.bottom > u.top));
      }).length);
      same(await covered(), 0, "buttons over the diagram at " + width);
      const code = page.locator(".codewrap.bar", { has: page.locator("iframe.pv.mermaid") }).last().locator(".pvbtn");
      await code.click();
      same(await covered(), 0, "buttons over the code at " + width);
      await code.click();
      await page.screenshot({ path: path.join(out, "diagram-" + width + ".png") });
    }
  });

  // ---- a phone-sized window
  await check("B20 nothing sticks out sideways on a phone", async () => {
    for (const width of [390, 360, 320]) {
      await page.setViewportSize({ width, height: 844 });
      await reload();
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      same(wide, 0, "pixels too wide at " + width);
      same(await page.evaluate(() => { const top = (id) => document.getElementById(id).getBoundingClientRect(); return Math.abs(top("setbtn").bottom - top("cost").bottom) < 12; }), true, "one row under the message box at " + width);
    }
    await page.setViewportSize({ width: 1280, height: 800 });
  });
  // ---- a phone: touch, on-screen keyboard, screen off, dictation
  const app = new URL(url), line = await sleepyConnection(Number(app.port)), desktop = page;
  const phone = await browser.newContext({ ...devices["Pixel 7"], locale: "en-US" });
  await phone.addInitScript(() => {  // dictation as Chrome on Android reports it: every guess is final and repeats the one before
    window.SpeechRecognition = class {
      start() {
        const say = (...all) => this.onresult({ resultIndex: 0, results: all.map(([transcript, confidence]) => Object.assign([{ transcript, confidence }], { isFinal: true })) });
        setTimeout(() => { say(["open", 0]); say(["open", 0], ["open the", 0]); say(["open", 0], ["open the", 0], ["open the file", 0.9]); this.onend(); }, 50);
      }
      stop() { /* it ends by itself */ }
    };
  });
  // Chrome usually, but not always, reports a size while the page loads: the page must not need that to notice the keyboard (B25)
  await phone.addInitScript(() => window.visualViewport.addEventListener("resize", (e) => { if (!window.pageIsOpen) e.stopImmediatePropagation(); }));
  page = await phone.newPage();
  page.on("pageerror", (e) => errors.push("phone: " + e));
  app.port = String(line.port);
  await page.goto(app.href);
  await page.locator("#conn", { hasText: "connected" }).waitFor({ timeout: 30000 });
  await page.evaluate(() => { window.pageIsOpen = true; });
  const inView = (field) => field.evaluate((e) => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; });
  const still = async () => {  // until the conversation has stopped moving
    for (let was = -1, now = 0; was !== now;) { was = now; await page.waitForTimeout(250); now = await page.evaluate(() => document.getElementById("main").scrollTop); }
  };
  const focused = () => page.evaluate(() => document.activeElement.id || document.activeElement.tagName);
  await check("B24 phone: answering a permission doesn't bring up the keyboard", async () => {
    await box().fill("[[sh:echo four > from-phone.txt]]");
    await page.locator("#send").tap();
    await page.locator(".ask:not(.done) .opts button").first().tap({ timeout: 60000 });
    await answered("SELESAI");
    if (await focused() === "input") throw new Error("the message box has the focus");
  });
  await check("B25 phone: with the on-screen keyboard open the message box is in view, and Enter starts a new line", async () => {
    const full = page.viewportSize();
    await box().tap();
    await page.setViewportSize({ width: full.width, height: full.height - 300 });
    await page.locator("html.kb").waitFor({ timeout: 5000 });
    await box().pressSequentially("one");
    await box().press("Enter");
    await box().pressSequentially("two");
    same(await box().inputValue(), "one\ntwo", "message box");
    const low = await page.evaluate(() => document.querySelector(".composer").getBoundingClientRect().bottom - innerHeight);
    if (low > 0) throw new Error("the message box ends " + low + "px below the visible part");
    await page.setViewportSize(full);
    await page.locator("html:not(.kb)").waitFor({ timeout: 5000 });
  });
  await check("B25b phone: a reason for No can be typed and sent above the keyboard, without the message box in between", async () => {
    const full = page.viewportSize();
    await box().fill("[[sh:echo five > refused-on-phone.txt]]");
    await page.locator("#send").tap();
    await page.locator('.ask:not(.done) .opts button[data-value="no"]').tap({ timeout: 60000 });
    await page.setViewportSize({ width: full.width, height: 260 });  // a phone on its side has even less
    await page.locator("html.kb").waitFor({ timeout: 5000 });
    const reason = page.locator(".ask:not(.done) .reason input");
    same(await page.locator(".composer").isVisible(), false, "message box shown");
    await page.waitForTimeout(300);
    same(await inView(reason), true, "reason field in view");
    await reason.fill("not on the phone");
    await page.locator(".ask:not(.done) .reason button").tap();
    await page.locator(".ask.done .answer", { hasText: "not on the phone" }).waitFor({ timeout: 30000 });
    await page.setViewportSize(full);
    await idle();
    await box().fill("one\ntwo");
  });
  await check("B25c phone: an own answer to the first of two questions stays in view when the keyboard opens", async () => {
    const full = page.viewportSize();
    await box().fill("[[ask:Which colour?|Blue|Green||*Which sizes?|Small|Medium|Large|Huge]]");
    await page.locator("#send").tap();
    const own = page.locator(".ask.questions:not(.done) .other").first();
    await own.scrollIntoViewIfNeeded({ timeout: 60000 });
    await still();  // the page glides there; a tap while it moves lands on something else
    await own.tap();
    await own.and(page.locator(":focus")).waitFor({ timeout: 5000 });  // the keyboard opens because the field has the focus
    await page.setViewportSize({ width: full.width, height: 380 });
    await page.waitForTimeout(300);
    same(await inView(own), true, "field in view");
    await page.setViewportSize(full);
    await page.locator(".ask.questions:not(.done) .qactions button").nth(1).tap();
    await idle();
    await box().fill("one\ntwo");
  });
  await check("B25d phone: opening and closing the keyboard keeps the place where you are reading", async () => {
    const full = page.viewportSize(), top = () => page.evaluate(() => Math.round(document.getElementById("main").scrollTop));
    await box().fill("[[say:" + "enough text for more than one screen ".repeat(120) + "]]");
    await page.locator("#send").tap();
    await answered("enough text");
    await page.evaluate(() => { const m = document.getElementById("main"); m.dispatchEvent(new window.WheelEvent("wheel", { deltaY: -100, bubbles: true })); m.scrollTo({ top: 300, behavior: "instant" }); });
    await still();
    same(await top(), 300, "place before");
    await box().tap();
    await page.setViewportSize({ width: full.width, height: full.height - 300 });
    await page.locator("html.kb").waitFor({ timeout: 5000 });
    await still();
    same(await top(), 300, "place with the keyboard open");
    await page.setViewportSize(full);
    await page.locator("html:not(.kb)").waitFor({ timeout: 5000 });
    await still();
    same(await top(), 300, "place after closing it");
    await page.locator("#tobottom").tap();
    await box().fill("one\ntwo");
  });
  await check("B29 phone: fields are large enough that iPhones don't zoom in", async () => {
    const small = await page.evaluate(() => [...document.querySelectorAll("input:not([type=file]), select, textarea")].filter(x => parseFloat(getComputedStyle(x).fontSize) < 16).map(x => x.id));
    same(small, [], "fields with small letters");
  });
  await check("B30 phone: after the screen was off, what Claude wrote in the meantime appears, and unsent text stays", async () => {
    // connections that the browser keeps for its next requests die too, and it doesn't know: the page may get one of them again
    const token = new URL(url).searchParams.get("t");
    await page.evaluate((key) => Promise.all([1, 2, 3, 4, 5].map(() => fetch("/api/slots", { method: "POST", body: "{}",
      headers: { "Content-Type": "application/json", "X-CCMini-Token": key } }).then((x) => x.text()))), token);
    line.sleep();
    const r = await fetch("http://127.0.0.1:" + new URL(url).port + "/api/send", { method: "POST", body: JSON.stringify({ text: "[[say:written while asleep]]" }),
      headers: { "Content-Type": "application/json", "X-CCMini-Token": token } });
    same(r.status, 200, "sent from somewhere else");
    await page.waitForTimeout(1500);
    line.wake();
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await page.locator("#chat .reply .md", { hasText: "written while asleep" }).waitFor({ timeout: 15000 });
    same(await box().inputValue(), "one\ntwo", "message box");
  });
  await check("B55 phone: connecting again adds what was missed; the page isn't drawn anew", async () => {
    const asked = page.waitForRequest((r) => r.url().includes("/events") && r.url().includes("after="), { timeout: 20000 });
    await page.evaluate(() => { document.querySelector("#chat .user").dataset.mark = "1"; const m = document.getElementById("main"); m.style.scrollBehavior = "auto"; m.scrollTop = 40; });
    await page.waitForTimeout(600);
    line.sleep();
    await fetch("http://127.0.0.1:" + new URL(url).port + "/api/send", { method: "POST", body: JSON.stringify({ text: "[[say:only this was missed]]" }),
      headers: { "Content-Type": "application/json", "X-CCMini-Token": new URL(url).searchParams.get("t") } });
    await page.waitForTimeout(1500);
    line.wake();
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await asked;
    await page.locator("#chat .reply .md", { hasText: "only this was missed" }).waitFor({ timeout: 15000 });
    same(await page.locator("#chat .user[data-mark]").count(), 1, "the message that was marked");
    same(await page.locator("#chat .reply .md", { hasText: "only this was missed" }).count(), 1, "times the new answer is there");
  });
  await check("B28 phone: dictation on Android doesn't repeat words", async () => {
    await box().fill("");
    await page.locator("#mic").tap();
    await page.waitForFunction(() => document.getElementById("input").value.includes("file"));
    same(await box().inputValue(), "open the file", "message box");
  });
  await check("B31 phone: an error is a readable card at the top, not a narrow egg over the buttons", async () => {
    await page.route("**/api/send", (r) => r.abort());
    await box().fill("does not arrive");
    await page.locator("#send").tap();
    const err = page.locator("#errtoast");
    await err.waitFor({ timeout: 20000 });
    const at = await err.boundingBox(), wide = page.viewportSize();
    if (at.x < 0 || at.x + at.width > wide.width) throw new Error("sticks out: " + JSON.stringify(at));
    if (at.width < wide.width * 0.7 || at.height > 100) throw new Error("too narrow: " + JSON.stringify(at));
    if (at.y + at.height > wide.height / 2) throw new Error("covers the lower half: " + JSON.stringify(at));
    same(await box().inputValue(), "does not arrive", "message box");
    await page.locator("#errclose").tap();
    same(await err.isVisible(), false, "error shown after closing it");
    await page.unroute("**/api/send");
    await box().fill("");
  });
  line.close(); page = desktop;
  await check("B21 no script errors or blocked resources along the way", async () => { same(errors, [], "errors"); });
  await check("B50 Quit while Claude works: the app closes, and what Claude hadn't read stays as unsent text, once", async () => {
    const second = await context.newPage(), first = page;
    page = second; await openPage(); page = first;
    await box().fill("[[sleep:30:1]]"); await box().press("Enter");
    await page.locator("#chat .tool", { hasText: "sleep 30" }).last().waitFor({ timeout: 60000 });
    await say("not read yet");
    await page.locator("body", { hasText: "not read yet" }).waitFor();
    await box().fill("and this isn't sent");
    await page.locator("#morebtn").click();
    await page.locator("#moremenu button.danger").click();
    await page.locator("#conn", { hasText: "stopped" }).waitFor({ timeout: 20000 });
    await second.locator("#conn", { hasText: "stopped" }).waitFor({ timeout: 20000 });
    const kept = await page.evaluate(() => Object.values(JSON.parse(window.localStorage.getItem("ccmini.drafts"))).map((d) => d.t).join(" / "));
    same(kept.split("not read yet").length - 1, 1, "times it was kept");
    same(kept.includes("and this isn't sent"), true, "what was being typed is kept");
  });
  await browser.close();
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.log("FAIL browser (exception)  [" + e + "]"); process.exit(1); });
