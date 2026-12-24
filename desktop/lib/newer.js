"use strict";
// A newer window. claude-code-mini itself is updated by the button in the page; this is about the program around it (Electron,
// Python, and the code in desktop/), which changes less often. Each release has desktop.json: a number that goes up when
// something in desktop/ changed, and the installers with their SHA-256.
const fs = require("node:fs");
const path = require("node:path");
const { sha256 } = require("./files");
const { t } = require("./text");

const MAX = 600 * 1024 * 1024;

const releases = (env) => `${(env.CCMINI_GITHUB || "https://github.com").replace(/\/+$/, "")}/${env.CCMINI_REPO || "imransetiadi/claude-code-mini"}/releases`;

function myFile(env) {
  if (process.platform === "win32") return "windows";
  if (process.platform === "darwin") return process.arch === "arm64" ? "mac-arm64" : "mac-x64";
  return env.APPIMAGE ? "linux-appimage" : "linux-deb";
}

// {window, version, name, sha256, url} when the newest release has a newer window than `mine`, otherwise null
async function newerWindow(mine, env, kind = myFile(process.env)) {
  const base = `${releases(env)}/latest/download`;
  const r = await fetch(`${base}/desktop.json`, { signal: AbortSignal.timeout(20000) });
  if (!r.ok) return null;  // a release without installers
  const info = await r.json(), file = (info.files || {})[kind];
  if (!(Number(info.window) > mine) || !file || !/^[\w.-]+$/.test(file.name) || !/^[0-9a-f]{64}$/.test(file.sha256)) return null;
  // from that very release: "latest" can be another one by the time it is downloaded
  return { window: Number(info.window), version: String(info.version), name: file.name, sha256: file.sha256, url: `${releases(env)}/download/v${info.version}/${file.name}` };
}

// Download the installer into `folder`, checked: a file that isn't the published one is never opened. onProgress(0…1)
async function download(found, folder, onProgress) {
  const r = await fetch(found.url);
  if (!r.ok) throw new Error(`${found.url}: ${r.status}`);
  const total = Number(r.headers.get("content-length")) || 0, parts = [];
  let size = 0;
  for await (const part of r.body) {
    parts.push(part); size += part.length;
    if (size > MAX) throw new Error(t("the file is larger than expected", "file-nya lebih besar dari seharusnya"));
    if (total) onProgress(size / total);
  }
  const data = Buffer.concat(parts);
  if (sha256(data) !== found.sha256) {
    throw new Error(t("the download isn't the file that was published (its SHA-256 is different). Try again", "hasil unduhannya bukan file yang dirilis (SHA-256-nya berbeda). Coba lagi"));
  }
  const file = path.join(folder, found.name);
  fs.writeFileSync(file, data, { mode: 0o755 });
  return file;
}

module.exports = { newerWindow, download, myFile };
