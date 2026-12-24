"use strict";
// The first start, and the first one after a new installer: put the Python that comes with this app in the data folder, then let
// claude-code-mini.py install itself with it (--setup). That is the same way in as install.sh and install.ps1, so an existing
// installation goes on with its settings, conversations and key, --rollback works, and so do updates from the GUI.
//
// Python is copied out of the app because a virtualenv needs one that stays where it is: an AppImage and a Mac app that was
// opened from the Downloads folder are somewhere else every time, and a Windows installer replaces its whole folder.
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { WINDOWS, appInfo, compareVersions, isDir, isFile, killTree, readJson, sha256, writeFile } = require("./files");
const { t, getLang } = require("./text");

const pythonIn = (folder) => path.join(folder, ...(WINDOWS ? ["python.exe"] : ["bin", "python3"]));
const venvs = (p) => { try { return fs.readdirSync(p.data).filter((n) => /^venv(-\d{1,6})?$/.test(n)).map((n) => path.join(p.data, n)); } catch { return []; } };

// The Python a virtualenv was made with
function homeOf(venv) {
  try { return (/^home\s*=\s*(.+)$/m.exec(fs.readFileSync(path.join(venv, "pyvenv.cfg"), "utf8")) || [])[1].trim(); } catch { return ""; }
}
const inside = (file, folder) => !path.relative(folder, file).startsWith("..") && !path.isAbsolute(path.relative(folder, file));

// Why --setup has to run: "" (it doesn't), "first", "newer" (this app brings a newer version) or "python" (a newer Python)
function setupNeeded(p, bundle) {
  const have = appInfo(p.app), done = readJson(p.window);
  if (!have || !isFile(p.command)) return "first";
  if (done.setUp !== bundle.app.sha) {  // once per version: after --rollback the older one stays
    const cmp = compareVersions(bundle.app.version, have.version);
    if (cmp > 0 || (cmp === 0 && bundle.app.sha !== have.sha)) return "newer";
  }
  const ours = venvs(p).map(homeOf).filter((h) => h && inside(h, p.pythons));
  if (ours.length && done.python !== bundle.python.id) return "python";
  return "";
}

async function rename(from, to) {
  for (let i = 0; ; i++) {
    try { fs.renameSync(from, to); return; } catch (e) {  // Windows: a virus scanner still looks at the new files
      if (i >= 20 || !["EPERM", "EACCES", "EBUSY"].includes(e.code)) throw e;
      await new Promise((r) => setTimeout(r, 250));
    }
  }
}

