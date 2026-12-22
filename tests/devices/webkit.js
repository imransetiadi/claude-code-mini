const L = require("./lib.js"); const I = L.info(process.argv[2]), DIR = process.argv[3];
(async () => {
  const { b, page } = await L.phone("iPhone 15", {}, "webkit"); const S = (n) => page.screenshot({ path: DIR + "/webkit-" + n + ".png" });
  const active = () => page.evaluate(() => { const a = document.activeElement; return a ? a.tagName + "#" + a.id + "." + a.className : ""; });
  const blur = () => page.evaluate(() => document.activeElement && document.activeElement.blur());
  const wide = () => page.evaluate(() => { const w = document.documentElement.clientWidth, out = []; if (document.documentElement.scrollWidth > w) out.push("PAGE " + document.documentElement.scrollWidth); if (visualViewport.scale !== 1) out.push("scale " + visualViewport.scale); return out.join(); });
  await page.goto(I.url); await L.connected(page); await page.waitForTimeout(400);
  console.log("vw", await page.evaluate(() => [innerWidth, innerHeight, matchMedia("(pointer:coarse)").matches, matchMedia("(hover:none)").matches].join()));
  console.log("focus after load:", await active()); await S("01-start");
  // small inputs / targets
  const audit = (where) => page.evaluate((where) => {
    const out = []; for (const e of document.querySelectorAll("button,a,select,input,textarea,summary,[role=option]")) {
      const r = e.getBoundingClientRect(), cs = getComputedStyle(e); if (!r.width || !r.height || cs.visibility === "hidden" || e.closest("[inert]")) continue;
      if (r.right < 0 || r.left > innerWidth) continue;
      const nm = e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (e.className && typeof e.className === "string" ? "." + e.className.split(" ").join(".") : "") + " '" + (e.innerText || e.getAttribute("aria-label") || "").trim().slice(0, 18).replace(/\n/g, " ") + "'";
      if (/INPUT|TEXTAREA|SELECT/.test(e.tagName) && parseFloat(cs.fontSize) < 16) out.push("font" + cs.fontSize + " " + nm);
      const bf = getComputedStyle(e, "::before"); const grown = bf.position === "absolute" && bf.content !== "none";
      if (!grown && (r.height < 36 || r.width < 36)) out.push(Math.round(r.width) + "x" + Math.round(r.height) + " " + nm);
      if (r.right > innerWidth + 1 && !e.closest(".md, pre, .scroll")) out.push("CUT " + nm);
    } return where + ":\n   " + [...new Set(out)].join("\n   ");
  }, where);
  console.log(await audit("start"));
  await L.say(page, "[[say:Hello **world**]]"); await L.answered(page, "Hello world"); console.log("focus after send:", await active());
  await L.say(page, "[[say:# Table and code\\n\\n| Name | Value | Description | More |\\n|---|---|---|---|\\n| alpha_long_identifier | 123456789 | a long description of the thing | yes |\\n| beta | 2 | short | no |\\n\\n```python\\ndef a_function_with_a_long_name(argument_one, argument_two, argument_three=None):\\n    return argument_one\\n```\\n\\nA very long link https://example.com/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa and `inline_code_that_is_really_long_and_does_not_break_anywhere_at_all_in_the_line`]]");
  await L.answered(page, "Table and code"); await page.waitForTimeout(300); await S("02-table"); console.log("wide", await wide()); console.log(await audit("conversation"));
  await L.say(page, "[[sh:echo one > from-phone.txt && python3 -c 'print(1)' && echo a-much-longer-command-line-that-needs-wrapping-on-a-phone]]");
  await page.locator(".ask:not(.done)").waitFor({ timeout: 60000 }); await page.waitForTimeout(400); await S("03-ask"); console.log("focus with permission card:", await active()); console.log("wide", await wide()); console.log(await audit("ask"));
  await page.locator(".ask:not(.done) .opts button").first().tap(); await L.answered(page, "SELESAI"); console.log("focus after answering:", await active());
  await L.say(page, "[[ask:Which colour do you want for the button?|Blue|Green||*Which sizes should be supported?|Small|Large]]");
  await page.locator(".ask.questions:not(.done)").waitFor({ timeout: 60000 }); await page.waitForTimeout(400); await S("04-questions"); console.log(await audit("questions"));
  await page.locator(".ask.questions .q").nth(0).locator("button").first().tap(); await page.locator(".ask.questions .q").nth(1).locator("button").first().tap();
  console.log("focus after picking:", await active());
  await page.locator(".ask.questions .qactions button").first().tap(); await L.idle(page); await page.waitForTimeout(500);
  await L.say(page, "[[edit:" + I.file + '|"halo"|"hello there"]]'); await L.answered(page, "SELESAI");
  await page.waitForTimeout(500); await S("06-changed"); console.log(await audit("changed"));
  await page.locator("#gitbtn").tap(); await page.locator("#changes", { hasText: "hello there" }).waitFor({ timeout: 30000 }); await page.waitForTimeout(500); await S("07-changes"); console.log("focus in changes:", await active()); console.log(await audit("changes")); 
  await page.locator("#chgclose").tap(); await page.waitForTimeout(300);
  await blur(); await page.locator("#sidetoggle").tap(); await page.waitForTimeout(500); await S("08-side"); console.log("focus after opening history:", await active()); console.log(await audit("side"));
  await page.locator("#sidenew").tap(); await page.locator("#chat .empty").waitFor({ timeout: 60000 }); await page.waitForTimeout(500); console.log("after + New: side open?", await page.evaluate(() => document.body.className), "focus:", await active());
  await page.locator("#sidetoggle").tap().catch(() => {}); await page.waitForTimeout(500); 
  if (await page.evaluate(() => !document.body.classList.contains("side-open"))) { await page.locator("#sidetoggle").tap(); await page.waitForTimeout(400); }
  await blur(); await page.locator("#sessions .sess:not(.on) .open").first().tap(); await page.locator("#chat .reply").first().waitFor({ timeout: 60000 }); await page.waitForTimeout(800); console.log("after picking conversation: body", await page.evaluate(() => document.body.className), "focus:", await active()); await S("09-picked");
  await blur(); await page.evaluate(() => { document.getElementById("main").scrollTop = 0; dispatchEvent(new Event("touchmove")); }); await page.waitForTimeout(400); await S("10-top");
  if (await page.locator("#tobottom").isVisible()) { await page.locator("#tobottom").tap(); await page.waitForTimeout(300); console.log("focus after to-bottom:", await active()); } else console.log("to-bottom not visible");
  for (const [id, n] of [["#setbtn", "11-set"], ["#themebtn", "12-theme"], ["#morebtn", "13-more"]]) { await blur(); await page.locator(id).tap(); await page.waitForTimeout(400); await S(n); console.log("focus after " + id, await active()); console.log(await audit(id)); await page.keyboard.press("Escape"); await page.waitForTimeout(200); }
  await page.locator("#morebtn").tap(); console.log("more items:", (await page.locator("#moremenu button").allInnerTexts()).map(s => s.replace(/\n/g, "/")).join(" | "));
  console.log("errors", page.errors); await b.close(); await freeze(); process.exit(0);
})().catch((e) => { console.log("EXC", e); process.exit(1); });
async function freeze() {
  const P = await L.proxy(I.port); const url = "http://127.0.0.1:" + P.port + "/?t=" + I.token;
  const { b, page } = await L.phone("iPhone 15", {}, "webkit"); await page.goto(url); await L.connected(page); await page.waitForTimeout(500);
  await L.say(page, "[[say:first]]"); await L.answered(page, "first");
  const lines = Array.from({ length: 60 }, (_, i) => "- line " + i).join("\\n");
  await L.say(page, "[[say:" + lines + "]]"); await L.answered(page, "line 59");
  await page.locator("#input").fill("half a sentence"); 
  // reading position somewhere in the middle
  await page.evaluate(() => { dispatchEvent(new Event("touchmove")); document.getElementById("main").scrollTop = 200; }); await page.waitForTimeout(500);
  console.log("scrollTop before", await page.evaluate(() => document.getElementById("main").scrollTop));
  P.freeze(); await page.evaluate(() => { Object.defineProperty(document, "hidden", { value: true, configurable: true }); Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await fetch("http://127.0.0.1:" + I.port + "/api/send", { method: "POST", headers: { "Content-Type": "application/json", "X-CCMini-Token": I.token }, body: JSON.stringify({ text: "[[say:written while asleep]]" }) });
  await page.waitForTimeout(3000); P.thaw();
  await page.evaluate(() => { delete document.hidden; delete document.visibilityState; document.dispatchEvent(new Event("visibilitychange")); window.dispatchEvent(new Event("online")); });
  const t0 = Date.now(); let ok = false;
  while (Date.now() - t0 < 25000 && !ok) { ok = await page.locator("#chat .reply .md", { hasText: "written while asleep" }).count() > 0; await page.waitForTimeout(250); }
  console.log("answer visible after wake:", ok, (Date.now() - t0) + "ms", "label:", await page.locator("#conn").innerText(), "| box:", await page.locator("#input").inputValue(), "| scrollTop:", await page.evaluate(() => document.getElementById("main").scrollTop));
  // what does tapping Send do while the network is gone?
  P.freeze(); await page.locator("#input").fill("[[say:sent offline]]"); await page.locator("#send").tap(); await page.waitForTimeout(6000);
  console.log("send while offline (6 s): box=", JSON.stringify(await page.locator("#input").inputValue()), "toast=", await page.evaluate(() => [document.getElementById("toast").className, document.getElementById("toast").innerText, document.getElementById("errtoast").hidden, document.getElementById("errtext").innerText].join("|")), "banner=", await page.locator("#banner").innerText().catch(() => ""));
  P.thaw(); console.log("errors", page.errors); await b.close(); P.close();
}
