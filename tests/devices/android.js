// Real Chrome on a real Android system (emulator), driven over adb. The keyboard is Android's own.
const { _android } = require("playwright"), { execFileSync } = require("child_process"), fs = require("fs"), path = require("path");
const I = JSON.parse(fs.readFileSync(process.argv[2] + "/url.json")), DIR = process.argv[3];
const adb = (...a) => execFileSync("adb", a, { maxBuffer: 5e7 }); const sh = (c) => adb("shell", c).toString().trim();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let n = 0; const shot = (name) => fs.writeFileSync(path.join(DIR, "android-" + String(n += 1).padStart(2, "0") + "-" + name + ".png"), adb("exec-out", "screencap", "-p"));
const ime = () => /mInputShown=true/.test(sh("dumpsys input_method | grep mInputShown || true")) ? "keyboard OPEN" : "keyboard closed";
const back = () => { if (/OPEN/.test(ime())) sh("input keyevent 4"); };
let page;
const view = async (what) => console.log(what, ime(), await page.evaluate(() => { const v = visualViewport, i = document.getElementById("input").getBoundingClientRect(), h = document.querySelector("header").getBoundingClientRect(), a = document.activeElement;
  return JSON.stringify({ inner: [innerWidth, innerHeight], visual: [Math.round(v.width), Math.round(v.height), "top " + Math.round(v.offsetTop), "scale " + v.scale.toFixed(2)], scrollY: Math.round(scrollY), body: Math.round(document.body.getBoundingClientRect().height), input: [Math.round(i.top), Math.round(i.bottom)], header: [Math.round(h.top), Math.round(h.bottom)], focus: a.tagName + "#" + a.id, wide: document.documentElement.scrollWidth - document.documentElement.clientWidth }); }));
