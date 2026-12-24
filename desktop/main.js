"use strict";
// The window of CodeBoy. It sets the app up at the first start (lib/setup.js), asks for the API key and a folder, runs
// the installed CodeBoy in the background (lib/backend.js) and shows its page.
const { app, BrowserWindow, clipboard, dialog, ipcMain, Menu, nativeTheme, screen, session, shell } = require("electron");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { WINDOWS, MAC, appInfo, isDir, places, readJson, recentFolders, writeFile } = require("./lib/files");
const { t, setLang, getLang } = require("./lib/text");
const { userEnv } = require("./lib/userenv");
const { setupNeeded, runSetup, stopSetup, hasKey, saveKey, previousVersion } = require("./lib/setup");
const { Backend } = require("./lib/backend");
const { newerWindow, download } = require("./lib/newer");
const { oneIcon } = require("./lib/icons");

const NAME = "CodeBoy", ID = "io.github.imransetiadi.codeboy";
const REPO = "https://github.com/imransetiadi/claude-code-mini";
const LINKS = { keys: "https://platform.claude.com/settings/keys", guide: `${REPO}#readme`, releases: `${REPO}/releases`, git: "https://git-scm.com/downloads/win" };
const START_URL = pathToFileURL(path.join(__dirname, "start", "index.html")).href;
const PRELOAD = path.join(__dirname, "preload.js");
const RESOURCES = app.isPackaged ? process.resourcesPath : path.join(__dirname, "build");
const LOOK_AGAIN = 12 * 3600 * 1000;  // for a newer window

if (process.env.CCMINI_WINDOW_DATA) app.setPath("userData", process.env.CCMINI_WINDOW_DATA);  // the tests
app.setAppUserModelId(ID);  // Windows: notifications and the taskbar

let env = process.env, p = places(env), bundle = null;
let win = null, about = null, backend = null, quitting = false, told = false;
let state = { view: "busy", title: "", line: "", progress: null, log: [] };
const LOOKS = ["dark", "light", "system"];
let wanted = "";  // the folder to open, from the command line or another program

