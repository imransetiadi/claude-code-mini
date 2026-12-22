
# ---------- GUI: diagrams, formulas, HTML previews, Markdown and PDF files (ideas from jcode) ----------
# The main page keeps its strict policy (scripts only with the page's nonce). Anything that runs code of its own (a
# Mermaid diagram, an HTML preview) is served from /preview/<id> with a sandbox policy: an opaque origin with no access
# to the page, the token, the API or the network (only the Mermaid script, from this app, under the same random id). KaTeX
# for formulas is loaded into the page itself, also from this app. Neither needs the internet (03_page_libs.py).
PREVIEW_MAX, PREVIEW_BYTES_MAX = 80, 96 * 1024 * 1024  # previews kept in memory: how many, and how large together
PREVIEW_CODE_MAX = 262_144  # bytes of HTML / Mermaid code per preview (the limit jcode uses for inline HTML)
PDF_MAX = 30 * 1024 * 1024
PREVIEWS: dict[str, tuple[str, bytes, bool]] = {}  # id -> (kind, content, dark)


def preview_put(kind: str, data: bytes, dark: bool = True) -> str:
    pid = secrets.token_urlsafe(24)  # unguessable: the URL itself is the permission (no token in the frame)
    PREVIEWS[pid] = (kind, data, dark)
    while len(PREVIEWS) > 1 and (len(PREVIEWS) > PREVIEW_MAX or sum(len(p[1]) for p in PREVIEWS.values()) > PREVIEW_BYTES_MAX):
        PREVIEWS.pop(next(iter(PREVIEWS)))
    return pid


SIZE_SCRIPT = ("<script>(function(){var s=function(){parent.postMessage({ccmPreview:1,h:Math.ceil("
               "document.documentElement.getBoundingClientRect().height)},'*')};addEventListener('load',s);"
               "if(window.ResizeObserver)new ResizeObserver(s).observe(document.documentElement);setTimeout(s,50)})()</script>")


def preview_response(pid: str, name: str = "", host: str = "") -> tuple[bytes, str, dict[str, str]] | None:
    """(body, media type, headers) of /preview/<id>, or None when it doesn't exist (any more). A diagram's page gets its
    script from /preview/<id>/mermaid.min.js; host: this server's name, as the browser wrote it."""
    item = PREVIEWS.get(pid)
    if item is None:
        return None
    kind, data, dark = item
    base = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin"}
    if kind == "pdf":
        return data, "application/pdf", {**base, "Content-Disposition": "inline",
                                         "Content-Security-Policy": "frame-ancestors 'self'"}  # more would break the browser's PDF viewer
    sandbox = ("sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; "
               "font-src data:; media-src data: blob:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'; ")
    if kind == "mermaid" and name:
        script = page_lib(MERMAID, name)
        return None if script is None else (script, "text/javascript", {**base, "Cross-Origin-Resource-Policy": "cross-origin"})  # the frame has no origin
    if kind == "mermaid":
        code = htmllib.escape(data.decode("utf-8", "replace"))
        theme = "dark" if dark else "default"
        fail = json.dumps(T("The diagram renderer isn't on this computer yet, and it couldn't be downloaded (are you offline?). "
                            "The code is shown instead.",
                            "Penggambar diagram belum ada di komputer ini dan tidak bisa diunduh (sedang offline?). "
                            "Kodenya ditampilkan."))
        page = (f"<!doctype html><html><head><meta charset='utf-8'>"
                f"<meta name='color-scheme' content='{'dark' if dark else 'light'}'><style>html{{background:transparent}}body{{margin:8px;background:transparent;"
                f"color:{'#e8eaf0' if dark else '#1a1a1a'};font:13px system-ui,sans-serif}}pre{{margin:0;white-space:pre-wrap;"
                f"font:12px ui-monospace,monospace}}.err{{color:#e5484d;margin-bottom:6px}}svg{{max-width:100%;height:auto}}"
                f"</style><script src='/preview/{pid}/mermaid.min.js'></script></head>"
                f"<body><pre class='mermaid' id='m'>{code}</pre><script>(async function(){{var m=document.getElementById('m');"
                f"function bad(t){{var p=document.createElement('div');p.className='err';p.textContent=t;"
                f"m.classList.remove('mermaid');document.body.insertBefore(p,m)}}"
                f"if(typeof mermaid==='undefined'){{bad({fail});return}}"
                f"try{{mermaid.initialize({{startOnLoad:false,securityLevel:'strict',theme:'{theme}'}});"
                f"await mermaid.run({{nodes:[m]}})}}catch(e){{bad('Mermaid: '+(e&&e.message||e))}}}})()</script>"
                f"{SIZE_SCRIPT}</body></html>")
        csp = sandbox + f"script-src 'unsafe-inline' 'self' http://{host}/preview/{pid}/mermaid.min.js"  # 'self' alone: not in every browser
        return page.encode("utf-8"), "text/html", {**base, "Content-Security-Policy": csp}
    # kind == "html": the code as its own page, no network at all
    body = data.decode("utf-8", "replace")
    if not re.match(r"\s*<!doctype", body, re.I):  # standards mode, so the page is as tall as its content
        body = "<!doctype html>" + body
    body += SIZE_SCRIPT
    return body.encode("utf-8"), "text/html", {**base, "Content-Security-Policy": sandbox + "script-src 'unsafe-inline'"}


