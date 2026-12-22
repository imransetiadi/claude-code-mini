// ---------- menyalin: tombol salin + /copy ----------
const ICON_COPY = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,32H88a8,8,0,0,0-8,8V80H40a8,8,0,0,0-8,8V216a8,8,0,0,0,8,8H168a8,8,0,0,0,8-8V176h40a8,8,0,0,0,8-8V40A8,8,0,0,0,216,32ZM160,208H48V96H160Zm48-48H176V88a8,8,0,0,0-8-8H96V48H208Z"/></svg>';
const ICON_OK = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z"/></svg>';
const answers = [];  // teks asli (Markdown) jawaban Claude, untuk "/copy"
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (e) {  // tanpa Clipboard API: textarea tersembunyi + execCommand
    const ta = mk("textarea"); ta.value = text; ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;pointer-events:none";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e2) { ok = false; }
    ta.remove();
    return ok;
  }
}
function copyBtn(tip, getText, label) {  // label: teks di samping ikon (mis. "Salin" di bawah jawaban)
  const b = mk("button", "cpy" + (label ? " wide" : "")); b.type = "button";
  const paint = (svg, text) => { b.innerHTML = svg; if (label) b.appendChild(document.createTextNode(text)); };
  paint(ICON_COPY, label);
  b.dataset.tip = tip; b.setAttribute("aria-label", tip);
  b.onclick = async (e) => {
    e.stopPropagation();
    const ok = await copyText(getText());
    paint(ok ? ICON_OK : ICON_COPY, ok ? t("Copied", "Disalin") : label); b.classList.toggle("ok", ok); b.classList.toggle("fail", !ok);
    b.dataset.tip = ok ? t("Copied", "Disalin") : t("Copy failed", "Gagal menyalin");
    clearTimeout(b._t);
    b._t = setTimeout(() => { paint(ICON_COPY, label); b.classList.remove("ok", "fail"); b.dataset.tip = tip; }, 1600);
  };
  return b;
}
function toast(text, kind) {
  if (kind === "err") {  // error: tetap terlihat sampai ditutup (tidak hilang sebelum sempat dibaca)
    $("errtext").textContent = text; $("errtoast").hidden = false; return;
  }
  const t = $("toast"); t.innerHTML = kind ? icon(kind === "ok" ? "check-circle" : kind) : "";
  t.appendChild(document.createTextNode(text)); t.classList.add("on");
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("on"), 3000);
}
function announce(text) {  // pembaca layar: status penting diumumkan tanpa memindahkan fokus
  const r = $("sr"); r.textContent = ""; clearTimeout(r._t); r._t = setTimeout(() => { r.textContent = text; }, 100);  // juga di tab latar belakang
}
$("errclose").onclick = () => { $("errtoast").hidden = true; input.focus({ preventScroll: true }); };
const COPY_FAILED = () => t("Copy failed: use the copy button on the code block", "Gagal menyalin: pakai tombol salin di blok kodenya");
function codeText(pre) { return pre.textContent.replace(/\n$/, ""); }  // tanpa Enter di akhir: aman ditempel di terminal
function copyCmd(text) {  // "/copy" / "/copy N" diketik di kolom pesan: disalin di browser, tidak dikirim ke Claude
  const m = text.match(/^\/copy(?:\s+(\S+))?$/i);
  if (!m) return false;
  let what = t("Claude's last answer", "Jawaban terakhir Claude"), val = answers[answers.length - 1];
  if (m[1]) {
    const pre = /^\d+$/.test(m[1]) ? chat.querySelector('pre[data-copy="' + m[1] + '"]') : null;
    what = t("Code block ", "Blok kode ") + m[1]; val = pre ? codeText(pre) : undefined;
  }
  if (val === undefined) toast(m[1] ? t("There's no code block " + m[1] + " (see the number on each code block's copy button)",
    "Blok kode " + m[1] + " tidak ada (lihat nomor di tombol salin tiap blok kode)") : t("No answer from Claude to copy yet", "Belum ada jawaban Claude untuk disalin"));
  else copyText(val).then(ok => toast(ok ? what + t(" copied", " disalin") : COPY_FAILED(), ok ? "ok" : "err"));
  return true;
}