// ---------------------------------------------------------------- what the start page shows
function show(next) {
  state = next;
  if (win && !win.isDestroyed()) win.webContents.send("state", publicState(next));
}
const publicState = (s) => ({ ...s, lang: getLang(), platform: process.platform });
async function showStart(next) {
  state = next;
  if (!win || win.isDestroyed()) return;
  if (win.webContents.getURL().split(/[?#]/)[0] !== START_URL) await win.loadURL(START_URL);
  show(next);
}
const busy = (title, line = "") => showStart({ view: "busy", title, line, progress: null, log: [] });
const problem = (title, text, log, can) => showStart({ view: "error", title, text, log: log.slice(-60), can: { retry: true, ...can } });

// ---------------------------------------------------------------- starting
function readBundle() {
  const file = path.join(RESOURCES, "claude-code-mini.py"), info = appInfo(file);
  const python = readJson(path.join(RESOURCES, "python.json")), window = readJson(path.join(RESOURCES, "window.json"));
  if (!info || !python.id) throw new Error(t("this app isn't complete. Download it again", "aplikasi ini tidak lengkap. Unduh lagi"));
  return { app: { file, ...info }, python: { ...python, archive: path.join(RESOURCES, "python.tar.gz") }, window: Number(window.window) || 0 };
}

// The page's language. Nothing saved: English, as in the page itself, except on a computer where CodeBoy is new: there it is
// the computer's language, which rememberLanguage() then saves for the page.
function chooseLanguage() {
  const saved = String(readJson(path.join(p.config, "config.json")).language || env.CCMINI_LANG || "").toLowerCase();
  setLang(saved ? (/^(id|in|indonesian?|bahasa)$/.test(saved) ? "id" : "en") : !fs.existsSync(p.app) && /^(id|in)\b/i.test(app.getLocale()) ? "id" : "en");
}

// The language that was found is also the page's, until the user chooses one there
function rememberLanguage() {
  const file = path.join(p.config, "config.json"), config = readJson(file);
  if (config.language || getLang() === "en" || (fs.existsSync(file) && !Object.keys(config).length)) return;
  try { writeFile(file, JSON.stringify({ ...config, language: getLang() }, null, 2) + "\n"); } catch { /* the page is in English then */ }
}

async function boot() {
  chooseLanguage();
  await busy(t("Starting", "Memulai"));
  try {
    env = await userEnv();
    p = places(env);
    bundle = readBundle();
    chooseLanguage();
    fs.mkdirSync(p.data, { recursive: true });
    writeFile(p.window, JSON.stringify({ ...readJson(p.window), app: process.env.APPIMAGE || (MAC ? path.resolve(process.execPath, "../../..") : process.execPath), window: bundle.window }, null, 1) + "\n");
  } catch (e) {
    await problem(t("It can't start", "Tidak bisa dimulai"), String(e.message || e), [], {});
    return;
  }
  try { oneIcon(p, env, path.join(RESOURCES, "icon.png"), app.getPath("desktop")); } catch { /* two icons are no reason to stop */ }
  const why = setupNeeded(p, bundle);
  if (why && !await install(why)) return;
  await go();
}

// Runs --setup. False when there is nothing to start with; a version that is there already is used when a newer one can't be installed.
async function install(why) {
  const first = why === "first", log = [];
  const title = first ? t("Getting ready", "Menyiapkan") : t("Installing the new version", "Memasang versi baru");
  await busy(title);
  let error;
  try {
    error = await runSetup(p, bundle, env, why, (line) => {
      log.push(line);
      if (!/^[→✓!]/.test(line)) { show({ ...state, log: [...log] }); return; }  // pip's own words: only in the details
      show({ ...state, line: line.replace(/^[→✓!]\s*/, "").replace(/[<>=~!]+[\d.]+(?:,[<>=~!]+[\d.]+)*/g, ""), progress: null, log: [...log] });
    }, (done, total) => {
      if (total > 5e6) show({ ...state, progress: done / total, line: t(`Downloading Claude's engine: ${Math.round(done / 1e6)} of ${Math.round(total / 1e6)} MB`, `Mengunduh mesin Claude: ${Math.round(done / 1e6)} dari ${Math.round(total / 1e6)} MB`) });
    });
  } catch (e) { error = String(e.message || e); }
  if (!error) { if (first) rememberLanguage(); return true; }
  if (!first) return true;
  await problem(t("Setting up didn't work", "Penyiapan tidak berhasil"), error, log, {});
  return false;
}

// Key, folder, page: whatever is still missing is asked for
async function go() {
  if (!hasKey(p, env)) { await showStart({ view: "key", error: "" }); return; }
  const recent = recentFolders(p), folder = wanted || recent[0];
  if (!folder) { await askFolder(); return; }
  wanted = "";
  await open(folder);
}
const askFolder = () => showStart({ view: "folder", recent: recentFolders(p).slice(0, 6).map((f) => ({ path: f, name: path.basename(f) || f })) });

async function open(folder) {
  await busy(t("Opening ", "Membuka ") + (path.basename(folder) || folder));
  const mine = backend = new Backend(p.command, env, folder);
  mine.on("url", (url) => {  // after an update the page finds the new process by itself, unless the address had to change
    if (win && !win.isDestroyed() && !win.webContents.getURL().startsWith(mine.origin + "/")) win.loadURL(url).catch(() => { /* closed meanwhile */ });
    lookForWindow();
  });
  mine.on("exit", async (code, started) => {
    if (mine !== backend) return;
    backend = null;
    if (quitting || mine.stopping) return;
    if (started && code === 0) { quitting = true; app.quit(); return; }  // "Quit" in the page
    const text = mine.lines.join("\n");
    if (!started && !hasKey(p, env)) { await showStart({ view: "key", error: "" }); return; }
    await problem(started ? t("CodeBoy stopped", "CodeBoy berhenti") : t("CodeBoy doesn't start", "CodeBoy tidak bisa dimulai"),
      started ? t("Your conversations are saved. Start it again to go on.", "Percakapanmu tersimpan. Mulai lagi untuk melanjutkan.") : (text.split("\n").reverse().find((l) => /[✗]|Error/.test(l)) || "").replace(/^✗\s*/, ""),
      mine.lines, { repair: true, rollback: previousVersion(p) });
  });
}

async function restart() {
  if (backend) { const old = backend; await busy(t("Restarting", "Memulai ulang")); await old.stop(); backend = null; }
  await go();
}

// ---------------------------------------------------------------- the window
const boundsFile = () => path.join(app.getPath("userData"), "window-place.json");
const lookFile = () => path.join(app.getPath("userData"), "look.json");
// The page's theme decides about the title bar and the start page too. The page itself starts dark.
function look(name, remember) {
  if (!LOOKS.includes(name)) return;
  nativeTheme.themeSource = name;
  if (remember) { try { writeFile(lookFile(), JSON.stringify({ look: name })); } catch { /* dark next time */ } }
}
function savedPlace() {
  const b = readJson(boundsFile()), ok = [b.x, b.y, b.width, b.height].every(Number.isFinite) && b.width >= 400 && b.height >= 300;
  if (!ok) return { width: 1240, height: 840 };
  const area = screen.getDisplayMatching(b).workArea;  // the screen it was on may be gone
  const seen = b.x < area.x + area.width - 80 && b.x + b.width > area.x + 80 && b.y >= area.y - 10 && b.y < area.y + area.height - 80;
  return { width: Math.min(b.width, area.width), height: Math.min(b.height, area.height), ...(seen ? { x: b.x, y: b.y } : {}), maximized: b.maximized === true };
}

const outside = (url) => { if (/^(https?|mailto):/i.test(url)) shell.openExternal(url).catch(() => { /* no browser */ }); };
const ours = (url) => url.split(/[?#]/)[0] === START_URL || !!(backend && backend.origin && url.startsWith(backend.origin + "/"));
const prefs = () => ({ preload: PRELOAD, contextIsolation: true, sandbox: true, nodeIntegration: false, plugins: true /* PDF files */, spellcheck: false });

function guard(w) {  // this window shows the app and nothing else; links open in the browser
  w.webContents.setWindowOpenHandler(({ url }) => { if (!ours(url)) outside(url); return { action: "deny" }; });
  w.webContents.on("will-navigate", (e) => { if (!ours(e.url)) { e.preventDefault(); outside(e.url); } });
  w.webContents.on("will-attach-webview", (e) => e.preventDefault());
}

function createWindow() {
  const { maximized, ...place } = savedPlace();
  win = new BrowserWindow({
    ...place, minWidth: 380, minHeight: 480, title: NAME, show: false, autoHideMenuBar: true,
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#02040C" : "#FFFFFF", icon: path.join(RESOURCES, "icon.png"), webPreferences: prefs(),
  });
  guard(win);
  rightClick(win); watchPage(win.webContents);
  if (maximized) win.maximize();
  win.once("ready-to-show", () => win.show());
  win.on("close", (e) => {
    const maximizedNow = win.isMaximized();
    try { writeFile(boundsFile(), JSON.stringify({ ...win.getNormalBounds(), maximized: maximizedNow })); } catch { /* opens at the usual size */ }
    if (!quitting) { e.preventDefault(); quit(); }
  });
  win.on("closed", () => { win = null; });
}

// The page's process can crash or hang (a broken graphics driver, too little memory). CodeBoy itself goes on in the
// background, so the page is loaded again; when that doesn't help, the start page says so instead of a white window.
let crashes = [];
function watchPage(page) {
  page.on("render-process-gone", async (e, why) => {
    if (quitting || why.reason === "clean-exit") return;
    crashes = [...crashes.filter((at) => Date.now() - at < 60000), Date.now()];
    if (crashes.length < 4) { page.reload(); return; }
    crashes = [];
    await problem(t("The page keeps crashing", "Halamannya terus berhenti"), t("Your conversations are saved. Closing other programs or restarting the computer often helps.", "Percakapanmu tersimpan. Menutup program lain atau memulai ulang komputer sering membantu."), [`${why.reason} (${why.exitCode})`], {});
  });
  let shown = null;
  page.on("unresponsive", async () => {
    if (quitting || shown) return;
    shown = new AbortController();
    const r = await dialog.showMessageBox(win, { type: "warning", buttons: [t("Wait", "Tunggu"), t("Load again", "Muat ulang")], defaultId: 0, cancelId: 0, noLink: true, title: NAME, signal: shown.signal,
      message: t("The page isn't responding", "Halamannya tidak merespons"), detail: t("Claude goes on working in the background. Loading the page again doesn't stop it.", "Claude tetap bekerja di latar. Memuat ulang halaman tidak menghentikannya.") });
    const still = shown && !shown.signal.aborted;
    shown = null;
    if (r.response === 1 && still) page.forcefullyCrashRenderer();  // the handler above loads it again
  });
  page.on("responsive", () => { if (shown) shown.abort(); });
}

function rightClick(w) {  // Electron has no menu of its own for the right mouse button
  const page = w.webContents;
  page.on("context-menu", (e, on) => {
    const can = on.editFlags, items = [], add = (label, more) => items.push({ label, ...more });
    if (/^(https?|mailto):/i.test(on.linkURL) && !ours(on.linkURL)) {
      add(t("Open link in the browser", "Buka tautan di browser"), { click: () => outside(on.linkURL) });
      add(t("Copy link", "Salin tautan"), { click: () => clipboard.writeText(on.linkURL) });
    }
    if (on.mediaType === "image" && on.hasImageContents) add(t("Copy image", "Salin gambar"), { click: () => page.copyImageAt(on.x, on.y) });
    if (items.length && (on.isEditable || on.selectionText.trim())) items.push({ type: "separator" });
    if (on.isEditable) add(t("Cut", "Potong"), { role: "cut", enabled: can.canCut });
    if (on.isEditable || on.selectionText.trim()) add(t("Copy", "Salin"), { role: "copy", enabled: can.canCopy });
    if (on.isEditable) add(t("Paste", "Tempel"), { role: "paste", enabled: can.canPaste });
    if (on.isEditable) add(t("Select all", "Pilih semua"), { role: "selectAll", enabled: can.canSelectAll });
    if (!items.length) return;
    Menu.buildFromTemplate(items).popup({ window: w, x: on.x, y: on.y });
  });
}

let asking = false;
async function quit() {
  if (quitting || asking) return;
  asking = true;
  try {
    const titles = backend ? await backend.busy() : [];
    if (titles.length) {
      const r = await dialog.showMessageBox(win, {
        type: "question", buttons: [t("Keep working", "Lanjut bekerja"), t("Quit", "Keluar")], defaultId: 0, cancelId: 0, noLink: true, title: NAME,
        message: t("Claude is still working. Quit anyway?", "Claude masih bekerja. Tetap keluar?"),
        detail: titles.slice(0, 5).join("\n") + "\n\n" + t("What it is doing now stops. The conversation is saved, and you can continue it later.", "Yang sedang dikerjakan berhenti. Percakapannya tersimpan dan bisa dilanjutkan nanti."),
      });
      if (r.response !== 1) return;
    }
    quitting = true;
    if (win) win.hide();
    if (about && !about.isDestroyed()) about.destroy();
    stopSetup();
    if (backend) await backend.stop();
    app.quit();
  } finally { asking = false; }
}

function openFolder(folder) {
  if (win) { if (win.isMinimized()) win.restore(); win.show(); win.focus(); }
  if (!folder) return;
  if (backend && backend.url) win.webContents.send("open-folder", folder);
  else { wanted = folder; if (state.view === "folder") go(); }
}

async function pickFolder(parent) {
  const start = recentFolders(p)[0];
  const r = await dialog.showOpenDialog(parent, { properties: ["openDirectory", "createDirectory"], defaultPath: start ? path.dirname(start) : p.home,
    title: t("Pick your project's folder", "Pilih folder proyekmu"), buttonLabel: t("Open", "Buka") });
  return r.canceled ? "" : r.filePaths[0] || "";
}

// "This app": versions, API key, the version before, log. Small, beside the page.
function openAbout() {
  if (about && !about.isDestroyed()) { about.focus(); return; }
  about = new BrowserWindow({ width: 520, height: 600, parent: win, title: NAME, autoHideMenuBar: true, resizable: false, minimizable: false, maximizable: false,
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#02040C" : "#FFFFFF", webPreferences: prefs() });
  about.removeMenu();
  guard(about); rightClick(about);
  about.loadURL(START_URL + "#app");
}
const aboutState = () => ({ view: "app", version: (appInfo(p.app) || {}).version || "?", window: bundle ? bundle.window : 0, electron: process.versions.electron, previous: previousVersion(p), folder: p.data, running: !!(backend && backend.url) });

function menu() {
  const item = (label, click, accelerator) => ({ label, click, accelerator });
  const roles = (list) => list.map(([role, label]) => (role ? { role, label } : { type: "separator" }));
  const quiet = (role, accelerator) => ({ role, accelerator, visible: false, acceleratorWorksWhenHidden: true });  // one more key for the same
  const template = [
    ...(MAC ? [{ label: NAME, submenu: [item(t("This app…", "Aplikasi ini…"), openAbout), { type: "separator" }, { role: "hide" }, { role: "hideOthers" }, { role: "unhide" }, { type: "separator" }, item(t("Quit", "Keluar"), quit, "Cmd+Q")] }] : []),
    { label: t("File", "File"), submenu: [item(t("Open folder…", "Buka folder…"), async () => openFolder(await pickFolder(win)), "CmdOrCtrl+O"),
      ...(MAC ? [] : [item(t("This app…", "Aplikasi ini…"), openAbout), { type: "separator" }, item(t("Quit", "Keluar"), quit, "Ctrl+Q")])] },
    { label: t("Edit", "Edit"), submenu: [...roles([["undo", t("Undo", "Urungkan")], ["redo", t("Redo", "Ulangi")], [], ["cut", t("Cut", "Potong")], ["copy", t("Copy", "Salin")], ["paste", t("Paste", "Tempel")], ["selectAll", t("Select all", "Pilih semua")], []]),
      item(t("Find in the conversation…", "Cari di percakapan…"), () => win && win.webContents.send("find"), "CmdOrCtrl+F")] },
    { label: t("View", "Tampilan"), submenu: [...roles([["reload", t("Load again", "Muat ulang")], [], ["zoomIn", t("Larger", "Perbesar")], ["zoomOut", t("Smaller", "Perkecil")], ["resetZoom", t("Normal size", "Ukuran normal")], [], ["togglefullscreen", t("Full screen", "Layar penuh")]]),
      quiet("zoomIn", "CmdOrCtrl+="), quiet("zoomIn", "CmdOrCtrl+numadd"), quiet("zoomOut", "CmdOrCtrl+numsub"), quiet("resetZoom", "CmdOrCtrl+num0")] },
    { label: t("Help", "Bantuan"), submenu: [item(t("Guide", "Panduan"), () => outside(LINKS.guide)), item(t("All versions", "Semua versi"), () => outside(LINKS.releases))] },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

// ---------------------------------------------------------------- a newer window (Electron, Python and this code)
let looking = null;
async function lookForWindow() {
  if (looking || !app.isPackaged || env.CCMINI_NO_UPDATE_CHECK || !bundle.window) return;
  looking = setInterval(() => offerWindow().catch(() => { /* offline */ }), LOOK_AGAIN);
  await offerWindow().catch(() => { /* offline: next time */ });
}

async function offerWindow() {
  const found = await newerWindow(bundle.window, env);
  if (!found || told || !win) return;
  told = true;  // once per start
  const r = await dialog.showMessageBox(win, { type: "info", buttons: [t("Install", "Pasang"), t("Later", "Nanti")], defaultId: 0, cancelId: 1, noLink: true, title: NAME,
    message: t("There is a new version of the app itself", "Ada versi baru aplikasinya"),
    detail: t("It brings newer versions of the programs inside it, including security fixes. Your settings and conversations stay.", "Isinya versi baru dari program-program di dalamnya, termasuk perbaikan keamanan. Setelan dan percakapanmu tetap.") });
  if (r.response === 0) await installWindow(found);
}

async function installWindow(found) {
  try {
    const image = process.env.APPIMAGE, folder = image ? path.dirname(image) : app.getPath("downloads");
    const file = await download(found, image ? app.getPath("temp") : folder, (x) => win && win.setProgressBar(x));
    if (win) win.setProgressBar(-1);
    if (image) {  // the file is the app: put the new one in its place
      const next = `${image}.new`;
      fs.copyFileSync(file, next); fs.chmodSync(next, 0o755); fs.renameSync(next, image); fs.rmSync(file, { force: true });
      await dialog.showMessageBox(win, { type: "info", buttons: ["OK"], title: NAME, message: t("Installed. The next start uses it.", "Terpasang. Dipakai saat aplikasi dibuka lagi.") });
      return;
    }
    const failed = await shell.openPath(file);
    if (failed) throw new Error(failed);
    if (WINDOWS) await quit();  // the installer replaces this program, then starts it
  } catch (e) {
    if (win) win.setProgressBar(-1);
    dialog.showErrorBox(NAME, t("The new version couldn't be installed: ", "Versi baru tidak bisa dipasang: ") + (e.message || e));
  }
}

// ---------------------------------------------------------------- what the pages may ask for
const topOf = (e) => (e.senderFrame && e.senderFrame === e.sender.mainFrame ? e.senderFrame.url : "");
const fromStart = (e) => topOf(e).split(/[?#]/)[0] === START_URL;
const fromPage = (e) => !!(backend && backend.origin) && topOf(e).startsWith(backend.origin + "/");
const handle = (name, allowed, fn) => ipcMain.handle(name, (e, ...args) => {
  if (!allowed(e)) throw new Error("not allowed");
  return fn(e, ...args);
});

handle("state", fromStart, (e) => publicState(about && !about.isDestroyed() && e.sender === about.webContents ? aboutState() : state));
handle("link", fromStart, (e, name) => { if (Object.hasOwn(LINKS, name)) outside(LINKS[name]); });
handle("save-key", fromStart, async (e, key) => {
  const r = await saveKey(p, env, String(key));
  if (r.ok) {
    delete env.ANTHROPIC_API_KEY;  // the saved one counts from now on
    if (win && e.sender === win.webContents) setTimeout(go, 900);  // time to read that it was accepted
  }
  return r;
});
handle("pick-folder", (e) => fromStart(e) || fromPage(e), async (e) => {
  const folder = await pickFolder(BrowserWindow.fromWebContents(e.sender));
  if (folder && fromStart(e)) { wanted = folder; go(); }
  return folder;
});
handle("open-recent", fromStart, (e, folder) => { if (recentFolders(p).includes(folder)) { wanted = folder; go(); } });
handle("retry", fromStart, () => { boot(); });
handle("repair", fromStart, async () => {
  if (await install("first")) await go();
});
handle("rollback", fromStart, async (e) => {
  const before = previousVersion(p);
  if (!before) return { ok: false, line: t("No other version is kept.", "Tidak ada versi lain yang disimpan.") };
  const parent = BrowserWindow.fromWebContents(e.sender);
  const r = await dialog.showMessageBox(parent, { type: "question", buttons: [t(`Go back to ${before}`, `Kembali ke ${before}`), t("Cancel", "Batal")], defaultId: 1, cancelId: 1, noLink: true, title: NAME,
    message: t(`Go back to version ${before}?`, `Kembali ke versi ${before}?`),
    detail: t("The app restarts. Your conversations, settings and API key stay, and you can come back to this version in the same way.", "Aplikasi dimulai ulang. Percakapan, setelan, dan API key tetap, dan kamu bisa kembali ke versi ini dengan cara yang sama.") });
  if (r.response !== 0) return { ok: false, line: "" };
  if (about && !about.isDestroyed()) about.close();
  if (backend) { const old = backend; await busy(t("Going back to version ", "Kembali ke versi ") + before); await old.stop(); backend = null; }
  else await busy(t("Going back to version ", "Kembali ke versi ") + before);
  const { ok, lines } = await runCommand(["--rollback"]);
  if (ok) { await go(); return { ok: true, line: "" }; }
  await problem(t("Going back didn't work", "Tidak bisa kembali"), (lines.find((l) => l.startsWith("✗")) || "").replace(/^✗\s*/, ""), lines, {});
  return { ok: false, line: "" };
});
handle("restart", fromStart, async () => {
  const titles = backend ? await backend.busy() : [];
  if (titles.length) {
    const r = await dialog.showMessageBox(about || win, { type: "question", buttons: [t("Later", "Nanti"), t("Restart", "Mulai ulang")], defaultId: 0, cancelId: 0, noLink: true, title: NAME,
      message: t("Claude is still working. Restart anyway?", "Claude masih bekerja. Tetap mulai ulang?") });
    if (r.response !== 1) return;
  }
  if (about && !about.isDestroyed()) about.close();
  await restart();
});
handle("show-files", fromStart, () => { shell.openPath(p.data); });
handle("about", fromPage, openAbout);
handle("focus", fromPage, () => openFolder(""));
handle("theme", fromPage, (e, name) => look(name, true));
handle("language", fromPage, (e, code) => { if (code !== getLang()) { setLang(code); menu(); } });

function runCommand(args) {
  return new Promise((done) => {
    const { spawn } = require("node:child_process");
    const child = spawn(p.command, [...args, "--lang", getLang()], { cwd: p.home, env, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    let out = "";
    for (const s of [child.stdout, child.stderr]) { s.setEncoding("utf8"); s.on("data", (d) => { out += d; }); }
    child.on("error", (e) => done({ ok: false, lines: [String(e.message || e)] }));
    child.on("close", (code) => done({ ok: code === 0, lines: out.replace(/\x1b\[[0-9;]*m/g, "").split(/\r?\n/).filter((l) => l.trim()) }));
  });
}

// ---------------------------------------------------------------- the program
function folderIn(argv, cwd) {
  const arg = argv.slice(1).filter((a) => !a.startsWith("-"))[app.isPackaged ? 0 : 1];  // from the source, desktop/ itself comes first
  if (!arg) return "";
  const full = path.resolve(cwd, arg);
  return isDir(full) ? full : fs.existsSync(full) ? path.dirname(full) : "";
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", (e, argv, cwd) => openFolder(folderIn(argv, cwd)));
  app.on("open-file", (e, file) => { e.preventDefault(); openFolder(isDir(file) ? file : path.dirname(file)); });  // macOS: dropped on the icon
  app.on("window-all-closed", () => { if (!asking) app.quit(); });
  app.on("before-quit", (e) => { if (!quitting) { e.preventDefault(); quit(); } });  // also when the computer shuts down
  app.whenReady().then(async () => {
    wanted = folderIn(process.argv, process.cwd()) || wanted;
    const mayDo = (contents, what) => ["notifications", "clipboard-sanitized-write", "fullscreen"].includes(what) && !!contents && ours(contents.getURL());
    session.defaultSession.setPermissionRequestHandler((contents, what, answer) => answer(mayDo(contents, what)));
    session.defaultSession.setPermissionCheckHandler((contents, what) => mayDo(contents, what));
    look("dark"); look(readJson(lookFile()).look);
    chooseLanguage();
    menu();
    createWindow();
    await boot();
    menu();  // in the language that was found
  });
}
