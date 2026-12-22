const net = require("net"), fs = require("fs");
const pw = require("playwright");
const info = (d) => JSON.parse(fs.readFileSync(d + "/url.json"));
// proxy that can go silent (phone asleep / Wi-Fi gone: no FIN, no RST) and come back
function proxy(port) {
  const st = { frozen: false, conns: new Set() };
  const srv = net.createServer((c) => {
    const u = net.connect(port, "127.0.0.1"); const pair = { c, u, dead: false }; st.conns.add(pair);
    c.on("data", (d) => { if (!pair.dead && !st.frozen) u.write(d); }); u.on("data", (d) => { if (!pair.dead && !st.frozen) c.write(d); });
    const end = () => { if (pair.dead || st.frozen) return; st.conns.delete(pair); c.destroy(); u.destroy(); };
    c.on("close", () => { st.conns.delete(pair); u.destroy(); }); u.on("close", end); c.on("error", () => {}); u.on("error", () => {});
  });
  st.freeze = () => { st.frozen = true; for (const p of st.conns) p.dead = true; };
  st.thaw = () => { st.frozen = false; };
  return new Promise((r) => srv.listen(0, "127.0.0.1", () => { st.port = srv.address().port; st.close = () => { srv.close(); for (const p of st.conns) { p.c.destroy(); p.u.destroy(); } }; r(st); }));
}
async function phone(name, extra = {}, engine = "chromium") {
  const b = await pw[engine].launch();
  const ctx = await b.newContext({ ...pw.devices[name], locale: "en-US", ...extra });
  const page = await ctx.newPage(); page.errors = [];
  page.on("pageerror", (e) => page.errors.push(String(e))); page.on("console", (m) => { if (m.type() === "error") page.errors.push(m.text()); });
  page.on("dialog", (d) => d.accept());
  return { b, ctx, page };
}
const connected = (page) => page.locator("#conn", { hasText: "connected" }).waitFor({ timeout: 30000 });
const idle = (page) => page.waitForFunction(() => document.getElementById("working").hidden, null, { timeout: 60000 });
async function say(page, t) { await page.locator("#input").fill(t); await page.locator("#send").tap(); }
async function answered(page, t) { await page.locator("#chat .reply .md", { hasText: t }).last().waitFor({ timeout: 60000 }); await idle(page); }
module.exports = { info, proxy, phone, connected, idle, say, answered, devices: pw.devices };
