// The desktop app (desktop/) with Playwright, started by tests/desktop.py:
//   node desktop.js <output folder> <facts as JSON>
// Prints "ok   name" / "FAIL name" lines, like the other suites, and leaves a picture of every step.
"use strict";
const { execFileSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const { _electron } = require("playwright");

const [out, factsJson] = process.argv.slice(2);
const facts = JSON.parse(factsJson);  // {program, args, home, env, project, second, version, next, data}
const WIN = process.platform === "win32";
let failed = 0, shots = 0, app = null, program = null, page = null;

const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
async function shot(name) {
  if (page && !page.isClosed()) await page.screenshot({ path: path.join(out, `${String(shots += 1).padStart(2, "0")}-${name}.png`), timeout: 10000 }).catch(() => {});
}
async function check(name, test) {
  let why = "";
  try { if (await test() === false) why = "not true"; } catch (e) { why = String((e && e.message) || e).split("\n").slice(0, 8).join(" | "); }
  console.log((why ? "FAIL " : "ok   ") + name + (why ? "  [" + why + "]" : ""));
  if (why) {
    failed += 1;
    await shot("FAIL");
    if (page && !page.isClosed()) console.log("     on the page: " + (await page.locator("body").innerText({ timeout: 3000 }).catch(() => "?")).replace(/\s+/g, " ").slice(0, 700));
  }
  return !why;
}
const same = (got, want, what) => { if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(`${what || "value"}: ${JSON.stringify(got)}, expected ${JSON.stringify(want)}`); };
async function until(what, test, ms = 30000) {
  for (const end = Date.now() + ms; ;) {
    const r = await test();
    if (r) return r;
    if (Date.now() > end) throw new Error("waited too long for " + what);
    await wait(150);
  }
}

// Every process that belongs to this test: they all have its folder in their command line
function processes() {
  const text = WIN
    ? execFileSync("powershell.exe", ["-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }"], { encoding: "utf8", maxBuffer: 64e6 })
    : execFileSync("ps", ["-axww", "-o", "pid=,command="], { encoding: "utf8", maxBuffer: 64e6 });
  return text.split(/\r?\n/).filter((l) => l.includes(facts.data) && !l.includes("desktop.js") && !l.includes("desktop.py") && !l.includes("Get-CimInstance"));
}
const backends = () => processes().filter((l) => l.includes(" --gui ")).map((l) => l.trim());  // after an update: another pid (Windows) or other options
const nobodyLeft = () => until("the processes to end: " + processes().join(" ; ").slice(0, 500), () => !processes().length, 20000);

async function start(args = [], extra = {}) {
  const env = { ...facts.env, ...extra };
  for (const k of Object.keys(env)) if (env[k] === null) delete env[k];
  app = await _electron.launch({ executablePath: facts.program, args: [...facts.args, ...args], env, timeout: 60000, colorScheme: null });
  program = app.process();  // Playwright forgets it once the app has closed
  program.stderr.on("data", (d) => fs.appendFileSync(path.join(out, "electron.log"), d));
  page = await app.firstWindow();
  page.setDefaultTimeout(20000);
  await app.evaluate(({ dialog }, folder) => {  // the system's own dialogs can't be clicked from here
    global.asked = []; global.answer = 1;
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    dialog.showMessageBox = async (w, o) => { global.asked.push((o || w).message); return { response: global.answer }; };
    dialog.showErrorBox = (title, text) => { global.asked.push(text); };
  }, facts.project);
}
const asked = () => app.evaluate(() => global.asked);
const inApp = (ms = 60000) => until("the app's page", async () => {
  if (await page.locator("#view h1", { hasText: /doesn't|didn't|can't/ }).count().catch(() => 0)) throw new Error("it shows an error");
  return /^http:\/\/127\.0\.0\.1:/.test(page.url()) && await page.locator("#conn", { hasText: "connected" }).count().catch(() => 0);
}, ms);
async function ask(text, answer) {
  await page.locator("#input").fill(text);
  await page.locator("#input").press("Enter");
  await page.locator("#chat .reply .md", { hasText: answer }).last().waitFor({ timeout: 90000 });
  await page.waitForFunction(() => document.getElementById("working").hidden, null, { timeout: 60000 });
}
async function close() {
  const ended = new Promise((r) => { program.once("exit", r); });
  await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].close(); }).catch(() => {});
  await Promise.race([ended, wait(20000).then(() => { throw new Error("the window is still there after 20 s"); })]);
}
const heading = (text) => page.locator("#view h1", { hasText: text }).waitFor({ timeout: 60000 });
const installed = () => (/^VERSION = "([^"]+)"/m.exec(fs.readFileSync(path.join(facts.data, "claude-code-mini.py"), "utf8")) || [])[1];
async function thisApp() {
  const opened = app.waitForEvent("window");
  await page.evaluate(() => window.ccmDesktop.about());
  const w = await opened;
  await w.locator("#view h1").waitFor();
  return w;
}

