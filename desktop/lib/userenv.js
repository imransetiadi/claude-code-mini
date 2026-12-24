"use strict";
// The environment that Claude's commands get. An app that is started from the Dock or a menu doesn't have what the user's shell
// sets up: Homebrew, nvm and the like would be missing from PATH, and commands that work in a terminal wouldn't work here.
const { spawn } = require("node:child_process");
const { WINDOWS, MAC } = require("./files");

const MARK = "__ccmini_env__";
const NOT_OURS = /^(_|SHLVL|PWD|OLDPWD|TERM.*|COLUMNS|LINES|PS1|PROMPT.*)$/;

// What Electron and the AppImage put into their own environment, and what programs we start shouldn't see
function cleaned(env) {
  const out = { ...env }, here = env.APPDIR;
  for (const k of Object.keys(out)) if (/^(ELECTRON_|CHROME_|ORIGINAL_XDG_|GDK_BACKEND$|NODE_OPTIONS$)/.test(k)) delete out[k];
  if (!here) return out;
  for (const k of ["APPDIR", "APPIMAGE", "ARGV0", "OWD", "APPIMAGE_SILENT_INSTALL", "DESKTOPINTEGRATION"]) delete out[k];
  for (const [k, v] of Object.entries(out)) {
    if (!v.includes(here)) continue;
    const rest = v.split(":").filter((part) => part && !part.startsWith(here)).join(":");
    if (rest) out[k] = rest; else delete out[k];
  }
  return out;
}

function fromShell(env, wait) {
  return new Promise((done) => {
    const shell = env.SHELL || (MAC ? "/bin/zsh" : "/bin/bash");
    // awk instead of `env`: a value can have line breaks in it. \001 between the variables.
    const script = `printf %s ${MARK}; awk 'BEGIN { for (k in ENVIRON) printf "%s=%s\\001", k, ENVIRON[k] }'; printf %s ${MARK}`;
    let child, out = "";
    try {
      child = spawn(shell, ["-i", "-l", "-c", script], { env: { ...env, CCMINI_READS_ENV: "1" }, stdio: ["ignore", "pipe", "ignore"], detached: true });
    } catch { done(null); return; }
    const timer = setTimeout(() => { try { process.kill(-child.pid, "SIGKILL"); } catch { /* gone */ } done(null); }, wait);
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (d) => { out += d; });
    child.on("error", () => { clearTimeout(timer); done(null); });
    child.on("close", () => {
      clearTimeout(timer);
      const text = out.split(MARK)[1];
      if (!text) { done(null); return; }
      const found = {};
      for (const part of text.split("\u0001")) {
        const at = part.indexOf("=");
        if (at > 0) found[part.slice(0, at)] = part.slice(at + 1);
      }
      done(found.PATH ? found : null);
    });
  });
}

async function userEnv(wait = 10000) {
  const env = cleaned(process.env);
  if (!WINDOWS && !process.env.TERM) {  // with TERM it was started in a terminal, and has everything already
    const mine = await fromShell(env, wait);
    for (const [k, v] of Object.entries(mine || {})) if (!NOT_OURS.test(k) && k !== "CCMINI_READS_ENV") env[k] = v;
  }
  if (MAC && !env.LANG && !env.LC_ALL) env.LANG = "en_US.UTF-8";  // Terminal does this; without it git and others garble names
  return env;
}

module.exports = { userEnv, cleaned };
