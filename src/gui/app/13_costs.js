// ---------- dashboard biaya (/cost): data dari catatan lokal usage.jsonl ----------
const fmtUsd = (v) => v > 0 && v < 0.01 ? "<$0.01" : "$" + (v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2));
const fmtDay = (d) => { const [, m, dd] = d.split("-").map(Number);
  return dd + " " + (LANG === "id" ? ["Jan","Feb","Mar","Apr","Mei","Jun","Jul","Agu","Sep","Okt","Nov","Des"] : ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"])[m - 1]; };
function niceMax(v) { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); for (const k of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * p >= v) return k * p; return 10 * p; }
const fmtTick = (v, max) => "$" + (max >= 10 ? Math.round(v) : max >= 1 ? v.toFixed(1) : v.toFixed(2));  // satu gaya per sumbu
const SVGNS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs, text) => { const e = document.createElementNS(SVGNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
function dailyChart(days) {
  // drawn at the width it is shown at, so the axis text is a real 12px on a phone too (it used to be scaled down to 5px)
  const W = Math.max(280, Math.min(712, $("usagebody").clientWidth || 640)), H = 200, L = 48, R = 8, T = 20, B = 28, ih = H - T - B, n = days.length, band = (W - L - R) / n;
  const bw = Math.min(24, band - 2), max = niceMax(Math.max(...days.map(d => d.cost)) * 1.1);  // room above the tallest bar for its label
  const box = mk("div", "ucol"), tip = mk("div", "utip"); tip.hidden = true;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": t("Cost per day, last 30 days", "Biaya per hari, 30 hari terakhir") });
  [0, 0.5, 1].forEach(f => {  // garis bantu tipis + angka sumbu yang bulat
    const y = T + ih - f * ih;
    svg.appendChild(sv("line", { class: "grid", x1: L, x2: W - R, y1: y, y2: y }));
    svg.appendChild(sv("text", { class: "axis", x: L - 8, y: y + 4, "text-anchor": "end" }, fmtTick(max * f, max)));
  });
  const peak = days.reduce((a, d, i) => d.cost > days[a].cost ? i : a, 0);
  days.forEach((d, i) => {
    const x = L + i * band + (band - bw) / 2, h = d.cost > 0 ? Math.max(2, d.cost / max * ih) : 0, y = T + ih - h, r = Math.min(4, h);
    const hit = sv("rect", { class: "hit", x: L + i * band, y: T, width: band, height: ih, role: "img", tabindex: i === n - 1 ? 0 : -1,
      "aria-label": fmtDay(d.date) + ": " + fmtUsd(d.cost) + ", " + d.turns + t(" turns", " giliran") });
    const show = () => { tip.textContent = ""; const b = mk("b", null, fmtUsd(d.cost)); tip.append(b, document.createTextNode(" · " + fmtDay(d.date) + " · " + d.turns + t(" turns", " giliran")));
      const fx = (x + bw / 2) / W; tip.style.left = (fx * 100) + "%"; tip.style.top = ((Math.min(y, T + ih - 8) - 8) / H * 100) + "%";
      tip.style.transform = fx > 0.75 ? "translate(-100%, -100%)" : fx < 0.25 ? "translate(0, -100%)" : "translate(-50%, -100%)";  // tetap di dalam kartu
      tip.hidden = false; };
    hit.addEventListener("pointerenter", show); hit.addEventListener("focus", show);
    hit.addEventListener("pointerleave", () => { tip.hidden = true; }); hit.addEventListener("blur", () => { tip.hidden = true; });
    svg.appendChild(hit);
    // ujung data membulat 4px, dasar persegi
    if (h > 0) svg.appendChild(sv("path", { class: "bar", d: `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${y + h}Z` }));
    else svg.appendChild(sv("g", {}));
    if (i === peak && d.cost > 0) svg.appendChild(sv("text", { class: "vlab", x: x + bw / 2, y: y - 6, "text-anchor": "middle" }, fmtUsd(d.cost)));
    if (i === 0 || i === n - 1 || i === Math.floor(n / 2)) svg.appendChild(sv("text", { class: "axis", x: i === 0 ? L : i === n - 1 ? W - R : x + bw / 2, y: H - 8,
      "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle" }, fmtDay(d.date)));  // first and last dates stay inside the chart
  });
  svg.addEventListener("keydown", (e) => {  // one Tab stop for the whole chart; the arrows walk through the days
    const hits = [...svg.querySelectorAll(".hit")], i = hits.indexOf(e.target), last = hits.length - 1;
    const j = { ArrowLeft: Math.max(0, i - 1), ArrowRight: Math.min(last, i + 1), Home: 0, End: last }[e.key];
    if (i < 0 || j === undefined) return;
    e.preventDefault(); hits[i].setAttribute("tabindex", -1); hits[j].setAttribute("tabindex", 0); hits[j].focus();
  });
  box.append(svg, tip);
  return box;
}
function hbars(items, total) {
  const box = mk("div", "hbars"), max = Math.max(...items.map(i => i.cost), 1e-9);
  items.forEach(it => {
    const row = mk("div", "hbar"), tr = mk("div", "track"), f = mk("div", "fill");
    f.style.width = Math.max(0.5, it.cost / max * 100) + "%"; tr.appendChild(f);
    const n = mk("span", "n", it.name); n.title = it.name;
    row.append(n, tr, mk("span", "c", fmtUsd(it.cost)));
    row.setAttribute("aria-label", it.name + ": " + fmtUsd(it.cost) + (total ? " (" + Math.round(it.cost / total * 100) + "%)" : ""));
    box.appendChild(row);
  });
  return box;
}
async function openUsage() {
  const dlg = $("usage"), body = $("usagebody");
  if (!dlg.open) { body.textContent = ""; body.appendChild(mk("p", "empty-u", t("Loading…", "Memuat…"))); dlg.showModal(); }
  const r = await post("usage", {});
  body.textContent = "";
  if (!r || !r.days) { body.appendChild(mk("p", "empty-u", t("Couldn't read the cost data.", "Data biaya tidak bisa dibaca."))); return; }
  const kp = mk("div", "kpis");
  [[t("Today", "Hari ini"), r.today], [t("7 days", "7 hari"), r.week], [t("30 days", "30 hari"), r.month], [t("Turns (30 days)", "Giliran (30 hari)"), r.turns, true]].forEach(([l, v, count]) => {
    const k = mk("div", "kpi"); k.append(mk("div", "l", l), mk("div", "v", typeof v === "number" && count ? String(v) : fmtUsd(v))); kp.appendChild(k);
  });
  body.appendChild(kp);
  body.appendChild(mk("h3", null, t("Spending limits", "Batas biaya")));
  if ((r.limits || []).length) {
    const lim = mk("div", "hbars");
    r.limits.forEach(l => {
      const row = mk("div", "hbar limit" + (l.pct >= 100 ? " over" : l.pct >= 80 ? " near" : "")), tr = mk("div", "track"), f = mk("div", "fill");
      const name = l.period === "day" ? t("Today", "Hari ini") : t("This month", "Bulan ini");
      f.style.width = Math.max(0.5, Math.min(100, l.pct)) + "%"; tr.appendChild(f);
      row.append(mk("span", "n", name), tr, mk("span", "c", fmtUsd(l.spent) + " / " + fmtUsd(l.cap)));
      row.setAttribute("aria-label", name + ": " + fmtUsd(l.spent) + t(" of ", " dari ") + fmtUsd(l.cap) + " (" + Math.round(l.pct) + "%)");
      lim.appendChild(row);
    });
    body.appendChild(lim);
  }
  body.appendChild(mk("p", "empty-u", (r.limits || []).length
    ? t("New messages are refused once a limit is reached. Change it with /budget.", "Pesan baru ditolak begitu batasnya tercapai. Ubah dengan /budget.")
    : t("No limit set. Type /budget day 5 or /budget month 50 to cap what you spend.", "Belum ada batas. Ketik /budget day 5 atau /budget month 50 untuk membatasi pengeluaran.")));
  if (!r.turns) { body.appendChild(mk("p", "empty-u", t("No costs recorded in the last 30 days. The numbers show up here after your first turn.",
    "Belum ada biaya tercatat 30 hari terakhir. Angkanya muncul di sini setelah giliran pertama."))); return; }
  body.appendChild(mk("h3", null, t("Per day", "Per hari")));
  body.appendChild(dailyChart(r.days));
  body.appendChild(mk("h3", null, "Per model"));
  body.appendChild(hbars(r.models, r.month));
  body.appendChild(mk("h3", null, t("Per project folder", "Per folder proyek")));
  body.appendChild(hbars(r.repos, r.month));
  if (r.cache && r.cache.total) {
    body.appendChild(mk("h3", null, t("Prompt cache", "Cache prompt")));
    body.appendChild(mk("p", "empty-u", r.cache.saved > 0
      ? t(r.cache.share + "% of the input tokens were read from the cache, which saved about " + fmtUsd(r.cache.saved) + ".",
        r.cache.share + "% token input dibaca dari cache, menghemat kira-kira " + fmtUsd(r.cache.saved) + ".")
      : t(r.cache.share + "% of the input tokens were read from the cache.", r.cache.share + "% token input dibaca dari cache.")));
  }
  const det = mk("details"); det.appendChild(mk("summary", null, t("View as a table", "Lihat sebagai tabel")));
  const tb = mk("table"), hd = mk("tr");
  [[t("Date", "Tanggal"), ""], [t("Cost", "Biaya"), "r"], [t("Turns", "Giliran"), "r"]].forEach(([h, c]) => { const th = mk("th", c || null, h); th.scope = "col"; hd.appendChild(th); });
  tb.appendChild(hd);
  r.days.slice().reverse().filter(d => d.turns).forEach(d => { const tr = mk("tr"); tr.append(mk("td", null, fmtDay(d.date) + " " + d.date.slice(0, 4)), mk("td", "r", "$" + d.cost.toFixed(4)), mk("td", "r", String(d.turns))); tb.appendChild(tr); });
  det.appendChild(tb); body.appendChild(det);
  body.appendChild(mk("p", "empty-u", t("From local records on this computer (usage.jsonl), across all conversations and folders. Your official bill is in the Anthropic Console.",
    "Dari catatan lokal di komputer ini (usage.jsonl), semua percakapan dan folder. Tagihan resmi ada di console Anthropic.")));
}
$("cost").onclick = openUsage;
H.open_usage = () => { if (!replaying) openUsage(); };