async function firstStart() {
  let seen = [];
  await check("W0 the first start without internet: it says so, in the user's language, and can be tried again; closing it stops that", async () => {
    await start([], { ANTHROPIC_API_KEY: null, CCMINI_LANG: "id", PIP_INDEX_URL: "http://127.0.0.1:9/simple/", PIP_RETRIES: "1" });
    await page.locator("#view h1", { hasText: "Penyiapan tidak berhasil" }).waitFor({ timeout: 180000 });
    await page.locator("summary").click(); await shot("no-internet");
    const why = await page.locator("#view p").first().textContent();
    if (!/tidak bisa diunduh|internet/i.test(why)) throw new Error(why);
    await page.getByRole("button", { name: "Coba lagi" }).click();
    await page.waitForFunction(() => /virtualenv/.test((document.getElementById("line") || {}).textContent), null, { timeout: 60000 });
    await close(); await nobodyLeft();
  });
  await check("W1 the first start sets everything up by itself, and says what it is doing", async () => {
    await start([], { ANTHROPIC_API_KEY: null });
    await heading("Getting ready");
    const watch = setInterval(async () => {
      const now = await page.evaluate(() => [document.getElementById("line")?.textContent, document.getElementById("bar")?.getAttribute("aria-valuenow")]).catch(() => null);
      if (now && now[0] && !seen.includes(now[0])) { seen.push(now[0]); if (seen.length % 40 === 5) await shot("setup"); }
    }, 250);
    try { await until("the setup to end", async () => (await page.locator("#view h1").textContent().catch(() => "")) !== "Getting ready" && !/^http/.test(page.url()), 900000); } finally { clearInterval(watch); }
    console.log("     it said: " + seen.filter((s, i) => !/of \d+ MB/.test(s) || i % 40 === 0).join(" · ").slice(0, 900));
    if (!seen.some((s) => /Downloading Claude's engine: \d+ of \d+ MB/.test(s))) throw new Error("no progress of the download");
    same(installed(), facts.version, "installed version");
  });
  await check("W2 it asks for the API key; a wrong one is refused with the reason", async () => {
    await heading("Add your API key"); await shot("key");
    await page.locator("input").fill("sk-ant-api03-wrong-key-0123456789abcdef");
    await page.getByRole("button", { name: "Save" }).click();
    await page.locator(".note.err").waitFor({ timeout: 30000 }); await shot("key-refused");
    const why = await page.locator(".note.err").textContent();
    if (!/reject|not accept|invalid|refused/i.test(why)) throw new Error(why);
  });
  await check("W3 the right key is saved, and it asks for a folder", async () => {
    await page.locator("input").fill("sk-ant-fake-desktop-0123456789abcdef");
    await page.getByRole("button", { name: "Save" }).click();
    await heading("Which project?"); await shot("folder");
  });
  await check("W4 the folder opens in the window, on an address of its own", async () => {
    await page.getByRole("button", { name: "Choose a folder…" }).click();
    await inApp();
    if (!page.url().startsWith("http://127.0.0.1:18765/")) throw new Error(page.url());
    await page.waitForTimeout(800); await shot("app");
  });
}

async function using() {
  await check("W5 Claude answers, and a command runs in the project's folder", async () => {
    await ask("[[say:hello from the desktop]]", "hello from the desktop");
    await ask("[[sh:echo made > from-desktop.txt]]", "SELESAI");
    if (!fs.existsSync(path.join(facts.project, "from-desktop.txt"))) throw new Error("no file");
    await shot("answer");
  });
  await check("W6 the ⋯ menu has \"This app\": the version, the key, going back", async () => {
    await page.locator("#more, #menuBtn, [aria-label^='More']").first().click();
    await page.waitForTimeout(300); await shot("menu");
    const opened = app.waitForEvent("window");
    await page.getByText("This app", { exact: false }).first().click();
    const w = await opened;
    await w.locator("#view h1", { hasText: "This app" }).waitFor();
    await w.screenshot({ path: path.join(out, "this-app.png") });
    const text = await w.locator("#view").innerText();
    if (!text.includes(facts.version)) throw new Error(text);
    await w.close();
  });
  await check("W7 a link opens in the browser and the window stays where it is; another site can't be loaded in it", async () => {
    await app.evaluate(({ shell }) => { global.links = []; shell.openExternal = async (u) => { global.links.push(u); }; });
    const url = page.url();
    await page.evaluate(() => { window.open("https://example.com/a"); });
    const w = await thisApp();  // in the other window: Playwright would go on waiting for a page that never comes
    await w.evaluate(() => { location.href = "https://example.com/b"; });
    await wait(700);
    await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows().find((x) => x.getParentWindow()).destroy(); });
    same(await app.evaluate(() => global.links), ["https://example.com/a", "https://example.com/b"], "links");
    same(page.url(), url, "page");
  });
  await check("W8 the page gets nothing more than it needs: no Node, no start page functions", async () => {
    same(await page.evaluate(() => [typeof require, typeof process, typeof window.ccmStart, Object.keys(window.ccmDesktop).sort()]),
      ["undefined", "undefined", "undefined", ["about", "focus", "language", "onFind", "onOpenFolder", "pickFolder", "platform", "theme"]]);
  });
  await check("W8b the title bar follows the page's theme", async () => {
    const source = () => app.evaluate(({ nativeTheme }) => nativeTheme.themeSource);
    same(await source(), "dark");
    await page.locator("#themebtn").click();
    await page.locator("#thememenu [data-theme-id=light]").click();
    await until("the light title bar", async () => await source() === "light");
    await page.locator("#thememenu [data-theme-id=dark]").click();
    await until("the dark title bar", async () => await source() === "dark");
    await page.keyboard.press("Escape");
  });
  await check("W8c the right mouse button has a menu: cut, copy and paste in the message box, copy on chosen text, a link's address", async () => {
    await app.evaluate(({ Menu }) => { global.menus = []; Menu.prototype.popup = function () { global.menus.push(this.items.filter((i) => i.type !== "separator").map((i) => i.label + (i.enabled ? "" : " (off)")).join()); }; });
    const menuOf = async (what) => {
      const n = await app.evaluate(() => global.menus.length);
      await what.click({ button: "right" });
      return until("the menu", () => app.evaluate(({}, i) => global.menus[i], n), 8000);
    };
    await app.evaluate(({ clipboard }) => clipboard.writeText("from another program"));
    await page.locator("#input").fill("some words"); await page.locator("#input").selectText();
    same(await menuOf(page.locator("#input")), "Cut,Copy,Paste,Select all", "message box");
    await page.locator("#input").fill("");
    await ask("[[say:see [the site](https://example.com/c) please]]", "please");
    await page.locator("#chat .reply .md", { hasText: "please" }).last().locator("p").selectText();
    const link = await menuOf(page.locator("#chat .reply a", { hasText: "the site" }).last());
    if (!link.startsWith("Open link in the browser,Copy link")) throw new Error(link);
  });
  await check("W8d Ctrl+F finds words in the conversation, from one to the next, and Escape closes it", async () => {
    await page.locator("#input").press("Control+f");
    await page.locator("#findtext").fill("hello from the DESKTOP");
    await page.locator("#findcount", { hasText: /^\d+\/[2-9]$/ }).waitFor(); await shot("find");
    const first = await page.locator("#findcount").textContent();
    await page.locator("#findtext").press("Enter");
    await until("the next one", async () => await page.locator("#findcount").textContent() !== first);
    await page.locator("#findtext").press("Escape");
    same(await page.locator("#find").isVisible(), false, "still open");
    same(await page.evaluate(() => document.activeElement.id), "input", "focus");
    await app.evaluate(({ BrowserWindow, Menu }) => { Menu.getApplicationMenu().items.find((i) => i.label === "Edit").submenu.items.find((i) => /^Find/.test(i.label)).click(null, BrowserWindow.getAllWindows()[0]); });
    await page.locator("#find").waitFor(); await page.locator("#findclose").click();
  });
  await check("W8e the window's own menu follows the language of the page", async () => {
    const labels = () => app.evaluate(({ Menu }) => Menu.getApplicationMenu().items.map((i) => i.label).join());
    const choose = async (code) => { await page.locator("#setbtn").click(); await page.locator("#lang").selectOption(code); await page.keyboard.press("Escape"); };
    const before = await labels();
    await choose("id"); await until("Indonesian", async () => /Tampilan,Bantuan/.test(await labels()));
    await choose("en"); await until("English again", async () => await labels() === before);
  });
  await check("W9 started a second time with a folder: the window that is there opens it", async () => {
    execFileSync(facts.program, [...facts.args, facts.second], { env: facts.env, timeout: 60000, stdio: "ignore" });
    await page.locator("body", { hasText: path.basename(facts.second) }).waitFor();
    await until("the other project", () => page.evaluate((n) => document.title.includes(n) || document.body.innerText.includes(n), path.basename(facts.second)));
    await page.waitForTimeout(600); await shot("second-folder");
    same((await app.windows()).length, 1, "windows");
  });
  await check("W10 closing it while Claude works asks first; after that nothing keeps running", async () => {
    await page.locator("#input").fill("[[sleep:60:1]]");
    await page.locator("#input").press("Enter");
    await page.waitForFunction(() => !document.getElementById("working").hidden);
    await page.waitForTimeout(1500);
    await app.evaluate(({ BrowserWindow }) => { global.answer = 0; BrowserWindow.getAllWindows()[0].close(); });
    await until("the question", async () => (await asked()).some((q) => /still working/.test(q)));
    await app.evaluate(() => { global.answer = 1; });
    await close();
    await nobodyLeft();
  });
}

