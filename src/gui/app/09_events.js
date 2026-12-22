// ---------- event dari claude-code-mini ----------
const H = {
  user(ev) {  // lampiran tampil sebagai label kecil, bukan daftar path
    lastSpeaker = "user"; lastUserText = ev.text || "";
    chat.querySelectorAll(".retry, .retryrow").forEach(x => x.remove());  // giliran baru: tombol ulangi lama tidak relevan
    const d = mk("div", "user"), text = ev.text || "";
    const i = attIndex(text);
    if (i < 0) d.textContent = text;
    else {
      if (i > 0) d.appendChild(document.createTextNode(text.slice(0, i)));
      const att = mk("div", "att");
      text.slice(i).split("\n").filter(l => l.startsWith("- ")).forEach(l => {
        const img = IMG_MARK.test(l), path = l.slice(2).replace(IMG_MARK, "");
        const name = path.split(/[\\/]/).pop();
        const span = mk("span"); span.innerHTML = icon(img ? "image" : "file-text"); span.appendChild(document.createTextNode(name)); span.title = path;
        if (!img) { att.appendChild(span); return; }
        const im = mk("img"); im.alt = name; im.title = name + t(" (click to enlarge)", " (klik untuk memperbesar)"); im.loading = "lazy";
        im.src = "/upload?p=" + encodeURIComponent(path);
        im.onerror = () => im.replaceWith(span);  // file sudah dihapus / bukan lampiran tersimpan: label saja
        im.onclick = () => showImage(im.src, name);
        im.tabIndex = 0; im.setAttribute("role", "button"); im.setAttribute("aria-label", t("Enlarge image ", "Perbesar gambar ") + name);
        im.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); showImage(im.src, name); } };
        att.appendChild(im);
      });
      d.appendChild(att);
    }
    add(d);
    if (ev.uuid) attachEdit(d, ev.uuid);
    stuck = true; $("tobottom").hidden = true; readerActs = -Infinity;  // pesan sendiri selalu terlihat, walau layar sedang digulir ke atas
  },
  draft(ev) {  // teks yang sedang ditulis Claude; diganti jawaban final (event assistant)
    speaker();
    let d = chat.querySelector(".reply.draft");
    const stick = nearBottom();
    if (!d) { d = mk("div", "reply draft"); d.appendChild(mk("div", "md")); add(d); }
    d.firstChild.innerHTML = ev.html; links(d.firstChild);
    toBottom(stick);
  },
  update(ev) { showUpdate(ev); },
  checkpoint(ev) {  // uuid prompt yang baru tercatat -> gelembung terakhir yang cocok dapat tombol Edit
    const bubbles = [...chat.querySelectorAll(".user:not([data-uuid])")];
    const b = bubbles.reverse().find(x => (x.textContent || "").startsWith((ev.text || "").slice(0, 40))) || bubbles[0];
    attachEdit(b, ev.uuid);
  },
  prefill(ev) {  // /edit: the text of the message to change (an unsent one comes back from the drafts, not from the replay)
    if (replaying && !ev.again) return;
    if (ev.again) {  // after the restart for an update: messages Claude didn't get yet, in front of what is being typed
      if (input.value.includes(ev.text)) return;
      input.value = ev.text + (input.value.trim() ? "\n\n" + input.value : ""); autosize(); saveDraft(); return;
    }
    input.value = ev.text || ""; autosize(); input.focus(); toast(t("Edit the message, then send it", "Ubah pesannya lalu kirim"), "pencil-simple");
  },
  speak(ev) { st.speak = !!ev.on; if (!ev.on) stopSpeaking(); },
  notice(ev) { if (!replaying) { toast(ev.text, "info"); notify(ev.text, st.name || "claude-code-mini"); announce(ev.text); } },
  models(ev) { st.models = ev.models || {}; st.modelInfo = ev.model_info || {}; selects(); },
  lang(ev) {  // the language was switched (from this tab or another): labels from the server + every text on the page
    LANG = ev.lang === "id" ? "id" : "en";
    if (ev.modes) st.modes = ev.modes;
    if (ev.efforts) st.efforts = ev.efforts;
    if (ev.models) st.models = ev.models;
    if (ev.model_info) st.modelInfo = ev.model_info;
    relabel();
  },
  reset(ev) {  // percakapan berganti: lembar baru, bukan lanjut di bawah percakapan sebelumnya
    draftConv = sessCurrent = ev.session || "";  // the history knows at once too: the conversation just left can be clicked again
    if (!replaying) useDraft(ev.kind !== "resume");  // text typed before "+ New" goes along to the new conversation
    switching(false); stopSpeaking();
    chat.textContent = ""; tools.clear(); asks.clear(); lastLog = null; steps = null; answers.length = 0; lastSpeaker = ""; lastUserText = "";
    if (ev.kind === "resume") {
      const ct = mk("div", "convtitle"); ct.appendChild(mk("span", null, ev.title || t("Previous conversation", "Percakapan sebelumnya"))); chat.appendChild(ct);
    } else chat.appendChild(emptyState());
    main.scrollTop = lastTop = 0; stuck = true;
    if (chat.animate) chat.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }],
      { duration: 240, easing: "ease-out" });
    title();
  },
  assistant(ev) {
    speaker();
    const box = mk("div", "reply"), d = mk("div", "md");
    d.innerHTML = ev.html; dressMarkdown(d);
    box.appendChild(d);
    if (ev.text) {
      answers.push(ev.text);
      const acts = mk("div", "acts");
      acts.appendChild(copyBtn(t("Copy answer · /copy", "Salin jawaban · /copy"), () => ev.text, t("Copy", "Salin")));
      const listen = window.speechSynthesis ? speakBtn(ev.text) : null;
      if (listen) acts.appendChild(listen);
      if (st.speak && !replaying) speak(ev.text, listen);
      if (lastUserText && !lastUserText.startsWith("/")) acts.appendChild(retryBtn(lastUserText));
      box.appendChild(acts);
    }
    add(box);
  },
  copy(ev) { copyText(ev.text).then(ok => toast(ok ? ev.what + t(" copied", " disalin") : COPY_FAILED(), ok ? "ok" : "err")); },
  thinking(ev) {
    speaker();
    const d = mk("details", "thinking");
    d.appendChild(mk("summary", null, t("✻ Thinking…", "✻ Berpikir…")));
    d.appendChild(mk("div", null, ev.text));
    add(d);
  },
  tool(ev) {
    if (!ev.nested) speaker();
    const card = mk("div", "tool run" + (ev.nested ? " nested" : ""));
    card.dataset.name = ev.name || ""; card.dataset.sum = (ev.summary || "").slice(0, 80);
    const head = mk("div", "head");
    head.appendChild(mk("span", "dot", "●"));
    head.appendChild(mk("span", "name", ev.name));
    if (ev.summary) head.appendChild(mk("span", "sum", ev.summary));
    if (ev.copy) head.appendChild(copyBtn(t("Copy command", "Salin command"), () => ev.copy));
    card.appendChild(head);
    if (ev.detail) {  // satu baris (mis. keterangan command) = teks biasa; beberapa baris (diff, kode) = monospace
      const pre = mk("pre", "detail"); pre.innerHTML = ev.detail;
      if (!pre.textContent.trim().includes("\n")) pre.classList.add("prose");
      card.appendChild(pre);
    }
    tools.set(ev.id, card);
    addTool(card);
  },
  tool_result(ev) {
    const box = mk("div", "result" + (ev.error ? " err" : ""));
    const out = mk("pre", null, ev.summary || "");
    if (!(ev.summary || "").includes("\n") && !ev.full) out.classList.add("prose");
    box.appendChild(out);
    if (ev.full) {
      const d = mk("details");
      d.appendChild(mk("summary", null, t("Show full output", "Lihat output lengkap")));
      d.appendChild(mk("pre", null, ev.full));
      box.appendChild(d);
    }
    const card = tools.get(ev.id);
    if (!card) { add(box); return; }
    const stick = nearBottom();
    card.classList.remove("run");
    if (ev.error) card.classList.add("err");
    card.appendChild(box);
    const g = card.closest(".steps");
    if (g) {
      if (steps && steps.el === g) stepsSummary(steps);
      else {  // kelompok sudah ditutup (hasil datang belakangan): perbarui ringkasannya
        const cards = [...g.querySelectorAll(":scope > .steps-body > .tool")];
        stepsSummary({ el: g, head: g.querySelector(".steps-head"), cards });
        if (ev.error && !g.dataset.user) { g.classList.add("open"); g.querySelector(".steps-head").setAttribute("aria-expanded", "true"); }
      }
    }
    toBottom(stick);
  },
  log(ev) {
    // akhir giliran: "✓ Selesai" lalu "  ·  4 langkah · … · biaya: $x · total sesi: $y" (bisa datang sebagai dua event);
    // server text in either language (English: "✓ Done" / "✓ Auto-response done", "12.3s", "cost: $x")
    const tmp = mk("div"); tmp.innerHTML = ev.html;
    const txt = tmp.textContent.trim();
    const head = /^(✓ (?:Selesai|Respons otomatis selesai|Done|Auto-response done))(?:\s+·\s+(.+))?$/s.exec(txt);
    const tail = !head && lastLog && lastLog.classList.contains("donestat") && !lastLog.dataset.full
      && lastLog === chat.lastElementChild && /^·\s+(.+)$/s.exec(txt);
    if (head || tail) {
      const row = head ? mk("div", "donestat") : lastLog;
      if (head) { row.appendChild(mk("span", "ok", head[1])); row.title = head[1]; add(row, true); }
      const stats = head ? head[2] : tail[1];
      if (stats) {
        const parts = stats.split(" · ").map(x => x.trim());
        const dur = parts.find(x => / detik$|^\d+(?:\.\d+)?s$/.test(x));
        const cost = (parts.find(x => /^(?:biaya|cost): /i.test(x)) || "").replace(/^(?:biaya|cost): /i, "");
        [dur, /^\$\d+(?:\.\d+)?$/.test(cost) ? fmtUsd(Number(cost.slice(1))) : cost].filter(Boolean).forEach(x => row.appendChild(mk("span", null, x)));
        row.title = row.title + " · " + parts.join(" · ");
        row.dataset.full = "1";
      }
      return;
    }
    if (lastLog && lastLog === chat.lastElementChild) {
      const stick = nearBottom();
      lastLog.insertAdjacentHTML("beforeend", ev.html);
      toBottom(stick);
      return;
    }
    const pre = mk("pre", "log");
    pre.innerHTML = ev.html;
    add(pre, true);
    if (/✗ (Berhenti|Terjadi error|Stopped|Error:)/.test(pre.textContent) && lastUserText && !replaying) {  // pemulihan: kirim ulang
      const row = mk("div", "retryrow"); row.appendChild(mk("span", null, t("This turn stopped because of an error.", "Giliran ini berhenti karena error.")));
      const b = mk("button"); b.type = "button"; b.innerHTML = icon("arrow-counter-clockwise");
      b.appendChild(document.createTextNode(t("Resend the last message", "Kirim ulang pesan terakhir")));
      const again = lastUserText; b.onclick = () => { row.remove(); sendCmd(again); };
      row.appendChild(b); add(row);
    }
  },
  ask(ev) {
    if (ev.kind === "questions") { questionsCard(ev); return; }
    notify(t("🔐 Claude needs permission", "🔐 Claude minta izin"), (st.name ? st.name + ": " : "") + (ev.title || t("a question is waiting for your answer", "pertanyaan menunggu jawaban")));
    const card = mk("div", "ask");
    const head = mk("div", "title"); head.id = "askt-" + ev.id;
    head.innerHTML = icon(ev.kind === "plan" ? "list-checks" : ev.kind === "choice" ? "question" : "lock-simple");
    head.appendChild(document.createTextNode((ev.title || "").replace(EMOJI_LEAD, "")));
    card.appendChild(head);
    card.setAttribute("role", "group"); card.setAttribute("aria-labelledby", head.id);
    if (!replaying) announce((ev.title || "").replace(EMOJI_LEAD, "") + t(". Choose with the up and down arrows, then press Enter.", ". Pilih dengan panah atas bawah lalu Enter."));
    if (ev.body) {
      const plan = ev.kind === "plan";
      const b = mk(plan ? "div" : "pre", "body" + (plan ? " md" : ""));
      b.innerHTML = ev.body;
      if (plan) dressMarkdown(b);
      card.appendChild(b);
    }
    const opts = mk("div", "opts");
    ev.options.forEach((o, i) => {
      const btn = mk("button");
      btn.dataset.value = o.value;
      btn.appendChild(mk("kbd", null, String(i + 1)));
      btn.appendChild(mk("span", null, o.label));
      if (o.note) btn.appendChild(mk("small", null, "(" + o.note + ")"));
      btn.onclick = () => choose(ev.id, o);
      opts.appendChild(btn);
    });
    card.appendChild(opts);
    card.appendChild(mk("div", "keyhint", t("↑↓ move · Enter select · or press 1–", "↑↓ pindah · Enter pilih · atau tekan 1–") + ev.options.length));
    asks.set(ev.id, { card, ev });
    add(card);
    if (!input.value) opts.firstChild.focus({ preventScroll: true });
    title();
  },
  answered(ev) {
    const a = asks.get(ev.id);
    if (!a) return;
    asks.delete(ev.id);
    a.card.classList.add("done");
    if (a.ev.kind === "questions") {  // tandai pilihan yang terkirim (juga di tab lain / setelah reload)
      a.card.querySelectorAll(".q").forEach(qd => {
        const ans = (ev.answers || {})[qd.dataset.q];
        const picked = ans == null ? [] : ans.split(", ");
        qd.querySelectorAll(".opts button").forEach(b => b.classList.toggle("chosen", picked.includes(b.dataset.label)));
      });
    }
    a.card.querySelectorAll(".opts button").forEach(b => {
      b.disabled = true;
      if (b.dataset.value === String(ev.value)) b.classList.add("chosen");
    });
    const r = a.card.querySelector(".reason");
    if (r) r.remove();
    // the chosen option stays on the card, highlighted; the "→ answer" line is only added when it says more than that
    // (a typed reason, "Let Claude decide", an answer given in another tab)
    const shown = [...a.card.querySelectorAll(".opts button.chosen")].map(x => x.dataset.label || (x.querySelector("span:not(.tick)") || x).textContent);
    if (!shown.length || shown.join(" · ") !== ev.label) a.card.appendChild(mk("div", "answer", "→ " + ev.label));
    if (document.activeElement === document.body || a.card.contains(document.activeElement)) backToBox();
    title();
  },
  status(s) {
    // daftar riwayat diperbarui saat percakapan berganti (/clear, lanjutkan) atau giliran selesai (judul & urutan)
    if (s.session !== st.session || (st.busy && !s.busy)) refreshSessions();
    st.lastStatus = s;
    if (st.busy && !s.busy && !s.asking) { notify(t("✓ Claude is done", "✓ Claude selesai"), st.name || "claude-code-mini"); if (!replaying) announce(t("Claude is done", "Claude selesai")); }
    chat.setAttribute("aria-busy", s.busy && !s.asking ? "true" : "false");
    st.session = s.session;
    if (s.session && s.session !== draftConv) { draftConv = s.session; if (!replaying) useDraft(true); }  // a new conversation got its id
    const stuck = s.stuck ? s.stuck_n + " " + s.stuck : "";  // only this conversation stopped (e.g. its folder is gone)
    if (stuck !== (st.stuck || "")) {
      st.stuck = stuck;
      if (stuck) banner(s.stuck, "err", [t("Try again", "Coba lagi"), () => post("reopen")]); else banner("");
    }
    st.busy = s.busy; st.asking = s.asking; st.tasks = s.tasks || []; st.mode = s.mode; st.model = s.model; st.effort = s.effort || "";
    $("working").hidden = !(s.busy || s.asking);
    $("workingText").textContent = s.working || (s.asking ? t("Waiting for your answer…", "Menunggu jawabanmu…") : t("Claude is working…", "Claude bekerja…"));
    const rows = $("rows");
    rows.textContent = "";
    (s.pending || []).forEach(x => rows.appendChild(mk("div", null, t("⏳ Claude reads this after the current step: ", "⏳ dibaca Claude setelah langkah ini: ") + x)));
    (s.queued || []).forEach(x => rows.appendChild(mk("div", null, t("⏳ after this turn: ", "⏳ setelah giliran selesai: ") + x)));
    (s.tasks || []).forEach(x => rows.appendChild(mk("div", null, x)));
    selects();
    $("edits").textContent = s.edits || "";
    $("ctx").textContent = s.ctx == null ? "" : t("context ", "konteks ") + s.ctx + "%";
    $("ctx").style.setProperty("--pct", s.ctx == null ? 0 : Math.min(100, s.ctx));
    $("ctx").classList.toggle("high", s.ctx != null && s.ctx >= 80);
    st.isGit = !!s.is_git;
    $("ci").innerHTML = s.ci ? icon("eye") : ""; if (s.ci) $("ci").appendChild(document.createTextNode("CI " + s.ci));
    $("ci").classList.toggle("fail", !!s.ci && /gagal|fail/i.test(s.ci));
    $("limit").innerHTML = s.limit ? icon("warning-circle") : ""; if (s.limit) $("limit").appendChild(document.createTextNode(s.limit));
    $("cost").textContent = (s.cost || "") + (s.cost_all ? t(" · all ", " · semua ") + s.cost_all : "");
    $("cost").title = s.cost_all ? t("This conversation's cost · total of all open conversations (--budget applies to the total)",
      "Biaya percakapan ini · total semua percakapan yang terbuka (--budget berlaku untuk totalnya)") : t("This conversation's cost", "Biaya percakapan ini");
    $("goal").innerHTML = s.goal ? icon("target") : ""; if (s.goal) $("goal").appendChild(document.createTextNode(s.goal.replace(EMOJI_LEAD, "")));
    input.placeholder = s.busy ? t("Follow-up message (Claude reads it after the current step)…", "Pesan susulan (dibaca Claude setelah langkah ini)…")
      : t("Type a message…", "Ketik pesan…");
    keyHint();
    title();
  },
  fatal(ev) { banner(ev.text, "err"); },
  bye(ev) {
    if (ev && ev.closed) { const other = st.slots.find(x => x.id !== st.slot); if (other) { switchSlot(other.id); return; } }
    if (ev && ev.restart) { restarting((st.update || {}).version || ""); return; }
    closed = true;
    if (es) es.close();
    banner(t("claude-code-mini has stopped. Run it again from the terminal to continue the conversation.",
      "claude-code-mini sudah berhenti. Jalankan lagi dari terminal untuk melanjutkan percakapan."), "err");
    connLabel("stopped");
    input.disabled = true; $("send").disabled = true; $("working").hidden = true;
  },
};

