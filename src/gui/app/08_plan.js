// ---------- Claude's plan: its own checklist, always in view above the message box ----------
// One line (progress, the item it is on, "3 of 5"); a click lists every item. Fed by the event "plan".
let plan = [], planOpen = false, planGone = "";  // planGone = the unfinished plan that was closed by hand
try { planOpen = localStorage.getItem("ccmini.plan") === "1"; } catch (e) { /* no storage */ }
const PLAN_TICK = '<svg class="ic" viewBox="0 0 256 256" fill="none" stroke="currentColor" stroke-width="24" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M56 136l48 48L200 80"/></svg>';
const planOver = () => plan.length > 0 && plan.every(x => x.status === "completed");
const planKey = () => plan.map(x => x.text).join("\n");
function setPlan(items) { plan = items || []; drawPlan(); }
function drawPlan() {
  const box = $("plan");
  box.hidden = !plan.length || planGone === planKey();
  if (box.hidden) { box.textContent = ""; return; }
  const done = plan.filter(x => x.status === "completed").length, over = done === plan.length;
  const now = plan.find(x => x.status === "in_progress") || plan.find(x => x.status !== "completed");
  const line = mk("button", "plan-line"), bar = mk("span", "plan-bar"), row = mk("div", "plan-row"), focus = box.contains(document.activeElement);
  line.type = "button"; line.setAttribute("aria-expanded", planOpen ? "true" : "false");
  plan.forEach(x => bar.appendChild(mk("i", x.status)));
  bar.setAttribute("aria-hidden", "true");
  line.append(mk("span", "plan-n", t(done + " of " + plan.length, done + " dari " + plan.length)), bar,
    mk("span", "plan-now", over ? t("Plan finished", "Rencana selesai") : (now.status === "in_progress" && now.active) || now.text));
  line.insertAdjacentHTML("beforeend", ICON_CARET);
  line.title = planOpen ? t("Hide Claude's plan", "Sembunyikan rencana Claude") : t("Show Claude's plan", "Tampilkan rencana Claude");
  line.onclick = () => {
    planOpen = !planOpen; drawPlan();
    try { localStorage.setItem("ccmini.plan", planOpen ? "1" : "0"); } catch (e) { /* no storage */ }
  };
  row.appendChild(line);
  if (!st.busy) row.appendChild(iconBtn(ICON_X, t("Hide this plan", "Tutup rencana ini"), () => { planGone = planKey(); drawPlan(); input.focus(); }));
  box.textContent = ""; box.classList.toggle("busy", st.busy); box.classList.toggle("over", over);
  if (planOpen && !(st.asking && !sideWide())) {  // on a phone a question needs the room more
    const list = mk("ol", "plan-list");
    plan.forEach(x => {
      const li = mk("li", x.status), mark = mk("span", "mark");
      if (x.status === "completed") mark.innerHTML = PLAN_TICK;
      li.append(mark, mk("span", "txt", x.status === "in_progress" && x.active ? x.active : x.text));
      li.appendChild(mk("span", "sr-only", { completed: t("done", "selesai"), in_progress: t("in progress", "sedang dikerjakan"), pending: t("not started", "belum mulai") }[x.status]));
      list.appendChild(li);
    });
    box.appendChild(list);
    const cur = list.querySelector(".in_progress"); if (cur) setTimeout(() => cur.scrollIntoView({ block: "nearest" }));
  }
  box.appendChild(row);
  if (focus) line.focus({ preventScroll: true });
}
