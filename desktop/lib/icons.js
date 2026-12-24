"use strict";
// The icons that --setup made before this app was installed start the terminal or the browser. There should be one CodeBoy, so
// those go; src/05_desktop_app.py doesn't make them again while this app is installed (it reads window.json). Up to 1.9.0 the app
// was called Claude Code Mini: the icons with that name go too.
const fs = require("node:fs");
const path = require("node:path");
const { WINDOWS, MAC, isFile, writeFile } = require("./files");
const { t } = require("./text");

const quoted = (s) => `"${s.replace(/["`$\\]/g, "\\$&").replace(/%/g, "%%")}"`;  // for Exec= in a .desktop file

const BEFORE = "Claude Code Mini";

// desktop: the folder of the desktop, which can be in OneDrive on Windows
function oneIcon(p, env, icon, desktop) {
  if (WINDOWS) {  // the others are called like this app's own shortcuts: the installer has replaced them
    const menu = path.join(env.APPDATA || path.join(p.home, "AppData", "Roaming"), "Microsoft", "Windows", "Start Menu", "Programs");
    for (const name of ["CodeBoy (GUI)", `${BEFORE} (GUI)`, BEFORE]) fs.rmSync(path.join(menu, `${name}.lnk`), { force: true });
    fs.rmSync(path.join(desktop, `${BEFORE}.lnk`), { force: true });
    return;
  }
  if (MAC) {
    for (const [name, id] of [["CodeBoy", "local.codeboy.app"], [BEFORE, "local.claude-code-mini.app"]]) {
      const old = path.join(p.home, "Applications", `${name}.app`);
      let plist = "";
      try { plist = fs.readFileSync(path.join(old, "Contents", "Info.plist"), "latin1"); } catch { continue; }
      if (plist.includes(id)) fs.rmSync(old, { recursive: true, force: true });
    }
    return;
  }
  const apps = path.join(env.XDG_DATA_HOME || path.join(p.home, ".local", "share"), "applications"), entry = path.join(apps, "codeboy.desktop");
  for (const file of [path.join(apps, "claude-code-mini.desktop"), ...(process.env.APPIMAGE ? [] : [entry])]) {
    let text = "";  // the .deb has its own entry, and one with the same name in the home folder would hide it
    try { text = fs.readFileSync(file, "utf8"); } catch { continue; }
    if (/^Exec=.* --app\b/m.test(text) || /^X-AppImage=/m.test(text)) fs.rmSync(file, { force: true });
  }
  if (!process.env.APPIMAGE) return;
  // an AppImage installs nothing by itself: put it in the app menu, wherever the file is now
  const png = path.join(p.data, "icons", "codeboy.png");
  if (!isFile(png)) { fs.mkdirSync(path.dirname(png), { recursive: true }); fs.copyFileSync(icon, png); }
  const text = ["[Desktop Entry]", "Type=Application", "Name=CodeBoy",
    "Comment=" + t("A coding assistant in its own window", "Asisten koding di jendelanya sendiri"), `Exec=${quoted(process.env.APPIMAGE)} %f`, `Icon=${png}`,
    "Terminal=false", "Categories=Development;", "Keywords=claude;ai;code;anthropic;", "StartupWMClass=codeboy", `X-AppImage=${process.env.APPIMAGE}`, ""].join("\n");
  let now = "";
  try { now = fs.readFileSync(entry, "utf8"); } catch { /* none yet */ }
  if (now !== text) { writeFile(entry, text); fs.chmodSync(entry, 0o755); }
}

module.exports = { oneIcon };
