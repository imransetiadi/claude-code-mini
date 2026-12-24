"use strict";
(() => {
  const app = window.ccmStart, view = document.getElementById("view"), said = document.getElementById("said");
  let lang = "en", now = "", spoken = "";
  const t = (en, id) => (lang === "id" ? id : en);
  const mk = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const button = (label, run, cls) => {
    const b = mk("button", cls || "", label);
    b.type = "button";
    b.onclick = async () => { b.disabled = true; try { await run(); } finally { b.disabled = false; } };
    return b;
  };
  const acts = (...list) => { const d = mk("div", "acts"); d.append(...list.filter(Boolean)); return d; };
  const title = (text) => { const h = mk("h1", "", text); h.tabIndex = -1; return h; };
  const log = (lines) => {
    const d = mk("details"), pre = mk("pre", "", lines.join("\n"));
    pre.tabIndex = 0;
    d.append(mk("summary", "", t("Details", "Rincian")), pre);
    return d;
  };

  // Password field + button. done(result) after the key was accepted.
  function keyForm(error, done) {
    const form = mk("form"), field = mk("input"), send = mk("button", "primary", t("Save", "Simpan")), note = mk("p", "note" + (error ? " err" : ""), error);
    Object.assign(field, { type: "password", placeholder: "sk-ant-…", autocomplete: "off", spellcheck: false, required: true });
    field.setAttribute("aria-label", t("API key", "API key"));
    note.setAttribute("role", "status");
    form.append(field, send);
    form.onsubmit = async (e) => {
      e.preventDefault();
      send.disabled = true; note.className = "note"; note.textContent = t("Checking the key with Anthropic…", "Memeriksa key ke Anthropic…");
      const r = await app.saveKey(field.value).catch((x) => ({ ok: false, line: String(x.message || x) }));
      send.disabled = r.ok; note.className = "note " + (r.ok ? "ok" : "err"); note.textContent = r.line;
      if (r.ok) { field.value = ""; if (done) done(); } else { field.focus(); field.select(); }
    };
    return [form, note];
  }

  const views = {
    busy(s) {
      const first = s.log && s.log.length;
      const bar = mk("div", "bar"), fill = mk("i"), line = mk("p", "line");
      bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-label", s.title);
      bar.append(fill); line.id = "line"; bar.id = "bar";
      const out = [title(s.title)];
      if (first) out.push(mk("p", "", t("This happens once and takes a few minutes: it downloads Claude's engine (about 160 MB) from the internet.",
        "Ini hanya sekali dan butuh beberapa menit: mesin Claude (sekitar 160 MB) diunduh dari internet.")));
      return [...out, bar, line];
    },
    key(s) {
      return [title(t("Add your API key", "Masukkan API key")),
        mk("p", "", t("Claude runs on your own Anthropic API key, and Anthropic bills its use to you. The key stays on this computer and is only sent to Anthropic.",
          "Claude jalan dengan API key Anthropic milikmu, dan pemakaiannya ditagih Anthropic kepadamu. Key disimpan di komputer ini dan hanya dikirim ke Anthropic.")),
        ...keyForm(s.error, null),
        button(t("Create a key in the Claude Console", "Buat key di Claude Console"), () => app.link("keys"), "link")];
    },
    folder(s) {
      const list = mk("ul", "folders");
      s.recent.forEach((f) => {
        const li = mk("li"), b = button(f.name, () => app.openRecent(f.path));
        b.append(mk("small", "", f.path)); li.append(b); list.append(li);
      });
      const out = [title(t("Which project?", "Proyek yang mana?")),
        mk("p", "", t("Pick the folder Claude may work in. It can read it, edit files, and run commands there after asking you.",
          "Pilih folder tempat Claude boleh bekerja. Di sana Claude bisa membaca, mengubah file, dan menjalankan perintah setelah bertanya."))];
      if (s.recent.length) out.push(list);
      out.push(acts(button(t("Choose a folder…", "Pilih folder…"), () => app.pickFolder(), "primary")));
      return out;
    },
    error(s) {
      const out = [title(s.title)];
      if (s.text) out.push(mk("p", "", s.text));
      out.push(acts(button(t("Try again", "Coba lagi"), () => app.retry(), "primary"),
        s.can.repair && button(t("Repair", "Perbaiki"), () => app.repair()),
        s.can.rollback && button(t("Go back to ", "Kembali ke ") + s.can.rollback, () => app.rollback())));
      if (s.log.length) out.push(log(s.log));
      return out;
    },
    app(s) {
      const facts = mk("dl"), fact = (k, v) => facts.append(mk("dt", "", k), mk("dd", "", v));
      fact(t("Version", "Versi"), s.version);
      fact(t("Window", "Jendela"), `${s.window} (Electron ${s.electron})`);
      const again = mk("div"), key = keyForm("", () => {
        again.replaceChildren(acts(button(t("Restart to use it", "Mulai ulang untuk memakainya"), () => app.restart(), "primary")));
      });
      const back = s.previous
        ? [mk("p", "", t(`Version ${s.previous} is still on this computer. Going back takes a moment and needs no internet.`, `Versi ${s.previous} masih ada di komputer ini. Kembali ke sana sebentar saja dan tidak butuh internet.`)),
          acts(button(t("Go back to ", "Kembali ke ") + s.previous + "…", () => app.rollback()))]
        : [mk("p", "", t("After the first update, the version before it is kept here.", "Setelah update pertama, versi sebelumnya disimpan di sini."))];
      return [title(t("This app", "Aplikasi ini")), facts,
        mk("h2", "", t("Change the API key", "Ganti API key")), ...key, again,
        mk("h2", "", t("Previous version", "Versi sebelumnya")), ...back,
        mk("h2", "", t("Files", "File")), button(t("Show the app's files and log", "Tampilkan file dan log aplikasi"), () => app.showFiles(), "link")];
    },
  };

  function show(s) {
    lang = s.lang; document.documentElement.lang = lang;
    document.documentElement.classList.toggle("small", s.view === "app");
    const shape = JSON.stringify([s.view, s.title, s.error, lang, s.view === "busy" ? !!(s.log && s.log.length) : s]);
    if (shape !== now) {
      now = shape;
      view.replaceChildren(...views[s.view](s));
      const first = view.querySelector("input, h1");
      if (first && s.view !== "busy") first.focus();
    }
    if (s.view === "busy") {
      const bar = document.getElementById("bar"), known = typeof s.progress === "number";
      bar.classList.toggle("wait", !known);
      bar.firstChild.style.transform = known ? `scaleX(${Math.min(1, s.progress)})` : "";
      if (known) bar.setAttribute("aria-valuenow", String(Math.round(s.progress * 100))); else bar.removeAttribute("aria-valuenow");
      document.getElementById("line").textContent = s.line || "";
    }
    if (s.view !== "app" && s.title && s.title !== spoken) { spoken = s.title; said.textContent = s.title; }
  }
  app.onState((s) => { if (location.hash !== "#app") show(s); });
  app.state().then(show);
})();
