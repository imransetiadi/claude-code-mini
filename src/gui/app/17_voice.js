// ---------- voice input: dictate into the message box (the browser's own speech recognition) ----------
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
function micUI() {
  const b = $("mic"), on = !!rec;
  b.hidden = !SpeechRec; b.classList.toggle("rec", on); b.setAttribute("aria-pressed", on ? "true" : "false");
  b.title = on ? t("Stop dictating", "Berhenti mendikte") : t("Dictate your message (voice input)", "Dikte pesan (input suara)");
  b.setAttribute("aria-label", b.title);
}
function toggleMic() {
  if (rec) { rec.stop(); return; }
  let base = input.value, fin = "";
  if (base && !/\s$/.test(base)) base += " ";
  const r = new SpeechRec();
  r.lang = LANG === "id" ? "id-ID" : "en-US"; r.continuous = true; r.interimResults = true;
  r.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      if (e.results[i].isFinal) fin += e.results[i][0].transcript; else interim += e.results[i][0].transcript;
    }
    input.value = base + fin + interim; autosize(); keyHint();
  };
  r.onerror = (e) => {
    if (e.error === "aborted") return;
    const why = { "not-allowed": t("the microphone isn't allowed for this page (check the site settings in your browser; it needs localhost or https)",
        "mikrofon belum diizinkan untuk halaman ini (cek pengaturan situs di browser; butuh localhost atau https)"),
      "service-not-allowed": t("this browser doesn't allow speech recognition here", "browser ini tidak mengizinkan pengenalan suara di sini"),
      "no-speech": t("nothing was heard", "tidak ada suara yang terdengar"), "audio-capture": t("no microphone was found", "mikrofon tidak ditemukan"),
      network: t("the browser's speech service can't be reached", "layanan suara browser tidak bisa dihubungi") }[e.error] || e.error;
    toast(t("Voice input stopped: ", "Input suara berhenti: ") + why, "err");
  };
  r.onend = () => { rec = null; micUI(); input.focus({ preventScroll: true }); };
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