async function secondStart() {
  await check("W11 the next start goes straight to the last project, with its conversations", async () => {
    const from = Date.now();
    await start();
    await inApp();
    console.log(`     ready after ${((Date.now() - from) / 1000).toFixed(1)} s`);
    await page.locator("body", { hasText: "[[sleep:60:1]]" }).waitFor();
    if (!(await page.locator("body").innerText()).includes(path.basename(facts.second))) throw new Error("another folder");
    await shot("again");
  });
  await check("W11b the page crashes: it is loaded again, and CodeBoy goes on", async () => {
    const before = backends(), text = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].webContents.executeJavaScript("document.body.innerText")).catch(() => "");
    await app.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].webContents.forcefullyCrashRenderer(); });
    await wait(500);
    await until("the conversation", async () => (await text()).includes("[[sleep:60:1]]"), 30000);
    same(backends(), before, "processes");
  });
  await check("W12 the window disappears without a word (killed): CodeBoy ends too", async () => {
    process.kill(await app.evaluate(() => process.pid), "SIGKILL");  // `program` is a cmd.exe around it on Windows
    await nobodyLeft();
  });
}

async function updating() {
  await check("W13 \"Update now\" in the page: the new version runs in the same window", async () => {
    await start([], { CCMINI_NO_UPDATE_CHECK: null, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: null });
    await inApp();
    const before = backends();
    if (!before.length) throw new Error("no process");
    await page.locator("#notice").getByRole("button", { name: "Update now" }).click({ timeout: 60000 });
    const restart = page.locator("#notice").getByRole("button", { name: "Restart now" });
    await restart.waitFor({ timeout: 400000 });
    await page.evaluate(() => { window.beforeUpdate = true; });
    await restart.click();
    await until("the new process", () => backends().some((x) => !before.includes(x)), 90000);  // on Windows the first one stays and waits for it
    await until("the page to load again", () => page.evaluate(() => !window.beforeUpdate).catch(() => false), 60000);
    await inApp(); await shot("updated");
    same(installed(), facts.next, "installed version");
    await ask("[[say:still here]]", "still here");
  });
  await check("W14 \"This app\" goes back to the version before", async () => {
    const w = await thisApp();
    await app.evaluate(() => { global.answer = 0; });
    await w.getByRole("button", { name: `Go back to ${facts.version}…` }).click();
    await until("the older version", () => installed() === facts.version, 60000);
    await inApp(); await shot("went-back");
  });
  await check("W15 the next start leaves it that way, and closing leaves nothing behind", async () => {
    await app.evaluate(() => { global.answer = 1; });
    await close(); await nobodyLeft();
    await start(); await inApp();
    same(installed(), facts.version, "installed version");
    await close(); await nobodyLeft();
  });
}

