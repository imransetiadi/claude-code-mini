// The page's script (the parts in src/gui/app/, joined), the desktop app and the browser tests. Only rules that find mistakes, no style rules.
//   python tools/lint_js.py
const on = (...names) => Object.fromEntries(names.map((n) => [n, "error"]));
const readonly = (...names) => Object.fromEntries(names.map((n) => [n, "readonly"]));

const rules = {
  ...on("no-undef", "no-redeclare", "no-dupe-keys", "no-dupe-args", "no-dupe-else-if", "no-duplicate-case", "no-unreachable",
    "no-const-assign", "no-func-assign", "no-import-assign", "no-class-assign", "no-ex-assign", "no-global-assign",
    "no-self-assign", "no-self-compare", "no-unsafe-negation", "no-unsafe-finally", "no-unsafe-optional-chaining",
    "no-cond-assign", "no-constant-binary-expression", "no-sparse-arrays", "no-invalid-regexp", "no-empty-character-class",
    "no-loss-of-precision", "no-useless-backreference", "no-async-promise-executor", "no-setter-return", "getter-return",
    "no-this-before-super", "no-unused-labels", "no-shadow-restricted-names", "no-with", "no-eval", "no-implied-eval",
    "no-delete-var", "use-isnan", "valid-typeof", "require-yield", "no-fallthrough", "no-template-curly-in-string"),
  "no-unused-vars": ["error", { args: "none", caughtErrors: "none" }],
};

export default [
  {
    files: ["src/gui/app/joined.js"],
    languageOptions: {
      ecmaVersion: 2022, sourceType: "script",
      globals: readonly("window", "document", "navigator", "location", "localStorage", "sessionStorage", "console", "fetch", "EventSource", "URL",
        "Blob", "FileReader", "Notification", "AudioContext", "SpeechSynthesisUtterance", "speechSynthesis", "getComputedStyle",
        "requestAnimationFrame", "setTimeout", "clearTimeout", "setInterval", "clearInterval", "confirm", "alert", "Event",
        "ResizeObserver", "IntersectionObserver", "MutationObserver", "CSS", "File", "Node", "history", "performance", "addEventListener", "innerWidth", "__CCM_TOKEN__"),
    },
    rules,
  },
  {
    files: ["tests/*.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "commonjs", globals: readonly("require", "process", "console", "document", "window", "URL", "Event", "fetch",
      "setTimeout", "setInterval", "clearInterval", "getComputedStyle", "innerHeight", "global", "location", "__dirname", "Buffer") },
    rules,
  },
  {
    files: ["desktop/*.js", "desktop/lib/*.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "commonjs", globals: readonly("require", "module", "process", "console", "__dirname", "location", "fetch", "URL",
      "Buffer", "AbortController", "AbortSignal", "setTimeout", "clearTimeout", "setInterval", "clearInterval") },
    rules,
  },
  {
    files: ["desktop/start/*.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "script", globals: readonly("window", "document", "location") },
    rules,
  },
];