def preview_api(body: dict[str, Any]) -> dict[str, Any]:
    kind, code = str(body.get("kind") or ""), str(body.get("code") or "")
    if kind not in ("mermaid", "html"):
        return {"ok": False, "error": "unknown preview"}
    data = code.encode("utf-8")
    if not code.strip() or len(data) > PREVIEW_CODE_MAX:
        return {"ok": False, "error": T("Too large to preview.", "Terlalu besar untuk ditampilkan.")}
    return {"ok": True, "url": "/preview/" + preview_put(kind, data, bool(body.get("dark", True)))}


def pdf_view(path: Path, rel: str, size: int) -> dict[str, Any]:
    if size > PDF_MAX:
        return {"ok": False, "error": T("This PDF is too large to show here (max 30 MB).",
                                        "PDF ini terlalu besar untuk ditampilkan di sini (maks 30 MB).")}
    try:
        data = path.read_bytes()
    except OSError as e:
        return {"ok": False, "error": T(f"Can't read the file: {e}", f"File tidak bisa dibaca: {e}")}
    # nama file di ujung URL: judul di penampil PDF dan nama saat diunduh, bukan id acak
    return {"ok": True, "path": rel, "pdf": f"/preview/{preview_put('pdf', data)}/{urllib.parse.quote(path.name)}", "size": size}


# ---------- formulas: $…$, $$…$$, \(…\), \[…\] become elements the page renders with KaTeX ----------
_CODE_SPANS = re.compile(r"(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*`)")
_MATH = re.compile(r"\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([^\n]+?)\\\)"
                   r"|(?<![\\$\w])\$(?=\S)([^$\n]*?[^\s$])\$(?![\w$])")
_TEXISH = re.compile(r"[\\^_{}=]|[a-zA-Z]")


def math_protect(text: str) -> tuple[str, list[tuple[str, bool]], str]:
    """Take the formulas out of Markdown (so * and _ in them aren't read as emphasis), leaving placeholders. Code
    blocks and inline code are left alone; "$5 and $10" is not a formula."""
    found: list[tuple[str, bool]] = []
    tag = "ccmmath" + secrets.token_hex(4)

    def repl(m: re.Match) -> str:
        disp = m.group(1) or m.group(2)
        tex = disp if disp is not None else (m.group(3) or m.group(4) or "")
        if disp is None and m.group(4) is not None and (not _TEXISH.search(tex) or re.fullmatch(r"[\d.,\s]+", tex)):
            return m.group(0)
        found.append((tex.strip(), disp is not None))
        return f"{tag}x{len(found) - 1}x"

    parts = _CODE_SPANS.split(text)
    out = "".join(p if i % 2 else _MATH.sub(repl, p) for i, p in enumerate(parts))
    return (out, found, tag) if found else (text, [], tag)


def math_restore(html: str, found: list[tuple[str, bool]], tag: str) -> str:
    def el(i: int) -> str:
        tex, disp = found[i]
        cls = "math math-d" if disp else "math"
        return f'<{"div" if disp else "span"} class="{cls}">{htmllib.escape(tex)}</{"div" if disp else "span"}>'
    html = re.sub(rf"<p>{tag}x(\d+)x</p>", lambda m: el(int(m.group(1))) if found[int(m.group(1))][1] else m.group(0), html)
    return re.sub(rf"{tag}x(\d+)x", lambda m: el(int(m.group(1))), html)
