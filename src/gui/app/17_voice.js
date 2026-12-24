// ---------- voice input: dictate into the message box (the browser's own speech recognition) ----------
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
// The desktop app has no speech service of its own (Chrome's belongs to Google Chrome), but the system types what you say
// into any text field.
const DICTATE = DESKTOP && { win32: () => t("Press Windows+H to dictate into the message box.", "Tekan Windows+H untuk mendikte ke kotak pesan."),
  darwin: () => t("Press the microphone key (F5) to dictate into the message box. It is switched on in System Settings > Keyboard > Dictation.",
    "Tekan tombol mikrofon (F5) untuk mendikte ke kotak pesan. Mengaktifkannya di System Settings > Keyboard > Dictation.") }[DESKTOP.platform];
let rec = null;
// What was said so far. Chrome on Android calls every guess final (with confidence 0) and repeats the words before it in the
// next one ("open", "open the", "open the file"): only the longest of such a row counts.
function spoken(results) {
  const list = [...results].map(r => ({ text: r[0].transcript, sure: r[0].confidence > 0 }));
  const plain = (x) => x.text.trim().toLowerCase();
  return list.filter((x, i) => x.sure || !list[i + 1] || !plain(list[i + 1]).startsWith(plain(x))).map(x => x.text).join("");
}
function micUI() {
  const b = $("mic"), on = !!rec;
  b.hidden = DESKTOP ? !DICTATE : !SpeechRec || !window.isSecureContext; b.classList.toggle("rec", on); b.setAttribute("aria-pressed", on ? "true" : "false");
  b.title = on ? t("Stop dictating", "Berhenti mendikte") : t("Dictate your message (voice input)", "Dikte pesan (input suara)");
  b.setAttribute("aria-label", b.title);
}
function toggleMic() {
  if (DESKTOP) { toast(DICTATE(), "info"); input.focus(); return; }
  if (rec) { rec.stop(); return; }
  let base = input.value;
  if (base && !/\s$/.test(base)) base += " ";
  const r = new SpeechRec();
  r.lang = LANG === "id" ? "id-ID" : "en-US"; r.continuous = true; r.interimResults = true;
  r.onresult = (e) => { input.value = base + spoken(e.results); autosize(); keyHint(); };
  r.onerror = (e) => {
    if (e.error === "aborted") return;
    const why = { "not-allowed": t("the microphone isn't allowed for this page (check the site settings in your browser; it needs localhost or https)",
        "mikrofon belum diizinkan untuk halaman ini (cek pengaturan situs di browser; butuh localhost atau https)"),
      "service-not-allowed": t("this browser doesn't allow speech recognition here", "browser ini tidak mengizinkan pengenalan suara di sini"),
      "no-speech": t("nothing was heard", "tidak ada suara yang terdengar"), "audio-capture": t("no microphone was found", "mikrofon tidak ditemukan"),
      network: t("the browser's speech service can't be reached", "layanan suara browser tidak bisa dihubungi") }[e.error] || e.error;
    toast(t("Voice input stopped: ", "Input suara berhenti: ") + why, "err");
  };
  r.onend = () => { rec = null; micUI(); backToBox(); };
  try { r.start(); } catch (e) { toast(t("Voice input couldn't start", "Input suara tidak bisa dimulai"), "err"); return; }
  rec = r; micUI();
  let told = true;
  try { told = localStorage.getItem("ccmini.mictold") === "1"; localStorage.setItem("ccmini.mictold", "1"); } catch (e) { /* tanpa storage */ }
  if (!told) toast(t("Listening… Your browser turns the speech into text (Chrome sends the audio to Google for that).",
    "Mendengarkan… Browser yang mengubah suara jadi teks (Chrome mengirim audionya ke Google untuk itu)."), "info");
  else announce(t("Listening", "Mendengarkan"));
}
$("mic").onclick = toggleMic;
micUI();

