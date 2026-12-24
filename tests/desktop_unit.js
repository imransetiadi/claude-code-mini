// What desktop/lib decides, without Electron: node tests/desktop_unit.js
"use strict";
const crypto = require("node:crypto");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");

const home = fs.mkdtempSync(path.join(os.tmpdir(), "ccm-desktop-"));
Object.assign(process.env, { HOME: home, USERPROFILE: home });
delete process.env.XDG_DATA_HOME; delete process.env.APPIMAGE;
const lib = (name) => require(path.join(__dirname, "..", "desktop", "lib", name));
const { places, compareVersions, appInfo, recentFolders, writeFile, readJson } = lib("files");
const { setupNeeded, previousVersion } = lib("setup");
const { newerWindow, download, myFile } = lib("newer");
const { cleaned } = lib("userenv");
const { oneIcon } = lib("icons");

let failed = 0;
function check(name, ok, got) {
  console.log((ok ? "ok   " : "FAIL ") + name + (ok ? "" : "  [" + JSON.stringify(got) + "]"));
  if (!ok) failed += 1;
}
const p = places({}), put = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); };
const version = (v, more = "") => `"""x"""\nVERSION = "${v}"\n${more}`;

(async () => {
  check("DL1 versions are compared by number", compareVersions("1.10.0", "1.9.2") > 0 && compareVersions("v1.9.0", "1.9.0") === 0 && compareVersions("1.9.0", "2.0.0") < 0
    && compareVersions("nonsense", "0.0.1") < 0);

  // when --setup runs
  const file = path.join(home, "bundled.py"), bundle = (v, more) => { put(file, version(v, more)); return { app: { file, ...appInfo(file) }, python: { id: "3.13.18-b" } }; };
  const said = [], now = (b) => said[said.push(setupNeeded(p, b)) - 1];
  now(bundle("1.9.0"));                                   // nothing there
  put(p.app, version("1.9.0")); put(p.command, "");
  now(bundle("1.9.0"));                                   // the same one is there, from install.sh
  now(bundle("1.10.0"));                                  // the app brings a newer one
  const b = bundle("1.10.0");
  put(p.app, version("1.10.0")); writeFile(p.window, JSON.stringify({ setUp: b.app.sha, python: "3.13.18-b" }));
  now(b);                                                 // installed
  put(p.app, version("1.11.0")); now(b);                  // updated from the page since
  put(p.app, version("1.9.0")); now(b);                   // ... and went back with --rollback: stays
  fs.rmSync(p.command); now(b); put(p.command, "");       // the command is gone
  put(path.join(p.data, "venv", "pyvenv.cfg"), `home = ${path.join(p.pythons, "3.13.17-a", "bin")}\nversion = 3.13.17\n`);
  writeFile(p.window, JSON.stringify({ setUp: b.app.sha, python: "3.13.17-a" })); now(b);  // a newer Python came with the app
  put(path.join(p.data, "venv", "pyvenv.cfg"), "home = /usr/bin\n"); now(b);               // the user's own Python stays
  check("DL2 --setup runs the first time, for a newer version once, and for a newer Python; never to undo an update or a rollback",
    JSON.stringify(said) === JSON.stringify(["first", "", "newer", "", "", "", "first", "python", ""]), said);

  const both = [p.command]; fs.renameSync(p.command, p.command.replace("codeboy", "claude-code-mini")); both.push(p.command, setupNeeded(p, bundle("1.10.0", "# changed\n")));
  put(both[0], ""); both.push(p.command); fs.rmSync(both[1]);
  check("DL2b an installation from before the new name starts with its own command until --setup has made the new one",
    /[\\/]codeboy(\.exe)?$/.test(both[0]) && /[\\/]claude-code-mini(\.exe)?$/.test(both[1]) && both[2] === "newer" && both[3] === both[0], both);

  put(path.join(p.data, "previous", "versions.json"), '{"version": "1.8.2"}');
  check("DL3 the version to go back to", previousVersion(p) === "1.8.2");
  const a = path.join(home, "a"), c = path.join(home, "c"); fs.mkdirSync(a); fs.mkdirSync(c);
  put(path.join(p.config, "prefs.json"), JSON.stringify({ recent_projects: [c, "/not/there", 5, a, c] })); put(path.join(p.config, "config.json"), "\uFEFF" + JSON.stringify({ app_folder: a }));
  check("DL4 the last folders: newest first, each once, only those that are there", JSON.stringify(recentFolders(p)) === JSON.stringify([c, a]), recentFolders(p));
  put(path.join(p.config, "config.json"), "{broken"); check("DL5 a damaged settings file is no reason to stop", JSON.stringify(readJson(path.join(p.config, "config.json"))) === "{}");

  const env = cleaned({ APPDIR: "/tmp/.mount_x", APPIMAGE: "/a.AppImage", PATH: "/tmp/.mount_x/usr/bin:/usr/bin", LD_LIBRARY_PATH: "/tmp/.mount_x/usr/lib", ELECTRON_RUN_AS_NODE: "1", HOME: home });
  check("DL6 what the AppImage and Electron set isn't passed on to Claude's commands", JSON.stringify(env) === JSON.stringify({ PATH: "/usr/bin", HOME: home }), env);

  // a newer window
  const data = Buffer.from("installer"), kind = myFile({}), info = { version: "2.0.0", window: 8, files: { [kind]: { name: "app.bin", sha256: crypto.createHash("sha256").update(data).digest("hex") } } };
  let answer = info, body = data;
  const server = http.createServer((q, r) => {
    if (q.url === "/imransetiadi/claude-code-mini/releases/latest/download/desktop.json" && answer) r.end(JSON.stringify(answer));
    else if (q.url === "/imransetiadi/claude-code-mini/releases/download/v2.0.0/app.bin") r.end(body);
    else { r.statusCode = 404; r.end(); }
  });
  await new Promise((r) => { server.listen(0, "127.0.0.1", r); });
  const site = { CCMINI_GITHUB: `http://127.0.0.1:${server.address().port}` };
  const found = await newerWindow(7, site), none = [await newerWindow(8, site)];
  answer = { ...info, files: {} }; none.push(await newerWindow(7, site));
  answer = { ...info, files: { [kind]: { ...info.files[kind], name: "../../evil" } } }; none.push(await newerWindow(7, site));
  answer = null; none.push(await newerWindow(7, site));
  check("DL7 a release with a newer window is found; not one with the same, without this system's installer, with a strange name, or without desktop.json",
    found && found.url.endsWith("/releases/download/v2.0.0/app.bin") && none.every((x) => x === null), [found, none]);
  const got = await download(found, home, () => { /* no bar */ });
  body = Buffer.from("changed on the way");
  const why = await download({ ...found, name: "bad.bin" }, home, () => { /* no bar */ }).catch((e) => e.message);
  check("DL8 a download that isn't the published file is refused and not kept", fs.readFileSync(got).equals(data) && /SHA-256/.test(why) && !fs.existsSync(path.join(home, "bad.bin")), why);
  server.close();

  if (process.platform === "linux") {
    const apps = path.join(home, ".local", "share", "applications"), old = path.join(apps, "codeboy.desktop");
    put(old, "[Desktop Entry]\nExec=codeboy --app %f\n");
    put(path.join(apps, "claude-code-mini.desktop"), "[Desktop Entry]\nName=Claude Code Mini\nExec=/x/claude-code-mini --app %f\n");  // up to 1.9.0
    process.env.APPIMAGE = path.join(home, "My apps", "x.AppImage"); put(process.env.APPIMAGE, ""); put(path.join(home, "icon.png"), "png");
    oneIcon(p, {}, path.join(home, "icon.png"));
    const text = fs.existsSync(old) ? fs.readFileSync(old, "utf8") : fs.readdirSync(apps).map((n) => fs.readFileSync(path.join(apps, n), "utf8")).join("\n");
    check("DL9 the AppImage puts itself in the menu, in place of the icons for the terminal, the one with the old name too", fs.readdirSync(apps).length === 1 && text.includes("My apps/x.AppImage") && !text.includes("--app %f"), text);
  }
  fs.rmSync(home, { recursive: true, force: true });
  console.log("\nFAILS:", failed || "none");
  process.exit(failed ? 1 : 0);
})();
