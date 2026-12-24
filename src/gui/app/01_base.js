const TOKEN = __CCM_TOKEN__;
const $ = (id) => document.getElementById(id);
const DESKTOP = window.ccmDesktop || null;  // in the desktop app's own window (desktop/preload.js), not in a browser
const chat = $("chat"), main = $("main"), input = $("input"), sugg = $("sugg");
const st = { busy: false, asking: false, tasks: [], modes: {}, cycle: [], models: {}, efforts: {}, name: "", mode: "", model: "", effort: "", slot: "", slots: [] };
const tools = new Map(), asks = new Map(), sent = [];
let lastSpeaker = "", lastUserText = "";
let lastSeq = 0, lastLog = null, es = null, closed = false, histIdx = -1, replaying = true;
let suggItems = [], suggIdx = 0, suggTimer = null;
const BIG_PASTE = 32 * 1024;  // tempelan teks sebesar ini jadi lampiran .txt (prompt tetap ringkas), seperti T3 Code
let pasteSeq = 0, pasteInline = false;

// ---------- language: English (default) or Indonesian; the server says which (hello / "lang" event) ----------
let LANG = "en";
function t(en, id) { return LANG === "id" ? id : en; }
// static texts in page.html: elements with data-i18n="text|html|<attribute> …" are written in English;
// applyLang() swaps them using this dictionary (English -> Indonesian)
const I18N_ID = {
  "Claude's plan": "Rencana Claude",
  "Your questions": "Pertanyaanmu",
  "Question above (Alt+↑)": "Pertanyaan di atas (Alt+↑)",
  "Question above": "Pertanyaan di atas",
  "Find in this conversation": "Cari di percakapan ini",
  "Previous match (Shift+Enter)": "Hasil sebelumnya (Shift+Enter)",
  "Previous match": "Hasil sebelumnya",
  "Next match (Enter)": "Hasil berikutnya (Enter)",
  "Next match": "Hasil berikutnya",
  "Next question (Alt+↓)": "Pertanyaan berikutnya (Alt+↓)",
  "Next question": "Pertanyaan berikutnya",
  "Open conversations": "Percakapan yang sedang terbuka",
  "Lines Claude added and removed in this conversation (/status)": "Baris yang ditambah dan dihapus Claude di percakapan ini (/status)",
  "More": "Menu lainnya",
  "Skip to the message box": "Langsung ke kolom pesan",
  "Close message": "Tutup pesan",
  "Theme": "Tema",
  "Close": "Tutup",
  "Mode, model, and effort": "Mode, model, dan effort",
  "Permission mode (Shift+Tab to switch)": "Mode izin (Shift+Tab untuk ganti)",
  "Permission mode": "Mode izin",
  "How hard Claude thinks: higher is more thorough, but slower and more expensive":
    "Seberapa keras Claude berpikir: makin tinggi makin teliti, tapi lebih lambat dan lebih mahal",
  "Shift+Tab in the message box = switch mode": "Shift+Tab di kolom pesan = ganti mode",
  "Drop to attach": "Lepaskan untuk melampirkan",
  "Cost, last 30 days": "Biaya 30 hari terakhir",
  "Close the cost dashboard": "Tutup dashboard biaya",
  "Close (Esc)": "Tutup (Esc)",
  "Image preview (Esc or click to close)": "Pratinjau gambar (Esc atau klik untuk menutup)",
  "Chat history": "Riwayat obrolan",
  "Start a new conversation (old context is dropped)": "Mulai percakapan baru (konteks lama dibuang)",
  "+ New": "+ Baru",
  "Search conversations…": "Cari percakapan…",
  "Search conversations": "Cari percakapan",
  "Running": "Sedang berjalan",
  "Conversation": "Percakapan",
  "Jump to the latest message": "Ke pesan terbaru",
  "Stop Claude (Esc)": "Hentikan Claude (Esc)",
  "Command and file suggestions": "Saran perintah dan file",
  "Attach files or images (you can also drag them onto the window or paste them)":
    "Lampirkan file atau gambar (bisa juga diseret ke jendela atau ditempel)",
  "Attach files": "Lampirkan file",
  "Message to Claude": "Pesan untuk Claude",
  "Message box": "Kolom pesan",
  "Settings and status": "Pengaturan dan status",
  "Send (Enter)": "Kirim (Enter)",
  "Send": "Kirim",
  "<kbd>Enter</kbd> send · <kbd>Shift+Enter</kbd> new line · <kbd>/</kbd> commands · <kbd>@</kbd> files · <kbd>!</kbd> shell":
    "<kbd>Enter</kbd> kirim · <kbd>Shift+Enter</kbd> baris baru · <kbd>/</kbd> perintah · <kbd>@</kbd> file · <kbd>!</kbd> command",
  "CI status of the watched pull request (/pr watch)": "Status CI pull request yang dipantau (/pr watch)",
  "Waiting for the API limit to reset · /limit to choose automatic or manual resume":
    "Menunggu limit API reset · /limit untuk mengatur lanjut otomatis atau manual",
  "Project actions (.codeboy.json / t3.json): setup, dev, test…": "Aksi proyek (.codeboy.json / t3.json): setup, dev, test…",
  "Actions": "Aksi",
  "Project actions": "Aksi proyek",
  "File changes": "Perubahan file",
  "Changes": "Perubahan",
  "Reload": "Muat ulang",
  "Change source": "Sumber perubahan",
  "Files changed in Claude's last turn": "File yang diubah giliran terakhir Claude",
  "Last turn": "Giliran terakhir",
  "All changes that are not committed yet": "Semua perubahan yang belum masuk commit",
  "Uncommitted": "Belum masuk commit",
  "The whole branch compared with main/master": "Seluruh branch dibanding main/master",
  "Changed files": "Daftar file yang berubah",
  "Click a line number to reference it in your message. Keyboard: Tab to a number, ↑/↓ to move, Enter to reference it.":
    "Klik nomor baris untuk merujuknya di pesan. Keyboard: Tab ke nomornya, ↑/↓ untuk pindah, Enter untuk merujuk.",
  "Command palette": "Palet perintah",
  "Commit all changes; Claude writes the commit message (/commit)": "Commit semua perubahan; pesan commit ditulis Claude (/commit)",
  "Push the branch and open a GitHub pull request (/pr, needs gh)": "Push branch dan buat pull request GitHub (/pr, butuh gh)",
  "Create PR": "Buat PR",
  "Ask Claude to review these changes": "Minta Claude me-review perubahan ini",
  "Review with Claude": "Review oleh Claude",
};
function applyLang() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const en = el._en || (el._en = {});
    el.dataset.i18n.split(" ").forEach(k => {
      if (!(k in en)) en[k] = k === "text" ? el.textContent : k === "html" ? el.innerHTML : el.getAttribute(k);
      const v = t(en[k], I18N_ID[en[k]] || en[k]);
      if (k === "text") el.textContent = v; else if (k === "html") el.innerHTML = v; else el.setAttribute(k, v);
    });
  });
}
// header of the attachment list in a message (same texts as ATT_HEADS in Python); both languages are recognized
const ATT_HEADS = ["📎 Attachments from the user (read them with the Read tool):", "📎 Lampiran dari user (baca dengan tool Read):"];
function attIndex(text) {  // where the attachment list starts (0 = whole message), -1 = no attachments
  let best = -1;
  ATT_HEADS.forEach(h => {
    const i = text.startsWith(h) ? 0 : text.indexOf("\n\n" + h);
    if (i >= 0 && (best < 0 || i < best)) best = i;
  });
  return best;
}
const IMG_MARK = / \((?:gambar|image)\)$/;  // "- path (image)" in the attachment list

