// ---------- sidebar riwayat obrolan ----------
let sessTimer = null, sessCurrent = "";
const sideWide = () => window.matchMedia("(min-width: 860px)").matches;
const sideOpen = () => document.body.classList.contains("side-open");
const SIDE_KEY = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘B" : "Ctrl+B";
function setSide(open, remember) {
  document.body.classList.toggle("side-open", open);
  $("sidetoggle").setAttribute("aria-pressed", open ? "true" : "false");
  sideTips();
  $("side").inert = !open;  // tersembunyi: isinya tidak bisa difokus lewat Tab
  $("side").setAttribute("aria-hidden", open ? "false" : "true");
  if (remember) chg.hidSide = false;  // chosen by hand: closing the Changes panel leaves it alone
  if (remember) { try { localStorage.setItem("ccmini.side", open ? "1" : "0"); } catch (e) { /* tanpa storage */ } }
  if (open) loadSessions();
}
function sideTips() {
  const open = sideOpen();
  const tip = (open ? t("Hide", "Sembunyikan") : t("Show", "Tampilkan")) + t(" chat history (", " riwayat obrolan (") + SIDE_KEY + ")";
  ["sidetoggle", "sidehide"].forEach(id => { $(id).title = tip; $(id).setAttribute("aria-label", tip); });
}
const ICON_BUG = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M144,92a12,12,0,1,1,12,12A12,12,0,0,1,144,92ZM100,80a12,12,0,1,0,12,12A12,12,0,0,0,100,80Zm116,64A87.76,87.76,0,0,1,213,167l22.24,9.72A8,8,0,0,1,232,192a7.89,7.89,0,0,1-3.2-.67L207.38,182a88,88,0,0,1-158.76,0L27.2,191.33A7.89,7.89,0,0,1,24,192a8,8,0,0,1-3.2-15.33L43,167A87.76,87.76,0,0,1,40,144v-8H16a8,8,0,0,1,0-16H40v-8a87.76,87.76,0,0,1,3-23L20.8,79.33a8,8,0,1,1,6.4-14.66L48.62,74a88,88,0,0,1,158.76,0l21.42-9.36a8,8,0,0,1,6.4,14.66L213,89.05a87.76,87.76,0,0,1,3,23v8h24a8,8,0,0,1,0,16H216ZM56,120H200v-8a72,72,0,0,0-144,0Zm64,95.54V136H56v8A72.08,72.08,0,0,0,120,215.54ZM200,144v-8H136v79.54A72.08,72.08,0,0,0,200,144Z"/></svg>';
const ICON_BRANCH = '<svg class="ic br" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M232,64a32,32,0,1,0-40,31v17a8,8,0,0,1-8,8H96a23.84,23.84,0,0,0-8,1.38V95a32,32,0,1,0-16,0v66a32,32,0,1,0,16,0V144a8,8,0,0,1,8-8h88a24,24,0,0,0,24-24V95A32.06,32.06,0,0,0,232,64ZM64,64A16,16,0,1,1,80,80,16,16,0,0,1,64,64ZM96,192a16,16,0,1,1-16-16A16,16,0,0,1,96,192ZM200,80a16,16,0,1,1,16-16A16,16,0,0,1,200,80Z"/></svg>';  // the branch mark in text lines (the character U+2387 is missing or misshapen in many fonts)
const ICON_EDIT = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M227.31,73.37,182.63,28.68a16,16,0,0,0-22.63,0L36.69,152A15.86,15.86,0,0,0,32,163.31V208a16,16,0,0,0,16,16H92.69A15.86,15.86,0,0,0,104,219.31L227.31,96a16,16,0,0,0,0-22.63ZM92.69,208H48V163.31l88-88L180.69,120ZM192,108.68,147.31,64l24-24L216,84.68Z"/></svg>';
const LOGO_S = document.querySelector(".brand .logo").outerHTML.replace('class="logo"', 'class="logo" aria-hidden="true"');
const LOGO = '<svg class="logo" viewBox="66 40 456 456" aria-hidden="true"><defs><linearGradient id="lbb" gradientUnits="userSpaceOnUse" x1="0" y1="80" x2="0" y2="264"><stop offset="0" stop-color="#3F86EE"/><stop offset="1" stop-color="#1F57C6"/></linearGradient><clipPath id="lbh"><path d="M106 228C92 268 90 318 97 352C111 426 174 487 246 487C318 487 377 426 391 352C397 318 396 268 384 228Z"/></clipPath></defs><path class="lf" d="M106 228C92 268 90 318 97 352C111 426 174 487 246 487C318 487 377 426 391 352C397 318 396 268 384 228Z"/><g clip-path="url(#lbh)" fill="#0E3A86" opacity=".18"><path d="M80 220H400V262C300 278 190 278 80 264Z"/><path transform="translate(-6 20)" d="M170 250C236 226 350 222 426 236C466 244 490 262 488 275C486 288 462 290 436 285C372 275 304 288 246 283C212 280 188 266 170 250Z"/></g><path fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="42" stroke="#0B1F42" d="M162 326C194 334 218 348 232 365C217 384 195 398 166 407M280 405C299 408 318 407 334 403"/><g transform="translate(0 -14)"><path fill="#EE2A3A" d="M218 88C217 64 232 57 248 58C265 59 277 67 275 88Z"/><path fill="url(#lbb)" d="M90 228C86 142 150 80 244 80C338 80 396 140 398 222C398 236 396 246 392 256C300 270 190 270 104 260C95 252 91 242 90 228Z"/><path fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="11" stroke="#17419A" d="M184 250C184 170 204 114 247 84C312 114 346 164 350 240"/><path transform="translate(1 15)" fill="#A50F23" stroke="#A50F23" stroke-width="18" stroke-linejoin="round" d="M170 250C236 226 350 222 426 236C466 244 490 262 488 275C486 288 462 290 436 285C372 275 304 288 246 283C212 280 188 266 170 250Z"/><path fill="#EE2A3A" stroke="#EE2A3A" stroke-width="18" stroke-linejoin="round" d="M170 250C236 226 350 222 426 236C466 244 490 262 488 275C486 288 462 290 436 285C372 275 304 288 246 283C212 280 188 266 170 250Z"/></g></svg>';  // logo (layar kosong); sumbernya tools/logo.py
const ICONS = {"speaker-high": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M155.51,24.81a8,8,0,0,0-8.42.88L77.25,80H32A16,16,0,0,0,16,96v64a16,16,0,0,0,16,16H77.25l69.84,54.31A8,8,0,0,0,160,224V32A8,8,0,0,0,155.51,24.81ZM32,96H72v64H32ZM144,207.64,88,164.09V91.91l56-43.55Zm54-106.08a40,40,0,0,1,0,52.88,8,8,0,0,1-12-10.58,24,24,0,0,0,0-31.72,8,8,0,0,1,12-10.58ZM248,128a79.9,79.9,0,0,1-20.37,53.34,8,8,0,0,1-11.92-10.67,64,64,0,0,0,0-85.33,8,8,0,1,1,11.92-10.67A79.83,79.83,0,0,1,248,128Z\"/></svg>", "folder-simple": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M216,72H130.67L102.93,51.2a16.12,16.12,0,0,0-9.6-3.2H40A16,16,0,0,0,24,64V200a16,16,0,0,0,16,16H216.89A15.13,15.13,0,0,0,232,200.89V88A16,16,0,0,0,216,72Zm0,128H40V64H93.33L123.2,86.4A8,8,0,0,0,128,88h88Z\"/></svg>", "lock-simple": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M208,80H176V56a48,48,0,0,0-96,0V80H48A16,16,0,0,0,32,96V208a16,16,0,0,0,16,16H208a16,16,0,0,0,16-16V96A16,16,0,0,0,208,80ZM96,56a32,32,0,0,1,64,0V80H96ZM208,208H48V96H208V208Z\"/></svg>", "question": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M140,180a12,12,0,1,1-12-12A12,12,0,0,1,140,180ZM128,72c-22.06,0-40,16.15-40,36v4a8,8,0,0,0,16,0v-4c0-11,10.77-20,24-20s24,9,24,20-10.77,20-24,20a8,8,0,0,0-8,8v8a8,8,0,0,0,16,0v-.72c18.24-3.35,32-17.9,32-35.28C168,88.15,150.06,72,128,72Zm104,56A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Zm-16,0a88,88,0,1,0-88,88A88.1,88.1,0,0,0,216,128Z\"/></svg>", "list-checks": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M224,128a8,8,0,0,1-8,8H128a8,8,0,0,1,0-16h88A8,8,0,0,1,224,128ZM128,72h88a8,8,0,0,0,0-16H128a8,8,0,0,0,0,16Zm88,112H128a8,8,0,0,0,0,16h88a8,8,0,0,0,0-16ZM82.34,42.34,56,68.69,45.66,58.34A8,8,0,0,0,34.34,69.66l16,16a8,8,0,0,0,11.32,0l32-32A8,8,0,0,0,82.34,42.34Zm0,64L56,132.69,45.66,122.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32,0l32-32a8,8,0,0,0-11.32-11.32Zm0,64L56,196.69,45.66,186.34a8,8,0,0,0-11.32,11.32l16,16a8,8,0,0,0,11.32,0l32-32a8,8,0,0,0-11.32-11.32Z\"/></svg>", "file-text": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M213.66,82.34l-56-56A8,8,0,0,0,152,24H56A16,16,0,0,0,40,40V216a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V88A8,8,0,0,0,213.66,82.34ZM160,51.31,188.69,80H160ZM200,216H56V40h88V88a8,8,0,0,0,8,8h48V216Zm-32-80a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,136Zm0,32a8,8,0,0,1-8,8H96a8,8,0,0,1,0-16h64A8,8,0,0,1,168,168Z\"/></svg>", "image": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M216,40H40A16,16,0,0,0,24,56V200a16,16,0,0,0,16,16H216a16,16,0,0,0,16-16V56A16,16,0,0,0,216,40Zm0,16V158.75l-26.07-26.06a16,16,0,0,0-22.63,0l-20,20-44-44a16,16,0,0,0-22.62,0L40,149.37V56ZM40,172l52-52,80,80H40Zm176,28H194.63l-36-36,20-20L216,181.38V200ZM144,100a12,12,0,1,1,12,12A12,12,0,0,1,144,100Z\"/></svg>", "play": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M232.4,114.49,88.32,26.35a16,16,0,0,0-16.2-.3A15.86,15.86,0,0,0,64,39.87V216.13A15.94,15.94,0,0,0,80,232a16.07,16.07,0,0,0,8.36-2.35L232.4,141.51a15.81,15.81,0,0,0,0-27ZM80,215.94V40l143.83,88Z\"/></svg>", "check": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M229.66,77.66l-128,128a8,8,0,0,1-11.32,0l-56-56a8,8,0,0,1,11.32-11.32L96,188.69,218.34,66.34a8,8,0,0,1,11.32,11.32Z\"/></svg>", "git-pull-request": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M104,64A32,32,0,1,0,64,95v66a32,32,0,1,0,16,0V95A32.06,32.06,0,0,0,104,64ZM56,64A16,16,0,1,1,72,80,16,16,0,0,1,56,64ZM88,192a16,16,0,1,1-16-16A16,16,0,0,1,88,192Zm120-31V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z\"/></svg>", "magnifying-glass": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M229.66,218.34l-50.07-50.06a88.11,88.11,0,1,0-11.31,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72.08,72.08,0,0,1,40,112Z\"/></svg>", "stop": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M200,40H56A16,16,0,0,0,40,56V200a16,16,0,0,0,16,16H200a16,16,0,0,0,16-16V56A16,16,0,0,0,200,40Zm0,160H56V56H200V200Z\"/></svg>", "target": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M221.87,83.16A104.1,104.1,0,1,1,195.67,49l22.67-22.68a8,8,0,0,1,11.32,11.32l-96,96a8,8,0,0,1-11.32-11.32l27.72-27.72a40,40,0,1,0,17.87,31.09,8,8,0,1,1,16-.9,56,56,0,1,1-22.38-41.65L184.3,60.39a87.88,87.88,0,1,0,23.13,29.67,8,8,0,0,1,14.44-6.9Z\"/></svg>", "arrow-counter-clockwise": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M224,128a96,96,0,0,1-94.71,96H128A95.38,95.38,0,0,1,62.1,197.8a8,8,0,0,1,11-11.63A80,80,0,1,0,71.43,71.39a3.07,3.07,0,0,1-.26.25L44.59,96H72a8,8,0,0,1,0,16H24a8,8,0,0,1-8-8V56a8,8,0,0,1,16,0V85.8L60.25,60A96,96,0,0,1,224,128Z\"/></svg>", "warning-circle": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm-8-80V80a8,8,0,0,1,16,0v56a8,8,0,0,1-16,0Zm20,36a12,12,0,1,1-12-12A12,12,0,0,1,140,172Z\"/></svg>", "check-circle": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M173.66,98.34a8,8,0,0,1,0,11.32l-56,56a8,8,0,0,1-11.32,0l-24-24a8,8,0,0,1,11.32-11.32L112,148.69l50.34-50.35A8,8,0,0,1,173.66,98.34ZM232,128A104,104,0,1,1,128,24,104.11,104.11,0,0,1,232,128Zm-16,0a88,88,0,1,0-88,88A88.1,88.1,0,0,0,216,128Z\"/></svg>", "paperclip": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M209.66,122.34a8,8,0,0,1,0,11.32l-82.05,82a56,56,0,0,1-79.2-79.21L147.67,35.73a40,40,0,1,1,56.61,56.55L105,193A24,24,0,1,1,71,159L154.3,74.38A8,8,0,1,1,165.7,85.6L82.39,170.31a8,8,0,1,0,11.27,11.36L192.93,81A24,24,0,1,0,159,47L59.76,147.68a40,40,0,1,0,56.53,56.62l82.06-82A8,8,0,0,1,209.66,122.34Z\"/></svg>", "map-pin": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,64a40,40,0,1,0,40,40A40,40,0,0,0,128,64Zm0,64a24,24,0,1,1,24-24A24,24,0,0,1,128,128Zm0-112a88.1,88.1,0,0,0-88,88c0,31.4,14.51,64.68,42,96.25a254.19,254.19,0,0,0,41.45,38.3,8,8,0,0,0,9.18,0A254.19,254.19,0,0,0,174,200.25c27.45-31.57,42-64.85,42-96.25A88.1,88.1,0,0,0,128,16Zm0,206c-16.53-13-72-60.75-72-118a72,72,0,0,1,144,0C200,161.23,144.53,209,128,222Z\"/></svg>", "git-diff": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M112,152a8,8,0,0,0-8,8v28.69L66.34,151A8,8,0,0,1,64,145.37V95a32,32,0,1,0-16,0v50.38a23.85,23.85,0,0,0,7,17L92.69,200H64a8,8,0,0,0,0,16h48a8,8,0,0,0,8-8V160A8,8,0,0,0,112,152ZM40,64A16,16,0,1,1,56,80,16,16,0,0,1,40,64Zm168,97V110.63a23.85,23.85,0,0,0-7-17L163.31,56H192a8,8,0,0,0,0-16H144a8,8,0,0,0-8,8V96a8,8,0,0,0,16,0V67.31L189.66,105a8,8,0,0,1,2.34,5.66V161a32,32,0,1,0,16,0Zm-8,47a16,16,0,1,1,16-16A16,16,0,0,1,200,208Z\"/></svg>", "info": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216Zm16-40a8,8,0,0,1-8,8,16,16,0,0,1-16-16V128a8,8,0,0,1,0-16,16,16,0,0,1,16,16v40A8,8,0,0,1,144,176ZM112,84a12,12,0,1,1,12,12A12,12,0,0,1,112,84Z\"/></svg>", "x": "<svg class=\"ic\" viewBox=\"0 0 256 256\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z\"/></svg>"};
ICONS["pencil-simple"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M227.31,73.37,182.63,28.68a16,16,0,0,0-22.63,0L36.69,152A15.86,15.86,0,0,0,32,163.31V208a16,16,0,0,0,16,16H92.69A15.86,15.86,0,0,0,104,219.31L227.31,96a16,16,0,0,0,0-22.63ZM92.69,208H48V163.31l88-88L180.69,120ZM192,108.68,147.31,64l24-24L216,84.68Z"/></svg>';
ICONS["eye"] = '<svg class="ic" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M247.31,124.76c-.35-.79-8.82-19.58-27.65-38.41C194.57,61.26,162.88,48,128,48S61.43,61.26,36.34,86.35C17.51,105.18,9,124,8.69,124.76a8,8,0,0,0,0,6.5c.35.79,8.82,19.57,27.65,38.4C61.43,194.74,93.12,208,128,208s66.57-13.26,91.66-38.34c18.83-18.83,27.3-37.61,27.65-38.4A8,8,0,0,0,247.31,124.76ZM128,192c-30.78,0-57.67-11.19-79.93-33.25A133.47,133.47,0,0,1,25,128,133.33,133.33,0,0,1,48.07,97.25C70.33,75.19,97.22,64,128,64s57.67,11.19,79.93,33.25A133.46,133.46,0,0,1,231.05,128C223.84,141.46,192.43,192,128,192Zm0-112a48,48,0,1,0,48,48A48.05,48.05,0,0,0,128,80Zm0,80a32,32,0,1,1,32-32A32,32,0,0,1,128,160Z"/></svg>';
const icon = (name) => ICONS[name] || "";
const EMOJI_LEAD = /^[\p{Extended_Pictographic}\u2190-\u21FF\u2300-\u23FF\u25A0-\u25FF\u2700-\u27BF\uFE0F\u200D]+\s*/u;  // emoji di awal teks dari server -> diganti ikon SVG
const ICON_X = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg>';
const ICON_TRASH = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M216,48H176V40a24,24,0,0,0-24-24H104A24,24,0,0,0,80,40v8H40a8,8,0,0,0,0,16h8V208a16,16,0,0,0,16,16H192a16,16,0,0,0,16-16V64h8a8,8,0,0,0,0-16ZM96,40a8,8,0,0,1,8-8h48a8,8,0,0,1,8,8v8H96Zm96,168H64V64H192ZM112,104v64a8,8,0,0,1-16,0V104a8,8,0,0,1,16,0Zm48,0v64a8,8,0,0,1-16,0V104a8,8,0,0,1,16,0Z"/></svg>';
const ICON_DOTS = '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M140,128a12,12,0,1,1-12-12A12,12,0,0,1,140,128Zm56-12a12,12,0,1,0,12,12A12,12,0,0,0,196,116ZM60,116a12,12,0,1,0,12,12A12,12,0,0,0,60,116Z"/></svg>';
const SESS_PAGE = 60;
let sessItems = [], sessLimit = SESS_PAGE, sessMore = false, sessLoading = false;  // sessLimit 0 = every conversation
async function loadSessions() {
  if (!sideOpen()) return false;
  const r = await post("sessions", { limit: sessLimit });
  if (!r || !Array.isArray(r.items)) return false;
  sessCurrent = r.current || ""; sessItems = r.items; sessMore = !!r.more;
  renderSessions();
  return true;
}
async function olderSessions(all) {  // the bottom of the list, or a title search that must cover every conversation
  if (sessLoading || !sessMore || !sideOpen()) return;
  const before = sessLimit, byKey = document.activeElement && document.activeElement.id === "sessolder", shown = sessItems.length;
  sessLoading = true; sessLimit = all ? 0 : sessLimit + SESS_PAGE;
  const ok = await loadSessions();
  sessLoading = false;
  if (!ok) { sessLimit = before; return; }  // the button stays for another try
  if (byKey) { const row = $("sessions").querySelectorAll(".sess .open")[shown]; if (row) row.focus({ preventScroll: true }); }
  watchOlder();
}
const olderSeen = new IntersectionObserver((es) => { if (es.some(e => e.isIntersecting)) olderSessions(); }, { root: $("sessions"), rootMargin: "200px" });
function watchOlder() {  // observing again also fires when the button is still in view after a page was added
  const b = $("sessolder");
  olderSeen.disconnect();
  if (b) olderSeen.observe(b);
}
function renderSessions() {
  const nav = $("sessions"), q = $("sesssearch").value.trim().toLowerCase();
  if (nav.querySelector(".rename")) return;  // sedang mengetik nama baru
  const at = nav.scrollTop, hadFocus = document.activeElement && document.activeElement.id === "sessolder";
  drawSessions(nav, q);
  nav.scrollTop = at;  // the list is drawn again after every turn: it stays where you scrolled to
  if (hadFocus && $("sessolder")) $("sessolder").focus({ preventScroll: true });
  if (q && sessMore) olderSessions(true);
  watchOlder();
}
function drawSessions(nav, q) {
  nav.textContent = "";
  const items = q ? sessItems.filter(it => it.title.toLowerCase().includes(q)) : sessItems;
  const hits = q && sessHitsFor.toLowerCase() === q ? sessHits : [];  // cocok di isi pesan (dicari server)
  if (!items.length && !hits.length) {
    nav.appendChild(mk("div", "sess-empty", q && sessMore ? t("Searching…", "Mencari…") : q ? t("No matching conversations.", "Tidak ada percakapan yang cocok.") : t("No conversations in this folder yet.", "Belum ada percakapan di folder ini.")));
    return;
  }
  const pins = q ? [] : items.filter(it => it.pinned);
  if (pins.length) { nav.appendChild(mk("div", "sess-group", t("Pinned", "Disematkan"))); pins.forEach(it => nav.appendChild(sessRow(it))); }
  let last = "";
  items.forEach(it => {
    if (!q && it.pinned) return;
    const g = q ? "" : sessGroup(it.ts);
    if (g && g !== last) { nav.appendChild(mk("div", "sess-group", g)); last = g; }
    nav.appendChild(sessRow(it));
  });
  if (sessMore && !q) {
    const b = mk("button", null, t("Show older conversations", "Tampilkan percakapan lama")); b.id = "sessolder"; b.type = "button";
    b.onclick = () => olderSessions();
    nav.appendChild(b);
  }
  if (hits.length) { nav.appendChild(mk("div", "sess-group", t("In messages", "Di isi pesan"))); hits.forEach(h => nav.appendChild(hitRow(h))); }
}
function sessGroup(ts) {  // Hari ini / Kemarin / 7 hari terakhir / Lebih lama
  if (!ts) return "";
  const d = new Date(), start = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() / 1000;
  if (ts >= start) return t("Today", "Hari ini");
  if (ts >= start - 86400) return t("Yesterday", "Kemarin");
  if (ts >= start - 6 * 86400) return t("Last 7 days", "7 hari terakhir");
  return t("Older", "Lebih lama");
}
const LOCALE = () => LANG === "id" ? "id-ID" : "en-GB";
function shortAgo(ts) {  // "now", "12m", "3h", yesterday "14:20", this week "Mon", then "12 Dec"
  if (!ts) return "";
  const s = Date.now() / 1000 - ts, d = new Date(ts * 1000), n = new Date();
  const today = new Date(n.getFullYear(), n.getMonth(), n.getDate()).getTime() / 1000;
  if (s < 60) return t("now", "baru");
  if (s < 3600) return Math.floor(s / 60) + t("m", " mnt");
  if (ts >= today) return Math.floor(s / 3600) + t("h", " jam");
  if (ts >= today - 86400) return d.toLocaleTimeString(LOCALE(), { hour: "2-digit", minute: "2-digit" });
  if (ts >= today - 6 * 86400) return d.toLocaleDateString(LOCALE(), { weekday: "short" });
  return d.toLocaleDateString(LOCALE(), d.getFullYear() === n.getFullYear() ? { day: "numeric", month: "short" } : { month: "short", year: "numeric" });
}
function iconBtn(svg, tip, fn, cls) {
  const b = mk("button", "iconbtn" + (cls ? " " + cls : "")); b.type = "button"; b.innerHTML = svg;
  b.title = tip; b.setAttribute("aria-label", tip);
  b.onclick = (e) => { e.stopPropagation(); fn(); };
  return b;
}
function sessRow(it) {
  const cur = it.id === sessCurrent;
  const row = mk("div", "sess" + (cur ? " on" : ""));
  const open = mk("button", "open"); open.type = "button";
  open.title = it.title + "\n" + it.when + (it.branch ? " · " + it.branch : "");
  const other = it.branch && chg.branch && it.branch !== chg.branch;
  const first = mk("span", "l"); first.append(mk("span", "t", it.title), mk("span", "w", shortAgo(it.ts) || it.when));
  open.appendChild(first);
  if (other) {  // a second line only for what is not true of every row (the open ones are listed above, under "Running")
    const more = mk("span", "w m");
    more.insertAdjacentHTML("beforeend", ICON_BRANCH); more.appendChild(document.createTextNode(it.branch));
    open.appendChild(more);
  }
  if (cur) open.setAttribute("aria-current", "true");
  open.onclick = () => { if (it.id !== sessCurrent) goConversation("/resume " + it.id, row); };
  const acts = mk("div", "acts");
  acts.appendChild(iconBtn(it.pinned ? ICON_STAR_ON : ICON_STAR, it.pinned ? t("Unpin", "Lepas sematan") : t("Pin to the top", "Sematkan di atas"),
    () => togglePin(it), it.pinned ? "pin on" : "pin"));
  acts.appendChild(iconBtn(ICON_EDIT, t("Rename", "Ganti nama"), () => startRename(row, it)));
  const del = iconBtn(ICON_TRASH, cur ? t("The open conversation can't be deleted", "Percakapan yang sedang dibuka tidak bisa dihapus") : t("Delete conversation", "Hapus percakapan"),
    () => deleteSession(it), "del");
  del.disabled = cur;
  acts.appendChild(del);
  const dots = iconBtn(ICON_DOTS, t("Pin, rename, or delete", "Sematkan, ganti nama, atau hapus"), () => {  // touch screens: there is no hover
    const on = !row.classList.contains("acting");
    document.querySelectorAll("#sessions .acting").forEach(x => x.classList.remove("acting"));
    row.classList.toggle("acting", on);
  }, "dots");
  row.append(open, acts, dots);
  return row;
}
function startRename(row, it) {
  const inp = mk("input", "rename"); inp.value = it.title; inp.maxLength = 100; inp.setAttribute("aria-label", t("Conversation name", "Nama percakapan"));
  row.querySelector(".open").hidden = true; row.querySelector(".acts").hidden = true; row.querySelector(".dots").hidden = true;
  row.prepend(inp); inp.focus(); inp.select();
  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const title = inp.value.trim();
    inp.remove();
    if (save && title && title !== it.title) {
      const r = await post("rename", { id: it.id, title });
      if (r.ok) { it.title = title; toast(t("Conversation renamed", "Nama percakapan diubah"), "ok"); } else toast(r.error || t("Could not rename", "Gagal mengganti nama"), "err");
    }
    renderSessions();
  };
  inp.onkeydown = (e) => {
    if (e.key === "Enter") { e.preventDefault(); finish(true); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
  };
  inp.onblur = () => finish(true);
}
async function deleteSession(it) {
  if (!confirm(t('Delete conversation "', 'Hapus percakapan "') + it.title
    + t('"?\n\nIt will be deleted permanently and can\'t be restored.', '"?\n\nPercakapan ini dihapus permanen dan tidak bisa dikembalikan.'))) return;
  const r = await post("delete", { id: it.id });
  if (r.ok) { draftWrite(it.id, ""); sessItems = sessItems.filter(x => x.id !== it.id); renderSessions(); toast(t("Conversation deleted", "Percakapan dihapus"), "ok"); }
  else toast(r.error || t("Could not delete", "Gagal menghapus"), "err");
}
function refreshSessions() { clearTimeout(sessTimer); sessTimer = setTimeout(loadSessions, 300); }
let switchTimer = null;
function switching(on) {  // umpan balik langsung saat pindah / mulai percakapan, sampai lembar barunya datang
  chat.classList.toggle("switching", on);
  clearTimeout(switchTimer);
  if (on) switchTimer = setTimeout(() => chat.classList.remove("switching"), 8000);
}
function chooseDialog(title, body, options) {  // [{value, label, note}] -> Promise<value | null> (Esc / Batal = null)
  const dlg = $("choice"), opts = $("choiceopts");
  $("choicetitle").textContent = title; $("choicebody").textContent = body || ""; $("choicebody").hidden = !body;
  opts.textContent = "";
  options.forEach(o => {
    const b = mk("button", o.primary ? "primary" : null); b.type = "submit"; b.value = o.value;
    b.appendChild(mk("span", null, o.label)); if (o.note) b.appendChild(mk("small", null, o.note));
    opts.appendChild(b);
  });
  return new Promise(resolve => {
    dlg.returnValue = "";
    dlg.onclose = () => { resolve(dlg.returnValue && dlg.returnValue !== "cancel" ? dlg.returnValue : null); };
    dlg.showModal();
  });
}
async function spawnConversation(resume) {
  let where = "same";
  if (!resume && st.isGit) {
    where = await chooseDialog(t("New conversation while Claude is working", "Percakapan baru selagi Claude bekerja"),
      t("The running conversation keeps going. If both will change files, a separate worktree prevents conflicts.",
        "Percakapan yang sedang berjalan tidak dihentikan. Kalau keduanya akan mengubah file, worktree terpisah mencegah bentrok."),
      [{ value: "same", label: t("In the same folder", "Di folder yang sama"), primary: true,
         note: t("Quick; good for questions or tasks that don't touch the same files", "Cepat; cocok untuk bertanya atau tugas yang tidak mengubah file yang sama") },
       { value: "worktree", label: t("In a separate worktree", "Di worktree terpisah"),
         note: t("Its own folder & branch (ccm/paralel-…); merge it later with /pr or git merge", "Folder & branch sendiri (ccm/paralel-…); gabungkan nanti lewat /pr atau git merge") },
       { value: "cancel", label: t("Cancel", "Batal") }]);
    if (!where) return;
  }
  if (where === "worktree") toast(t("Creating a worktree…", "Membuat worktree…"), "info");
  const want = resume ? { resume } : where === "worktree" ? { worktree: true } : {};
  let r = await post("spawn", want);
  if (r.confirm_setup) {  // setup commands come from a file in the repository: nothing runs before you say so
    const order = ["skip", "once", "trust"], opts = (r.options || []).slice().sort((a, b) => order.indexOf(a.value) - order.indexOf(b.value));
    const pick = await chooseDialog(t("Run the project's setup commands?", "Jalankan command setup proyek?"),
      r.question + "\n\n" + (r.commands || []).map(c => c.name + ": " + c.command).join("\n"), opts.concat([{ value: "cancel", label: t("Cancel", "Batal") }]));
    if (!pick) return;
    r = await post("spawn", Object.assign({ setup: pick }, want));
  }
  if (r.ok) {
    switchSlot(r.slot);
    toast(r.worktree ? t("New conversation in worktree ", "Percakapan baru di worktree ") + r.worktree + " (branch " + r.branch + ")"
      : resume ? t("Conversation opened alongside; the other one keeps running", "Percakapan dibuka berdampingan; yang tadi tetap berjalan")
      : t("New conversation opened; the other one keeps running", "Percakapan baru dibuka; yang tadi tetap berjalan"), "ok");
  } else toast(r.error || t("Couldn't open a new conversation", "Tidak bisa membuka percakapan baru"), "err");
}
function goConversation(cmd, item) {
  const resume = cmd.startsWith("/resume ") ? cmd.slice(8).trim() : "";
  const there = resume && st.slots.find(x => x.session === resume && x.id !== st.slot);  // (this one's entry can be a second old)
  if (there) { switchSlot(there.id); if (!sideWide()) setSide(false, false); return; }  // sudah terbuka di percakapan lain
  // An open question counts too: its card can be on the page before the next status says that Claude is busy.
  if (st.busy || st.asking || asks.size || st.tasks.length) {  // Claude sedang bekerja: buka percakapan paralel, jangan hentikan
    if (!sideWide()) setSide(false, false);
    spawnConversation(resume);
    return;
  }
  if (!guard(cmd.split(" ")[0])) return;
  if (item) { document.querySelectorAll("#sessions .sess.on").forEach(b => b.classList.remove("on")); item.classList.add("on"); }
  if (!st.busy) switching(true);  // saat Claude bekerja perintahnya antre, jadi layar belum berganti
  sendCmd(cmd).then(r => { if (refusal(r)) { switching(false); loadSessions(); } });  // tidak terkirim: layar tidak dibiarkan meredup
  if (!sideWide()) setSide(false, false);
}
function banner(text, kind, action) {  // action: [label, function] adds a button behind the text
  const b = $("banner");
  b.hidden = !text; b.textContent = text || ""; b.className = "banner" + (kind ? " " + kind : "");
  if (text && action) {
    const go = mk("button", "", action[0]); go.type = "button";
    go.onclick = () => { go.disabled = true; action[1](); };
    b.appendChild(go);
  }
}
function title() {
  const pre = asks.size ? ([...asks.values()].some(a => a.ev.kind === "questions") ? "❓ " : "🔐 ") : st.busy ? "⏳ " : "";
  document.title = pre + (st.name ? st.name + " · " : "") + "CodeBoy";
}