async function unpackPython(p, bundle) {
  const dst = path.join(p.pythons, bundle.python.id);
  if (isFile(pythonIn(dst))) return dst;
  const data = fs.readFileSync(bundle.python.archive);
  if (sha256(data) !== bundle.python.sha256) throw new Error(t("this app is damaged (its Python isn't complete). Download it again", "aplikasi ini rusak (Python di dalamnya tidak utuh). Unduh lagi"));
  fs.mkdirSync(p.pythons, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(p.pythons, ".new-"));
  try {
    // through stdin and the current folder: no path in the arguments, which Windows' tar can't read in every alphabet
    const tar = WINDOWS ? path.join(process.env.SystemRoot || "C:\\Windows", "System32", "tar.exe") : "tar";
    await new Promise((ok, fail) => {
      const child = spawn(tar, ["-xzf", "-"], { cwd: tmp, stdio: ["pipe", "ignore", "pipe"], windowsHide: true });
      let said = "";
      child.stderr.on("data", (d) => { said += d; });
      child.on("error", fail);
      child.on("close", (code) => (code === 0 ? ok() : fail(new Error(said.trim().slice(-400) || `tar: ${code}`))));
      child.stdin.on("error", () => { /* tar stopped: close says why */ });
      child.stdin.end(data);
    });
    if (!isFile(pythonIn(path.join(tmp, "python")))) throw new Error("python.tar.gz");
    fs.rmSync(dst, { recursive: true, force: true });
    await rename(path.join(tmp, "python"), dst);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  return dst;
}

// Pythons that no virtualenv uses any more. Renamed first: Windows refuses that while a program still runs from it.
function dropOldPythons(p, keep) {
  const used = venvs(p).map(homeOf);
  let names = [];
  try { names = fs.readdirSync(p.pythons); } catch { return; }
  for (const name of names) {
    const folder = path.join(p.pythons, name), gone = path.join(p.pythons, `.gone-${name}`);
    if (name === keep || used.some((h) => h && inside(h, folder))) continue;
    try {
      if (!name.startsWith(".")) fs.renameSync(folder, gone);
      fs.rmSync(name.startsWith(".") ? folder : gone, { recursive: true, force: true });
    } catch { /* in use: next time */ }
  }
}

let running = null;
// Closing the window during the setup. --setup may be cut off at any moment: the next start does it again.
const stopSetup = () => killTree(running);

// onLine(text) for every line that --setup prints, onProgress(done, total) in bytes while a library is downloaded.
// Returns "" or why it didn't work.
async function runSetup(p, bundle, env, why, onLine, onProgress) {
  onLine(t("→ Unpacking Python …", "→ Membuka Python …"));
  const python = await unpackPython(p, bundle);
  const app = why === "python" ? p.app : bundle.app.file;
  const own = { ...env, CCMINI_INSTALLER: "1", CCMINI_PROGRESS: "1", CCMINI_LANG: getLang(), PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" };
  for (const k of ["PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PIP_REQUIRE_VIRTUALENV", "PIP_USER", "PIP_TARGET"]) delete own[k];
  let last = "", error = "";
  const code = await new Promise((done) => {
    const child = running = spawn(pythonIn(python), [app, "--setup"], { cwd: p.home, env: own, windowsHide: true, detached: !WINDOWS, stdio: ["ignore", "pipe", "pipe"] });
    let rest = "";
    const read = (d) => {
      const lines = (rest + d).split(/\r?\n/);
      rest = lines.pop();
      for (const raw of lines) {
        const line = raw.replace(/\x1b\[[0-9;]*m/g, "").trimEnd();
        const m = /^Progress (\d+) of (\d+)$/.exec(line);
        if (m) { onProgress(Number(m[1]), Number(m[2])); continue; }
        if (!line.trim()) continue;
        last = line; if (line.startsWith("✗")) error = line;
        onLine(line);
      }
    };
    for (const s of [child.stdout, child.stderr]) { s.setEncoding("utf8"); s.on("data", read); }
    child.on("error", (e) => { last = String(e.message || e); done(1); });
    child.on("close", (c) => { read("\n"); done(c); });
  });
  if (code !== 0) return (error || last || "?").replace(/^✗\s*/, "").replace(/\((its message is above|pesannya di atas)\)/, t("(see Details)", "(lihat Rincian)"));
  writeFile(p.window, JSON.stringify({ ...readJson(p.window), setUp: bundle.app.sha, python: bundle.python.id }, null, 1) + "\n");
  dropOldPythons(p, bundle.python.id);
  return "";
}

// Is there a key? Without one the app stops at once; the window asks for it first.
function hasKey(p, env) {
  if ((env.ANTHROPIC_API_KEY || "").trim()) return true;
  if (!WINDOWS) { try { return fs.readFileSync(p.key, "utf8").trim() !== ""; } catch { return false; } }
  const r = spawnSync("reg.exe", ["query", "HKCU\\Environment", "/v", "ANTHROPIC_API_KEY"], { encoding: "utf8", windowsHide: true });
  return r.status === 0 && /sk-ant-/.test(r.stdout);
}

// --set-key with the key on stdin, so that it is in no command line. {ok, line}: its last message about the key.
function saveKey(p, env, key) {
  return new Promise((done) => {
    const child = spawn(p.command, ["--set-key", "--lang", getLang()], { cwd: p.home, env: { ...env, PYTHONIOENCODING: "utf-8" }, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
    let out = "";
    for (const s of [child.stdout, child.stderr]) { s.setEncoding("utf8"); s.on("data", (d) => { out += d; }); }
    child.on("error", (e) => done({ ok: false, line: e.message }));
    child.on("close", (code) => {
      const lines = out.split(/\r?\n/).map((l) => l.trim());
      const pick = lines.find((l) => l.startsWith("!")) || lines.find((l) => l.startsWith("✗")) || lines.find((l) => l.startsWith("✓")) || "";
      done({ ok: code === 0, line: pick.replace(/^[!✗✓]\s*/, "") });
    });
    child.stdin.on("error", () => { /* it stopped: close says why */ });
    child.stdin.end(key.replace(/\s/g, "") + "\n");
  });
}

// The version --rollback goes back to ("" = none is kept)
const previousVersion = (p) => (isDir(path.join(p.data, "previous")) ? String(readJson(path.join(p.data, "previous", "versions.json")).version || "") : "");

module.exports = { setupNeeded, runSetup, stopSetup, hasKey, saveKey, previousVersion };