if (location.search) history.replaceState(null, "", location.pathname);  // token tidak terlihat di address bar

function post(action, body, seconds) {  // seconds: give up when there is no answer by then
  const signal = seconds && window.AbortSignal && window.AbortSignal.timeout ? window.AbortSignal.timeout(seconds * 1000) : undefined;
  return fetch("/api/" + action, { method: "POST", signal, headers: { "Content-Type": "application/json", "X-CCMini-Token": TOKEN },
    body: JSON.stringify(Object.assign({ slot: st.slot }, body || {})) })
    .then(r => r.json().catch(() => ({})).then(j => r.ok ? j : Object.assign({ ok: false, failed: true, status: r.status, error: t("rejected (", "ditolak (") + r.status + ")" }, j)))
    .catch(() => ({ ok: false, failed: true, error: t("not connected to CodeBoy", "tidak tersambung ke CodeBoy") }));
}
function refusal(r) {  // why the server did not take a message ("" = it did): not reachable, or refused (e.g. --budget used up)
  return r.failed || (r.ok === false && r.error) ? String(r.error || "").replace(/\.$/, "") : "";
}
function sendCmd(text) {  // a button that sends a command or message for the user: a refusal is shown, never swallowed
  return post("send", { text }).then(r => {
    const why = refusal(r);
    if (why) toast(t("Not sent: ", "Tidak terkirim: ") + why, "err");
    return r;
  });
}
function mk(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
// Back to the message box after a click somewhere else, ready to type. Not on a touch screen: there it opens the keyboard
// over what the tap was about to show.
const touch = () => window.matchMedia("(pointer: coarse)").matches;
function backToBox() { if (!touch()) input.focus({ preventScroll: true }); }