const step = async (name, f) => { try { await f(); } catch (e) { console.log("FAIL", name, String(e.message).split("\n").slice(0, 3).join(" | ")); shot("fail-" + name); } };
const idle = () => page.waitForFunction(() => document.getElementById("working").hidden, null, { timeout: 60000 });
const answered = async (t) => { await page.locator("#chat .reply .md", { hasText: t }).last().waitFor({ timeout: 60000 }); await idle(); };
const say = async (t) => { await page.locator("#input").fill(t); await page.locator("#send").tap(); };
const post = (text) => fetch("http://127.0.0.1:" + I.port + "/api/send", { method: "POST", headers: { "Content-Type": "application/json", "X-CCMini-Token": I.token }, body: JSON.stringify({ text }) });
(async () => {
  const [dev] = await _android.devices(); console.log(dev.model(), sh("wm size"), sh("wm density"));
  sh("settings put system accelerometer_rotation 0"); sh("settings put system user_rotation 0"); sh("svc wifi enable"); sh("svc data enable"); sh("pm grant com.android.chrome android.permission.POST_NOTIFICATIONS || true"); await sleep(1500);
  const ctx = await dev.launchBrowser({ viewport: null, hasTouch: true }); ctx.setDefaultTimeout(9000);
  page = ctx.pages()[0] || await ctx.newPage(); const errors = []; page.on("pageerror", (e) => errors.push(String(e))); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); }); page.on("dialog", (d) => d.accept());
  await page.goto("http://10.0.2.2:" + I.port + "/?t=" + I.token); await page.locator("#conn", { hasText: "connected" }).waitFor({ timeout: 30000 }); await sleep(1500);
  console.log("speech", await page.evaluate(() => [navigator.userAgent, typeof webkitSpeechRecognition, "mic hidden " + document.getElementById("mic").hidden, "secure " + isSecureContext, typeof Notification, "clipboard " + !!navigator.clipboard].join("; ")));
  await view("start"); shot("start");
  await step("keyboard", async () => { await page.locator("#input").tap(); await sleep(2500); await view("message box tapped"); shot("keyboard");
    sh("input text hello"); await sleep(800); await view("typed"); shot("typed"); console.log("box", JSON.stringify(await page.locator("#input").inputValue()));
    // tap the keyboard's own Enter key: bottom right corner of the screen
    const [w, h] = sh("wm size").match(/(\d+)x(\d+)/).slice(1).map(Number); sh("input tap " + Math.round(w * 0.92) + " " + Math.round(h * 0.908)); await sleep(1500); shot("enter-key"); await view("Enter on the keyboard"); console.log("box", JSON.stringify(await page.locator("#input").inputValue()), "bubbles", await page.locator("#chat .user").count()); await page.locator("#input").fill(""); });
  await step("say", async () => { await say("[[say:Hello **world**]]"); await answered("Hello world"); await sleep(800); await view("answered"); shot("answered"); });
  await step("permission", async () => { await say("[[sh:python3 -c 'print(6*7)' && echo a-long-command-that-has-to-wrap-on-a-small-screen]]"); await page.locator(".ask:not(.done)").waitFor({ timeout: 60000 }); await sleep(1500); await view("permission"); shot("permission");
    await page.locator('.ask:not(.done) .opts button[data-value="no"]').tap(); await sleep(2000); await view("reason field"); console.log("reason field at", await page.locator(".ask:not(.done) .reason input").evaluate(e => { const r = e.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom), "of", innerHeight].join(" "); })); await sleep(1500); shot("reason"); await page.locator(".ask:not(.done) .reason input").fill("not now"); await page.locator(".ask:not(.done) .reason button").tap(); await idle(); await sleep(1000); await view("after the answer"); shot("after-reason"); });
  await step("long", async () => { back(); await sleep(1000); await say("[[say:" + Array.from({ length: 50 }, (_, i) => "- line " + i).join("\\n") + "]]"); await answered("line 49"); await sleep(1000); await view("long answer"); shot("long");
    await page.locator("#input").tap(); await sleep(2000); await view("long answer, keyboard"); shot("long-keyboard"); back(); await sleep(1500); await view("keyboard closed with Back"); shot("keyboard-closed");
    await page.evaluate(() => { dispatchEvent(new Event("touchmove")); document.getElementById("main").scrollTop = 0; }); await sleep(800); await page.locator("#tobottom").tap(); await sleep(2000); await view("jump to the latest message"); shot("to-bottom"); });
  await step("panels", async () => { back(); await sleep(500); await page.locator("#sidetoggle").tap(); await sleep(1200); shot("history"); await page.locator("#sesssearch").tap(); await sleep(2000); await view("history search"); shot("history-search"); back(); await sleep(800); await page.locator("#sidehide").tap(); await sleep(600);
    await page.locator("#gitbtn").tap(); await sleep(1500); shot("changes"); await page.locator("#chgclose").tap(); await sleep(500); await page.locator("#setbtn").tap(); await sleep(800); shot("settings"); await page.locator("#mode").tap(); await sleep(1500); shot("mode-list"); sh("input keyevent 4"); await sleep(500); await page.keyboard.press("Escape"); });
  await step("asleep", async () => { sh("input keyevent 26"); await sleep(1000); sh("svc wifi disable"); sh("svc data disable"); await sleep(20000); await post("[[say:written while asleep]]"); await sleep(4000);
    sh("svc wifi enable"); sh("svc data enable"); await sleep(6000); sh("input keyevent 224"); sh("wm dismiss-keyguard"); const t = Date.now(); await sleep(500);
    let ok = false; while (Date.now() - t < 60000 && !ok) { ok = await page.locator("#chat .reply .md", { hasText: "written while asleep" }).count() > 0; await sleep(300); }
    console.log("awake again: answer visible", ok, Date.now() - t, "ms", await page.locator("#conn").innerText(), await page.locator("#banner").innerText()); shot("awake"); });
  await step("wifi", async () => { sh("svc wifi disable"); sh("svc data disable"); await sleep(8000); console.log("offline 8 s:", await page.locator("#conn").innerText(), "|", await page.locator("#banner").innerText()); shot("offline"); await say("[[say:sent offline]]"); await sleep(5000); console.log("sent offline: box", JSON.stringify(await page.locator("#input").inputValue()), "err", await page.evaluate(() => document.getElementById("errtext").innerText)); shot("offline-send"); sh("svc wifi enable"); sh("svc data enable");
    const t = Date.now(); let ok = false; while (Date.now() - t < 45000 && !ok) { ok = (await page.locator("#conn").innerText()) === "connected" && await page.locator("#banner").isHidden(); await sleep(300); } console.log("online again: connected", ok, Date.now() - t, "ms"); shot("online"); });
  await step("mic", async () => { await page.locator("#mic").tap(); await sleep(3000); shot("mic"); console.log("mic", await page.evaluate(() => document.getElementById("toast").innerText)); });
  await step("attach", async () => { await page.locator("#attach").tap(); await sleep(3000); shot("attach-chooser"); sh("input keyevent 4"); await sleep(800); if (!/chrome/.test(sh("dumpsys window | grep mCurrentFocus"))) sh("input keyevent 4"); await sleep(1500); });
  await step("landscape", async () => { sh("settings put system accelerometer_rotation 0"); sh("settings put system user_rotation 1"); await sleep(3000); await view("landscape"); shot("landscape"); await page.locator("#input").tap(); await sleep(2000); await view("landscape, keyboard"); shot("landscape-keyboard"); back(); sh("settings put system user_rotation 0"); await sleep(2000); });
  console.log("errors", JSON.stringify(errors));
  // Android closed Chrome in the background: does the tab come back without scanning the code again?
  sh("am force-stop com.android.chrome"); await sleep(2000); sh("monkey -p com.android.chrome 1 2>/dev/null"); await sleep(9000); shot("chrome-restarted"); process.exit(0);
  await ctx.close(); await dev.close(); process.exit(0);
})().catch((e) => { console.log("EXC", e); try { shot("exception"); } catch (x) { /* */ } process.exit(1); });
