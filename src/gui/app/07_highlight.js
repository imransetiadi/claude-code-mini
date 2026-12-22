// ---------- colours in code: answers, diffs, the file viewer (our own small tokenizer: nothing to download) ----------
// A token is [class, text]: xc comment, xs string, xn number, xk keyword, xf function, xt type or tag, xa attribute or key.
const WORDS = (s) => new Set(s.split(" "));
const KW_C = "if else for while do switch case default break continue return new delete try catch finally throw this super null true false void static const class extends import export in of instanceof typeof yield async await";
const HL = {
  js: { kw: WORDS(KW_C + " let var function from as get set undefined NaN interface type enum implements private public protected readonly declare namespace abstract keyof satisfies"), line: "//", block: 1, tick: 1 },
  c: { kw: WORDS(KW_C + " int long short char float double bool boolean byte unsigned signed struct enum union typedef sizeof auto namespace using template virtual override final public private protected package interface implements throws abstract extern volatile inline string var val fun when is object data companion internal func guard let where protocol extension init self Self nil struct defer go chan map range select fallthrough type fn mut pub impl trait mod use crate ref match move dyn unsafe loop"), line: "//", block: 1 },
  php: { kw: WORDS(KW_C + " echo function use namespace public private protected foreach as array fn match isset unset empty require include require_once include_once abstract interface trait implements"), line: "//", block: 1, dollar: 1 },
  py: { kw: WORDS("and as assert async await break class continue def del elif else except finally for from global if import in is lambda None nonlocal not or pass raise return True False try while with yield match case self cls"), line: "#", triple: 1, deco: 1 },
  rb: { kw: WORDS("alias and begin break case class def defined? do else elsif end ensure false for if in module next nil not or redo rescue retry return self super then true undef unless until when while yield require require_relative attr_accessor attr_reader puts"), line: "#" },
  sh: { kw: WORDS("if then else elif fi for while until do done case esac in function return exit export local set unset source alias echo cd read shift trap eval exec sudo param foreach begin process end"), line: "#", dollar: 1, words: 1 },
  sql: { kw: WORDS("select from where and or not null is in as on join left right inner outer full cross group by order having limit offset insert into values update set delete create table view index drop alter add column primary key foreign references unique default check constraint distinct union all case when then else end exists between like asc desc begin commit rollback with returning true false integer text varchar boolean timestamp date numeric serial"), line: "--", block: 1, nocase: 1 },
  conf: { kw: WORDS("true false null yes no on off"), line: "#", key: 1 },
  json: { kw: WORDS("true false null"), line: "//", key: 1 },
  css: { kw: WORDS("!important"), block: 1, css: 1 },
  html: { markup: 1 },
};
const HL_NAMES = {
  js: "js javascript jsx mjs cjs ts typescript tsx", c: "c h cc cpp hpp cxx cs csharp java kt kotlin go golang rs rust swift scala dart proto gradle",
  php: "php", py: "py python pyi py3", rb: "rb ruby", sh: "sh bash shell zsh console ps1 powershell dockerfile makefile bat", sql: "sql",
  conf: "yaml yml toml ini cfg conf env properties tf hcl", json: "json jsonc json5", css: "css scss less sass", html: "html htm xml svg vue svelte",
};
const HL_BY_NAME = {};
Object.keys(HL_NAMES).forEach(k => HL_NAMES[k].split(" ").forEach(n => { HL_BY_NAME[n] = k; }));
function hlLang(name) {  // "src/app.py", "python", ".tsx", "Dockerfile" -> a key of HL, "" = no colours
  const s = String(name || "").toLowerCase().split(/[\\/]/).pop();
  return HL_BY_NAME[s] || HL_BY_NAME[s.includes(".") ? s.split(".").pop() : ""] || "";
}
const HL_MAX = 200000;  // characters: a longer text is shown without colours
function hlTokens(code, lang) {  // -> one list of tokens per line
  const L = HL[lang], out = [[]];
  const put = (cls, text) => text.split("\n").forEach((part, i) => { if (i) out.push([]); if (part) out[out.length - 1].push([cls, part]); });
  if (!L || code.length > HL_MAX) { put("", code); return out; }
  if (L.markup) { hlMarkup(code, put); return out; }
  const str = (L.triple ? '"""[\\s\\S]*?(?:"""|$)|\'\'\'[\\s\\S]*?(?:\'\'\'|$)|' : "") + (L.tick ? "`(?:\\\\[\\s\\S]|[^`\\\\])*(?:`|$)|" : "")
    + '"(?:\\\\.|[^"\\\\\\n])*(?:"|$|(?=\\n))' + (L.nocase || lang !== "conf" ? "|'(?:\\\\.|[^'\\\\\\n])*(?:'|$|(?=\\n))" : "|'[^'\\n]*'");
  const comment = [L.line === "#" ? "(?<![\\w$&])#[^\\n]*" : L.line ? (L.line === "//" ? "(?<!:)\\/\\/" : "--") + "[^\\n]*" : "", L.block ? "\\/\\*[\\s\\S]*?(?:\\*\\/|$)" : ""].filter(Boolean).join("|") || "(?!)";
  const re = new RegExp("(" + comment + ")|(" + str + ")|(" + (L.deco ? "@[\\w.]+|" : "") + (L.dollar ? "\\$\\{?\\w+\\}?|" : "") + (L.css ? "[.#@&]?-{0,2}[a-zA-Z_][\\w-]*(?=\\s*[:({])|--[\\w-]+|#[0-9a-fA-F]{3,8}\\b|" : "") + "(?!)" + ")"
    + "|(\\b\\d[\\w.]*%?)|([A-Za-z_][\\w]*[?!]?)", "g");
  let at = 0, m;
  while ((m = re.exec(code))) {
    if (m.index > at) put("", code.slice(at, m.index));
    const w = m[0]; at = re.lastIndex;
    if (!w) { re.lastIndex++; continue; }
    const next = code.slice(at, at + 24);
    if (m[1]) put("xc", w);
    else if (m[2]) put(L.key && /^\s*:/.test(next) ? "xa" : "xs", w);
    else if (m[3]) put(L.css && w[0] === "#" ? "xn" : L.deco && w[0] === "@" ? "xf" : "xa", w);
    else if (m[4]) put("xn", w);
    else {
      const bare = w.replace(/[?!]$/, ""), low = L.nocase ? bare.toLowerCase() : bare;
      if (L.kw && L.kw.has(low) && code[m.index - 1] !== "." && !(L.key && /^\s*[:=]/.test(next))) put("xk", w);
      else if (L.key && /^[\w.-]*\s*[:=]/.test(next) && /(?:^|\n)[\s\-"]*$/.test(code.slice(Math.max(0, m.index - 60), m.index))) put("xa", w);
      else if (/^\(/.test(next)) put("xf", w);
      else if (/^[A-Z]/.test(w) && /[a-z]/.test(w) && lang !== "sh" && lang !== "sql") put("xt", w);
      else put("", w);
    }
  }
  if (at < code.length) put("", code.slice(at));
  return out;
}
function hlMarkup(code, put) {  // HTML, XML, Vue: tags, attributes, strings, comments
  const re = /(<!--[\s\S]*?(?:-->|$))|(<\/?)([\w:-]+)((?:"[^"]*"|'[^']*'|[^>"'])*)(\/?>|$)/g;
  let at = 0, m;
  while ((m = re.exec(code))) {
    if (m.index > at) put("", code.slice(at, m.index));
    at = re.lastIndex;
    if (!m[0]) { re.lastIndex++; continue; }
    if (m[1]) { put("xc", m[1]); continue; }
    put("", m[2]); put("xt", m[3]);
    let a = 0, x;
    const attr = /("[^"]*"|'[^']*')|([\w:@.-]+)/g;
    while ((x = attr.exec(m[4]))) { if (x.index > a) put("", m[4].slice(a, x.index)); put(x[1] ? "xs" : "xa", x[0]); a = attr.lastIndex; }
    put("", m[4].slice(a) + m[5]);
  }
  if (at < code.length) put("", code.slice(at));
}
function hlFill(el, tokens, marks) {  // draw one line; marks = [[from, to], …] characters that changed
  el.textContent = "";
  let pos = 0;
  tokens.forEach(([cls, text]) => {
    let a = 0;
    const cut = (to, on) => {
      if (to <= a) return;
      const part = text.slice(a, to); a = to;
      if (!cls && !on) { el.appendChild(document.createTextNode(part)); return; }
      el.appendChild(mk("span", (cls + (on ? " ch" : "")).trim(), part));
    };
    (marks || []).forEach(([from, to]) => { cut(Math.min(text.length, Math.max(a, from - pos)), false); cut(Math.min(text.length, to - pos), true); });
    cut(text.length, false);
    pos += text.length;
  });
}
function wordDiff(a, b) {  // two versions of a line -> the changed characters of each, or null when they have little in common
  const split = (s) => s.match(/\w+|\s+|[^\w\s]/g) || [];
  const x = split(a), y = split(b);
  if (x.length * y.length > 40000 || !x.length || !y.length) return null;
  const n = x.length, k = y.length, best = Array.from({ length: n + 1 }, () => new Uint16Array(k + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = k - 1; j >= 0; j--) best[i][j] = x[i] === y[j] ? best[i + 1][j + 1] + 1 : Math.max(best[i + 1][j], best[i][j + 1]);
  const ma = [], mb = [];
  let i = 0, j = 0, pa = 0, pb = 0, kept = 0;
  const mark = (list, from, len) => { const l = list[list.length - 1]; if (l && l[1] === from) l[1] += len; else list.push([from, from + len]); };
  while (i < n || j < k) {
    if (i < n && j < k && x[i] === y[j]) { if (x[i].trim()) kept += x[i].length; pa += x[i++].length; pb += y[j++].length; }
    else if (j >= k || (i < n && best[i + 1][j] >= best[i][j + 1])) { mark(ma, pa, x[i].length); pa += x[i++].length; }
    else { mark(mb, pb, y[j].length); pb += y[j++].length; }
  }
  const size = (s) => s.replace(/\s/g, "").length;
  return kept >= Math.max(size(a), size(b)) * 0.4 ? [ma, mb] : null;
}
// Rows of a diff or a file: [{sign: " " | "+" | "-", text, el}]. The old and the new side are read separately, so a comment
// or a string over several lines gets its colours; lines changed in place get their changed words marked.
function paintRows(rows, lang) {
  const sides = { new: rows.filter(r => r.sign !== "-"), old: rows.some(r => r.sign === "-") ? rows.filter(r => r.sign !== "+") : [] };
  const tok = new Map();
  [["old", "-"], ["new", ""]].forEach(([side, only]) => {
    const list = sides[side];
    if (!list.length) return;
    const lines = hlTokens(list.map(r => r.text).join("\n"), lang);
    list.forEach((r, i) => { if (!only || r.sign === only) tok.set(r, lines[i] || []); });
  });
  const marks = new Map();
  for (let i = 0; i < rows.length;) {
    if (rows[i].sign !== "-") { i++; continue; }
    let d = i; while (d < rows.length && rows[d].sign === "-") d++;
    let e = d; while (e < rows.length && rows[e].sign === "+") e++;
    for (let k = 0; k < Math.min(d - i, e - d); k++) {
      const w = wordDiff(rows[i + k].text, rows[d + k].text);
      if (w) { marks.set(rows[i + k], w[0]); marks.set(rows[d + k], w[1]); }
    }
    i = Math.max(e, i + 1);
  }
  rows.forEach(r => { if (r.text) hlFill(r.el, tok.get(r) || [["", r.text]], marks.get(r)); });
}
function hlBlock(pre) {  // a code block in an answer; a diff gets its added and removed lines coloured
  const code = pre.querySelector("code") || pre, name = (String(code.className).match(/language-([\w+#-]+)/) || [])[1] || "";
  const text = code.textContent, body = text.replace(/\n$/, "");
  if (!body || code.children.length || text.length > HL_MAX) return;
  if (name === "diff" || name === "patch") {
    code.textContent = "";
    body.split("\n").forEach(l => code.appendChild(mk("span", "dline" + (/^\+(?!\+\+)/.test(l) ? " a" : /^-(?!--)/.test(l) ? " r" : /^@@/.test(l) ? " h" : ""), l + "\n")));
    return;
  }
  const lang = hlLang(name);
  if (!lang) return;
  code.textContent = "";
  hlTokens(body, lang).forEach((line, i) => {
    if (i) code.appendChild(document.createTextNode("\n"));
    line.forEach(([cls, part]) => code.appendChild(cls ? mk("span", cls, part) : document.createTextNode(part)));
  });
}