let helloSlot = "", spot = null;
function readingSpot() {  // the message at the top of the view, for a reader who scrolled up
  if (stuck) return null;
  const i = [...chat.children].findIndex(n => n.offsetTop + n.offsetHeight > main.scrollTop);
  return i < 0 ? null : { i, by: main.scrollTop - chat.children[i].offsetTop };
}
function backToSpot() {
  const n = spot && chat.children[spot.i];
  if (n) {
    main.style.scrollBehavior = "auto";
    main.scrollTop = n.offsetTop + spot.by; main.scrollTop = n.offsetTop + spot.by;  // twice: the first one gives skipped messages their real height
    main.style.scrollBehavior = ""; stuck = false; lastTop = main.scrollTop; $("tobottom").hidden = false;
  }
  spot = null;
}
function handle(ev) {
  if (ev.type === "hello") {
    spot = ev.slot && ev.slot === helloSlot ? readingSpot() : null;  // connected again: the conversation is drawn anew
    helloSlot = ev.slot || "";
    if (ev.slot) st.slot = ev.slot;
    try { sessionStorage.setItem("ccmini.slot", RUN + st.slot); } catch (e) { /* no storage */ }
    st.repo = ev.repo || ""; draftConv = "";
    LANG = ev.lang === "id" ? "id" : "en";  // before anything is drawn
    st.langs = ev.langs || st.langs;
    switching(false);
    chat.textContent = ""; chat.appendChild(emptyState());
    tools.clear(); asks.clear(); lastLog = null; steps = null; answers.length = 0; lastSeq = 0; replaying = true; lastSpeaker = ""; lastUserText = "";
    st.modes = ev.modes || {}; st.cycle = ev.cycle || []; st.models = ev.models || {}; st.efforts = ev.efforts || {};
    st.modelInfo = ev.model_info || {};
    st.name = ev.name || "";
    st.katex = ev.katex || null; st.speak = !!ev.speak;
    staticLabels();
    $("repo").innerHTML = icon("folder-simple"); $("repo").appendChild(document.createTextNode(ev.repo)); $("repo").title = ev.repo;
    if (ev.update && ev.update.run) {
      if (upd.run && upd.run !== ev.update.run) { location.reload(); return; }  // the app restarted while this page wasn't connected (a sleeping phone)
      upd.run = ev.update.run;
    }
    showUpdate(ev.update);
    title();
    return;
  }
  if (ev.type === "ready") { replaying = false; useDraft(draftKey.startsWith("new:")); backToSpot(); return; }
  if (ev.type !== "status") grew = performance.now();
  if (ev.seq) { if (ev.seq <= lastSeq) return; lastSeq = ev.seq; }
  if (!["draft", "status", "update", "copy", "models", "lang"].includes(ev.type)) dropDraft();
  const f = H[ev.type];
  if (f) f(ev);
}

