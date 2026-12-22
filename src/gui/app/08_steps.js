// ---------- kelompok langkah: kartu tool berturut-turut; yang sudah sukses diciutkan jadi satu baris ----------
let steps = null;  // kelompok yang masih menerima kartu (selama belum ada elemen lain sesudahnya)
const ICON_CARET = '<svg class="ic caret" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M181.66,133.66l-80,80a8,8,0,0,1-11.32-11.32L164.69,128,90.34,53.66a8,8,0,0,1,11.32-11.32l80,80A8,8,0,0,1,181.66,133.66Z"/></svg>';
function stepsGroup() {
  if (steps && steps.el === chat.lastElementChild) return steps;
  const el = mk("div", "steps open"), head = mk("button", "steps-head"), body = mk("div", "steps-body");
  head.type = "button"; head.setAttribute("aria-expanded", "true");
  head.innerHTML = ICON_CARET; head.appendChild(mk("span", "steps-sum"));
  head.onclick = () => { const o = !el.classList.contains("open"); el.classList.toggle("open", o); head.setAttribute("aria-expanded", o ? "true" : "false"); el.dataset.user = "1"; };
  el.append(head, body);
  const stick = nearBottom();
  place(el); lastLog = null;
  toBottom(stick);
  steps = { el, head, body, cards: [] };
  return steps;
}
function stepsSummary(g) {  // "3 langkah · Update ×2 · Bash" (+ "1 gagal" / "berjalan…")
  const counts = new Map();
  g.cards.forEach(c => counts.set(c.dataset.name, (counts.get(c.dataset.name) || 0) + 1));
  const names = [...counts].map(([n, k]) => n + (k > 1 ? " ×" + k : "")).join(" · ");
  const err = g.cards.filter(c => c.classList.contains("err")).length, run = g.cards.some(c => c.classList.contains("run"));
  let s = (g.cards.length === 1 ? names + (g.cards[0].dataset.sum ? " · " + g.cards[0].dataset.sum : "") : g.cards.length + t(" steps · ", " langkah · ") + names);
  if (err) s += " · " + err + t(" failed", " gagal");
  g.head.querySelector(".steps-sum").textContent = s;
  g.el.classList.toggle("err", !!err); g.el.classList.toggle("run", run);
  const open = g.el.classList.contains("open");
  g.head.title = run ? t("Running", "Sedang berjalan")
    : t(open ? "Click to hide the step details" : "Click to show the step details", "Klik untuk " + (open ? "menyembunyikan" : "melihat") + " rincian langkah");
}
function sealSteps() {  // ada elemen lain sesudah kelompok: ciutkan kalau semua langkahnya sukses
  const g = steps;
  if (!g) return;
  steps = null;
  stepsSummary(g);
  if (g.el.dataset.user) return;  // dibuka/ditutup sendiri oleh user: jangan diubah
  const ok = g.cards.every(c => !c.classList.contains("run") && !c.classList.contains("err"));
  g.el.classList.toggle("open", !ok); g.head.setAttribute("aria-expanded", ok ? "false" : "true");
}
function addTool(card) {
  const g = stepsGroup(), stick = nearBottom();
  g.body.appendChild(card); g.cards.push(card); stepsSummary(g);
  toBottom(stick);
}

