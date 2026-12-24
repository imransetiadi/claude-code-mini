"use strict";
// Where CodeBoy keeps its files (the same places as src/00_bootstrap.py, with the app's first name), and what is installed there.
const { spawn } = require("node:child_process");
const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const WINDOWS = process.platform === "win32", MAC = process.platform === "darwin";
const APP_FILE = "claude-code-mini.py";

function places(env) {
  const home = os.homedir();
  const data = path.join(env.XDG_DATA_HOME || path.join(home, ".local", "share"), "claude-code-mini");
  const config = path.join(home, ".config", "claude-code-mini");
  const bin = (name) => path.join(home, ".local", "bin", WINDOWS ? `${name}.exe` : name);
  return {
    home, data, config,
    app: path.join(data, APP_FILE),
    // 1.9.0 and older only have the command with the old name, until --setup of a newer version has run
    get command() { return !isFile(bin("codeboy")) && isFile(bin("claude-code-mini")) ? bin("claude-code-mini") : bin("codeboy"); },
    pythons: path.join(data, "python"),
    window: path.join(data, "window.json"),  // read by src/05_desktop_app.py too
    key: path.join(config, "api_key"),
  };
}

function readJson(file) {
  try {
    const data = JSON.parse(fs.readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
    return data && typeof data === "object" && !Array.isArray(data) ? data : {};
  } catch { return {}; }
}

// All at once: a crash or a full disk leaves the old file.
function writeFile(file, text) {
  const tmp = path.join(path.dirname(file), `.${path.basename(file)}.${process.pid}.new`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  try { fs.writeFileSync(tmp, text); fs.renameSync(tmp, file); }
  finally { fs.rmSync(tmp, { force: true }); }
}

const sha256 = (data) => crypto.createHash("sha256").update(data).digest("hex");

// {version, sha} of a claude-code-mini.py, or null
function appInfo(file) {
  let data;
  try { data = fs.readFileSync(file); } catch { return null; }
  const m = /^VERSION = "([\w.-]{1,40})"/m.exec(data.toString("latin1"));
  return m ? { version: m[1], sha: sha256(data) } : null;
}

// 1.10.0 is newer than 1.9.2: > 0 when a is newer than b
function compareVersions(a, b) {
  const parts = (v) => (/^v?(\d+)\.(\d+)\.(\d+)$/.exec(v || "") || [0, -1, -1, -1]).slice(1).map(Number);
  const x = parts(a), y = parts(b);
  return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
}

const isDir = (p) => { try { return fs.statSync(p).isDirectory(); } catch { return false; } };
const isFile = (p) => { try { return fs.statSync(p).isFile(); } catch { return false; } };

// A program with everything it started. Started with detached: !WINDOWS, so that it has a process group of its own.
function killTree(child) {
  if (!child || !child.pid || child.exitCode !== null || child.signalCode !== null) return;
  if (WINDOWS) spawn("taskkill.exe", ["/pid", String(child.pid), "/t", "/f"], { windowsHide: true, stdio: "ignore" }).on("error", () => { /* gone */ });
  else try { process.kill(-child.pid, "SIGKILL"); } catch { /* gone */ }
}

// The folders that were opened last, newest first, in the terminal or here (prefs.json, src/83_gui_extra.py)
function recentFolders(p) {
  const prefs = readJson(path.join(p.config, "prefs.json")), config = readJson(path.join(p.config, "config.json"));
  const all = [...(Array.isArray(prefs.recent_projects) ? prefs.recent_projects : []), config.app_folder];
  return [...new Set(all.filter((x) => typeof x === "string" && x))].filter(isDir);
}

module.exports = { WINDOWS, MAC, APP_FILE, places, readJson, writeFile, sha256, appInfo, compareVersions, isDir, isFile, killTree, recentFolders };