let connState = "connecting";
function connLabel(state) {  // status koneksi di footer (teksnya mengikuti bahasa)
  if (state) connState = state;
  const c = $("conn");
  c.textContent = { connecting: t("connecting…", "menyambung…"), connected: t("connected", "terhubung"),
    lost: t("disconnected", "terputus"), stopped: t("stopped", "berhenti") }[connState];
  c.classList.toggle("lost", connState === "lost" || connState === "stopped");
}
// A reload stays in the conversation this tab was showing (parallel conversations), as long as the app is the same run.
const RUN = TOKEN.slice(0, 8) + ":";
try { const was = sessionStorage.getItem("ccmini.slot") || ""; if (was.startsWith(RUN)) st.slot = was.slice(RUN.length); } catch (e) { /* no storage */ }
const LOST = () => t("Lost the connection to claude-code-mini — retrying…", "Koneksi ke claude-code-mini terputus — mencoba lagi…");
let heard = 0, retryTimer = null, wakeTimer = null;  // heard: when the server last said something
function connect() {
  clearTimeout(retryTimer);
  const src = es = new EventSource("/events?t=" + encodeURIComponent(TOKEN) + (st.slot ? "&s=" + encodeURIComponent(st.slot) : ""));
  heard = Date.now();
  es.onopen = () => { heard = Date.now(); connLabel("connected"); if (!closed) { banner(""); st.stuck = ""; } };
  es.onerror = () => {
    if (closed || src !== es) return;
    connLabel("lost");
    if (src.readyState !== 2) { banner(LOST(), "err"); return; }  // the browser tries again by itself
    post("slots").then(r => {  // the browser gave up: is it still the same claude-code-mini?
      if (closed || src !== es) return;
      if (r.status !== 403) { banner(LOST(), "err"); retryTimer = setTimeout(reconnect, 3000); return; }
      banner(t("Lost the connection to claude-code-mini and can't reconnect. If you restart claude-code-mini, open the new URL printed in the terminal.",
        "Koneksi ke claude-code-mini terputus dan tidak bisa disambung lagi. Kalau claude-code-mini dijalankan ulang, buka URL baru yang dicetak di terminal."), "err");
    });
  };
  es.onmessage = (e) => {
    heard = Date.now();
    let ev;
    try { ev = JSON.parse(e.data); } catch (err) { return; }
    if (ev.type === "ping") return;
    try { handle(ev); } catch (err) { console.error(err); }
  };
}
function reconnect() {
  if (closed) return;
  if (es) es.close();
  connect();
}
// A phone whose screen was off, or that went from Wi-Fi to mobile data, often keeps a dead connection that never reports an
// error: the page said "connected" and new answers never came. The server says something every 10 seconds (PING_EVERY),
// so silence means the connection is gone.
setInterval(() => {
  if (closed || document.hidden || !es || es.readyState === 2 || Date.now() - heard < 25000) return;
  connLabel("lost"); banner(LOST(), "err"); reconnect();
}, 5000);
function awake() {  // the page is looked at again, or the network is back: don't wait for the next check
  if (closed || document.hidden || !es) return;
  if (connState === "lost") { reconnect(); return; }
  const last = heard;
  post("alive");  // a living connection answers with a ping
  clearTimeout(wakeTimer);
  wakeTimer = setTimeout(() => { if (heard === last) reconnect(); }, 2000);
}
document.addEventListener("visibilitychange", awake);
window.addEventListener("online", awake);
window.addEventListener("pageshow", awake);

