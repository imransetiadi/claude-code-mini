"use strict";
// The icons that --setup made before this app was installed start the terminal or the browser. There should be one "Claude Code
// Mini", so those go; src/05_desktop_app.py doesn't make them again while this app is installed (it reads window.json).
const fs = require("node:fs");
const path = require("node:path");
const { WINDOWS, MAC, isFile, writeFile } = require("./files");
const { t } = require("./text");

const quoted = (s) => `"${s.replace(/["`$\\]/g, "\\$&").replace(/%/g, "%%")}"`;  // for Exec= in a .desktop file

function oneIcon(p, env, icon) {
  if (WINDOWS) {  // the other two have the names of this app's own shortcuts: the installer has replaced them
    fs.rmSync(path.join(env.APPDATA || path.join(p.home, "AppData", "Roaming"), "Microsoft", "Windows", "Start Menu", "Programs", "Claude Code Mini (GUI).lnk"), { force: true });
    return;
  }
  if (MAC) {
    const old = path.join(p.home, "Applications", "Claude Code Mini.app");
    let plist = "";
    try { plist = fs.readFileSync(path.join(old, "Contents", "Info.plist"), "latin1"); } catch { return; }
    if (plist.includes("local.claude-code-mini.app")) fs.rmSync(old, { recursive: true, force: true });
    return;
  }
  const entry = path.join(env.XDG_DATA_HOME || path.join(p.home, ".local", "share"), "applications", "claude-code-mini.desktop");
  if (!process.env.APPIMAGE) {  // the .deb has its own entry, and one with the same name in the home folder would hide it
    let text = "";
    try { text = fs.readFileSync(entry, "utf8"); } catch { return; }
    if (/^Exec=.* --app\b/m.test(text) || /^X-AppImage=/m.test(text)) fs.rmSync(entry, { force: true });
    return;
  }
  // an AppImage installs nothing by itself: put it in the app menu, wherever the file is now
  const png = path.join(p.data, "icons", "claude-code-mini.png");
  if (!isFile(png)) { fs.mkdirSync(path.dirname(png), { recursive: true }); fs.copyFileSync(icon, png); }
  const text = ["[Desktop Entry]", "Type=Application", "Name=Claude Code Mini",
    "Comment=" + t("A coding assistant in its own window", "Asisten koding di jendelanya sendiri"), `Exec=${quoted(process.env.APPIMAGE)} %f`, `Icon=${png}`,
    "Terminal=false", "Categories=Development;", "Keywords=claude;ai;code;anthropic;", "StartupWMClass=claude-code-mini", `X-AppImage=${process.env.APPIMAGE}`, ""].join("\n");
  let now = "";
  try { now = fs.readFileSync(entry, "utf8"); } catch { /* none yet */ }
  if (now !== text) { writeFile(entry, text); fs.chmodSync(entry, 0o755); }
}

module.exports = { oneIcon };
