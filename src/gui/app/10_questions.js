// ---------- AskUserQuestion: Claude bertanya pilihan ganda ----------
function questionsCard(ev) {
  notify(t("❓ Claude asks", "❓ Claude bertanya"), (st.name ? st.name + ": " : "") + ((ev.questions[0] || {}).question || ""));
  const card = mk("div", "ask questions");
  const qt = mk("div", "title"); qt.id = "askt-" + ev.id; qt.innerHTML = icon("question");
  qt.appendChild(document.createTextNode((ev.title || "").replace(EMOJI_LEAD, "")));
  card.appendChild(qt); card.setAttribute("role", "group"); card.setAttribute("aria-labelledby", qt.id);
  if (!replaying) announce(t("Claude asks: ", "Claude bertanya: ") + ((ev.questions || [])[0] || {}).question);
  const qs = ev.questions || [], single = qs.length === 1 && !qs[0].multi;
  const blocks = qs.map((q) => {
    const qd = mk("div", "q");
    qd.dataset.q = q.question;
    const head = mk("div", "qhead");
    if (q.header) head.appendChild(mk("span", "chip", q.header));
    head.appendChild(mk("strong", null, q.question));
    if (q.multi) head.appendChild(mk("span", "multi", t("pick one or more", "boleh pilih lebih dari satu")));
    qd.appendChild(head);
    const opts = mk("div", "opts");
    q.options.forEach((o, i) => {
      const btn = mk("button");
      btn.type = "button";
      btn.dataset.label = o.label; btn.setAttribute("aria-pressed", "false");
      btn.appendChild(mk("span", "tick", "✓"));
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.description) btn.appendChild(mk("small", null, o.description));
      btn.onclick = () => pick(qd, q, btn);
      opts.appendChild(btn);
    });
    qd.appendChild(opts);
    const other = mk("input", "other");
    other.placeholder = t("Other: type your own answer…", "Lainnya: ketik jawabanmu sendiri…");
    other.setAttribute("aria-label", t("Other answer for: ", "Jawaban lain untuk: ") + q.question);
    other.oninput = () => { if (!q.multi && other.value.trim()) opts.querySelectorAll("button").forEach(b => b.classList.remove("chosen")); refresh(); };
    other.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); if (ready()) submit(); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); other.value = ""; other.blur(); refresh(); }
    };
    qd.appendChild(other);
    card.appendChild(qd);
    return { qd, q, opts, other };
  });
  const actions = mk("div", "qactions");
  const send = mk("button", "primary", t("Send answer", "Kirim jawaban"));
  send.type = "button";
  const skip = mk("button", null, t("Let Claude decide", "Biarkan Claude memutuskan"));
  skip.type = "button";
  const hint = mk("span", "hint", "");
  card.appendChild(mk("div", "keyhint", t("↑↓ move · Enter/Space select · numbers 1–9 · Tab to the Send button", "↑↓ pindah · Enter/Spasi pilih · angka 1–9 · Tab ke tombol Kirim")));
  actions.append(send, skip, hint);
  card.appendChild(actions);
  const answerOf = (b) => {
    const picked = [...b.opts.querySelectorAll("button.chosen")].map(x => x.dataset.label);
    const own = b.other.value.trim();
    if (own) picked.push(own);
    return picked.join(", ");
  };
  const ready = () => blocks.every(b => answerOf(b));
  function refresh() {
    const left = blocks.filter(b => !answerOf(b)).length;
    send.disabled = left > 0;
    hint.textContent = left ? (qs.length > 1 ? left + t(" unanswered", " pertanyaan belum dijawab") : t("pick an answer first", "pilih jawaban dulu")) : "";
  }
  function submit() {
    if (!ready()) return;
    const answers = {};
    blocks.forEach(b => { answers[b.q.question] = answerOf(b); });
    post("answer", { id: ev.id, value: JSON.stringify(answers) });
  }
  function pick(qd, q, btn) {
    if (card.classList.contains("done")) return;
    const b = blocks.find(x => x.qd === qd);
    if (q.multi) btn.classList.toggle("chosen");
    else {
      b.opts.querySelectorAll("button").forEach(x => x.classList.toggle("chosen", x === btn));
      b.other.value = "";
    }
    b.opts.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x.classList.contains("chosen") ? "true" : "false"));
    refresh();
    if (single) { submit(); return; }
    if (!q.multi) {  // lanjut ke pertanyaan berikutnya yang belum dijawab
      const next = blocks.find(x => !answerOf(x));
      if (next) (next.opts.firstChild || next.other).focus({ preventScroll: true });
      else send.focus({ preventScroll: true });
    }
  }
  send.onclick = submit;
  skip.onclick = () => post("answer", { id: ev.id, value: "skip" });
  card.pickKey = (n) => {  // tombol 1-9: pilihan di pertanyaan pertama yang belum dijawab
    const b = blocks.find(x => !answerOf(x)) || blocks[blocks.length - 1];
    const btn = b && b.opts.children[n - 1];
    if (btn) btn.click();
  };
  refresh();
  asks.set(ev.id, { card, ev });
  add(card);
  if (!input.value && blocks[0]) (blocks[0].opts.firstChild || blocks[0].other).focus({ preventScroll: true });
  title();
}

// ---------- pertanyaan izin / pilihan ----------
function choose(id, o) {
  const a = asks.get(id);
  if (!a) return;
  if (o.value === "no" && a.ev.reason) {
    if (a.card.querySelector(".reason")) { a.card.querySelector(".reason input").focus(); return; }
    const row = mk("div", "reason");
    const inp = mk("input");
    inp.placeholder = a.ev.reason; inp.setAttribute("aria-label", a.ev.reason);
    const go = mk("button", "primary", t("Send", "Kirim"));
    const submit = () => post("answer", { id, value: "no", reason: inp.value.trim() });
    go.onclick = submit;
    inp.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); submit(); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); row.remove(); }
    };
    row.appendChild(inp); row.appendChild(go);
    a.card.appendChild(row);
    inp.focus();
    return;
  }
  post("answer", { id, value: o.value });
}