// Installed with install.sh or install.ps1 before, and used
async function existing() {
  await check("W20 an installation that is there already goes on: newer version, same key, settings and conversations", async () => {
    const before = installed(), config = fs.readFileSync(path.join(facts.home, ".config", "claude-code-mini", "config.json"), "utf8");
    await start([], { ANTHROPIC_API_KEY: null });
    await until("the setup", async () => { await shot("newer"); return /^http/.test(page.url()); }, 600000);
    await inApp();
    console.log(`     ${before} -> ${installed()}`);
    await page.locator("body", { hasText: "from the terminal" }).waitFor();
    await shot("existing");
    same(installed(), facts.version, "installed version");
    const commands = ["codeboy", "claude-code-mini"].filter((n) => fs.existsSync(path.join(facts.home, ".local", "bin", n + (process.platform === "win32" ? ".exe" : ""))));
    same(commands.join(), "codeboy,claude-code-mini", "commands (the new name, and the one from before)");
    same(JSON.parse(fs.readFileSync(path.join(facts.home, ".config", "claude-code-mini", "config.json"), "utf8")).theme, JSON.parse(config).theme, "theme");
    await ask("[[say:works after all]]", "works after all");
  });
  await check("W21 going back gives the old version, which works in this window too, and stays", async () => {
    const w = await thisApp();
    await app.evaluate(() => { global.answer = 0; });
    const b = w.getByRole("button", { name: /^Go back to/ });
    const to = (await b.textContent()).replace(/^Go back to |…$/g, "");
    await b.click();
    await until("the older version", () => installed() === to, 60000);
    await inApp();
    await ask("[[say:old and fine]]", "old and fine"); await shot("old-version");
    await app.evaluate(() => { global.answer = 1; });
    await close(); await nobodyLeft();
    await start(); await inApp();
    same(installed(), to, "installed version");
    await close(); await nobodyLeft();
  });
}

(async () => {
  const parts = { first: [firstStart, using, secondStart, updating], existing: [existing] };
  try { for (const part of parts[facts.part]) await part(); } catch (e) { console.log("FAIL (exception)  [" + String(e && e.stack || e).slice(0, 900) + "]"); failed += 1; }
  if (program && program.exitCode === null && program.signalCode === null) program.kill("SIGKILL");
  process.exit(failed ? 1 : 0);
})();
