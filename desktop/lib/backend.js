"use strict";
// claude-code-mini itself: the installed command with --gui, in the background. The window shows the page it serves.
const { spawn } = require("node:child_process");
const { EventEmitter } = require("node:events");
const { WINDOWS } = require("./files");

// Its own port, so that what the page remembers (theme, unsent text) is always there: a browser keeps that per address
const PORT = 18765;
const URL_LINE = /http:\/\/127\.0\.0\.1:(\d{1,5})\/\?t=([\w-]+)/;
const KEEP = 200;  // lines of output, for the page that says what went wrong

// Events: "url" (address; again after a restart), "exit" (code, whether it had started)
class Backend extends EventEmitter {
  constructor(command, env, folder, args = []) {
    super();
    Object.assign(this, { url: "", origin: "", token: "", lines: [], alive: true, stopping: false });
    const argv = [folder, "--gui", "--no-browser", "--port", String(PORT), ...args];
    // its own process group: Ctrl+C in a terminal that started the window doesn't reach it, and kill() gets all of it
    this.child = spawn(command, argv, {
      cwd: folder, env: { ...env, CCMINI_WINDOW_PID: String(process.pid) }, windowsHide: true, detached: !WINDOWS, stdio: ["ignore", "pipe", "pipe"],
    });
    let rest = "";
    const read = (d) => {
      const lines = (rest + d).split(/\r?\n/);
      rest = lines.pop();
      lines.forEach((l) => this.line(l));
    };
    for (const s of [this.child.stdout, this.child.stderr]) { s.setEncoding("utf8"); s.on("data", read); }
    let gone = false;
    const end = (code) => {
      if (gone) return;
      gone = true; this.alive = false; read("\n");
      this.emit("exit", code, this.url !== "");
    };
    this.child.on("error", (e) => { this.lines.push(String(e.message || e)); end(1); });
    this.child.on("exit", (code) => setTimeout(() => end(code === null ? 1 : code), 100));  // its last output arrives a moment later
  }

  line(raw) {
    const text = raw.replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").trimEnd();
    const m = URL_LINE.exec(text);
    if (m) {
      Object.assign(this, { url: m[0], origin: `http://127.0.0.1:${m[1]}`, token: m[2] });
      this.emit("url", this.url);
    } else if (text) {
      this.lines.push(text);
      this.lines.splice(0, this.lines.length - KEEP);
    }
  }

  async api(action, body = {}, wait = 5000) {
    const r = await fetch(`${this.origin}/api/${action}`, {
      method: "POST", headers: { "Content-Type": "application/json", "X-CCMini-Token": this.token }, body: JSON.stringify(body), signal: AbortSignal.timeout(wait),
    });
    return r.json();
  }

  // The conversations in which closing the window would interrupt something
  async busy() {
    try {
      const r = await this.api("slots", {}, 2000);
      return (r.items || []).filter((s) => s.busy || s.asking || s.tasks).map((s) => s.title);
    } catch { return []; }  // it doesn't answer: nothing to save by waiting
  }

  // As with "Quit" in the page: conversations are closed properly. After `wait` ms it is stopped anyway.
  async stop(wait = 8000) {
    this.stopping = true;
    if (!this.alive) return;
    const ended = new Promise((done) => { this.once("exit", done); });
    const late = (ms) => new Promise((done) => { setTimeout(() => done("late"), ms); });
    if (this.token) await this.api("send", { text: "/exit" }).catch(() => { /* it is closing, or hangs */ });
    if (!this.token || await Promise.race([ended, late(wait)]) === "late") {
      this.kill();
      await Promise.race([ended, late(3000)]);
    }
  }

  kill() {
    if (!this.alive || !this.child.pid) return;
    if (WINDOWS) spawn("taskkill.exe", ["/pid", String(this.child.pid), "/t", "/f"], { windowsHide: true, stdio: "ignore" }).on("error", () => { /* gone */ });
    else try { process.kill(-this.child.pid, "SIGKILL"); } catch { /* gone */ }
  }
}

module.exports = { Backend, PORT };
