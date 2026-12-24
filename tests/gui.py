"""Tes GUI claude-code-mini (--gui): server web lokalnya diuji lewat HTTP + Server-Sent Events, dengan mesin Claude
Code asli dan API tiruan (fakeapi.py). Tanpa browser dan tanpa API key; tampilannya sendiri dicek manual.

    python tests/gui.py      (jalankan setelah `claude-code-mini.py --setup`; butuh pyte + ptyprocess/pywinpty)
Env sama dengan tests/e2e.py (CCMINI_APP, CCMINI_OUT).
"""
import base64
import contextlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import e2e  # noqa: E402
from e2e import APP, APP_HOME, OUT, PY, REPO, check, env, make_repo, start_fake  # noqa: E402
from fakejev import start_jev  # noqa: E402
from term import Term  # noqa: E402

URL_RE = re.compile(r"http://127\.0\.0\.1:(\d+)/\?t=([\w-]+)")


def save_conversation(turns, when):
    """A conversation of REPO as Claude Code saves it: turns = [[(role, content), ...], ...], last changed at `when`.
    Returns its id."""
    folder = APP_HOME / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(REPO.resolve()))
    folder.mkdir(parents=True, exist_ok=True)
    sid, parent, lines = str(uuid.uuid4()), None, []
    base = {"isSidechain": False, "userType": "external", "cwd": str(REPO.resolve()), "sessionId": sid, "version": "2.0.0",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(when))}
    for role, content in (m for turn in turns for m in turn):
        me, message = str(uuid.uuid4()), {"role": role, "content": content}
        if role == "assistant":
            message.update(id="msg_" + me[:12], type="message", model="claude-haiku-5-5", stop_sequence=None,
                           stop_reason="tool_use" if content[0]["type"] == "tool_use" else "end_turn", usage={"input_tokens": 1, "output_tokens": 1})
        lines.append(json.dumps({**base, "parentUuid": parent, "type": role, "uuid": me, "message": message}) + "\n")
        parent = me
    file = folder / f"{sid}.jsonl"
    file.write_text("".join(lines), encoding="utf-8")
    os.utime(file, (when, when))
    return sid


def long_turns(questions):
    """Questions with steps and an answer: "Long question 001", its command prints "Long output 001 line 1"..., "Long answer 001"."""
    out = []
    for i in range(1, questions + 1):
        n, read, run = f"{i:03d}", f"toolu_r{i}", f"toolu_b{i}"
        out.append([
            ("user", f"Long question {n}: " + "what does this part do? " * (i % 9)),
            ("assistant", [{"type": "tool_use", "id": read, "name": "Read", "input": {"file_path": str(REPO / "halo.py")}}]),
            ("user", [{"type": "tool_result", "tool_use_id": read, "content": "     1\tprint('halo')\n"}]),
            ("assistant", [{"type": "tool_use", "id": run, "name": "Bash", "input": {"command": f"python3 step{n}.py", "description": f"Run step {n}"}}]),
            ("user", [{"type": "tool_result", "tool_use_id": run, "content": "".join(f"Long output {n} line {k}\n" for k in range(1, 40))}]),
            ("assistant", [{"type": "text", "text": f"Long answer {n}. " + "It adds the numbers up. " * (i % 13) + f"\n\n```python\nstep = {i}\n```\n"}])])
    return out


class Gui:
    """claude-code-mini --gui sebagai proses anak + klien SSE yang mencatat semua event."""

    def __init__(self, *args, app=None, environ=None, repo=True, **extra_env):  # app, environ: another installation (tests/install.py)
        self.proc = subprocess.Popen((app or APP) + ([str(REPO)] if repo else []) + ["--model", "haiku", "--gui", "--no-browser", "--port", "0", *args],
                                     env=environ or env(CCMINI_LIMIT_WAIT="4", CCMINI_ON_LIMIT=None, **extra_env), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.out: list[str] = []
        self.events: list[dict] = []
        threading.Thread(target=self._pump, daemon=True).start()
        end = time.time() + 60
        m = None
        while time.time() < end and not m:
            m = URL_RE.search("".join(self.out))
            time.sleep(0.1)
        if not m:
            raise RuntimeError("GUI tidak memberi URL:\n" + "".join(self.out)[-1500:])
        self.port, self.token = int(m.group(1)), m.group(2)
        self.listen()

    def listen(self):
        threading.Thread(target=self._sse, daemon=True).start()
        self.wait(lambda e: e["type"] == "status", 30)

    def _pump(self):
        for raw in iter(self.proc.stdout.readline, b""):
            self.out.append(raw.decode("utf-8", "replace"))

    def _sse(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=600)
        conn.request("GET", "/events?t=" + self.token)
        resp = conn.getresponse()
        buf = b""
        while True:
            try:
                chunk = resp.read1(65536)
            except (http.client.HTTPException, OSError):  # server ditutup
                break
            if not chunk:
                break
            buf += chunk
            while b"\n\n" in buf:
                block, buf = buf.split(b"\n\n", 1)
                for line in block.decode("utf-8", "replace").splitlines():
                    if line.startswith("data: "):
                        self.events.append(json.loads(line[6:]))

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        conn.request(method, path, body=body, headers=headers or {})
        r = conn.getresponse()
        data = r.read().decode("utf-8", "replace")
        conn.close()
        return r.status, data

    def api(self, action, body=None):
        status, data = self.request("POST", "/api/" + action, json.dumps(body or {}),
                                    {"Content-Type": "application/json", "X-CCMini-Token": self.token})
        return json.loads(data) if status == 200 else {"status": status}

    def replay(self, seconds=2.0, slot=""):
        """Event yang diterima tab yang baru dibuka / di-reload (koneksi SSE kedua, dibaca sebentar). slot: percakapan
        paralel lain (bawaan: percakapan pertama)."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=seconds)
        conn.request("GET", "/events?t=" + self.token + (f"&s={slot}" if slot else ""))
        resp, buf, end = conn.getresponse(), b"", time.time() + seconds
        with contextlib.suppress(OSError, http.client.HTTPException):
            while time.time() < end:
                chunk = resp.read1(65536)
                if not chunk:
                    break
                buf += chunk
        conn.close()
        blocks = buf.decode("utf-8", "replace").split("\n\n")[:-1]  # blok terakhir mungkin terpotong
        return [json.loads(line[6:]) for b in blocks for line in b.splitlines() if line.startswith("data: ")]

    def mark(self):
        return len(self.events)

    def wait(self, pred, timeout=60, after=0):
        end = time.time() + timeout
        while time.time() < end:
            for ev in self.events[after:]:
                if pred(ev):
                    return ev
            if self.proc.poll() is not None and not any(pred(ev) for ev in self.events[after:]):
                break
            time.sleep(0.1)
        raise TimeoutError("event tidak muncul; event terakhir: "
                           + json.dumps(self.events[-6:], ensure_ascii=False)[-1500:])

    def logs(self, after=0):
        return "".join(e.get("html", "") for e in self.events[after:] if e["type"] == "log")

    def turn_done(self, after, timeout=90):
        words = ("Selesai", "Dihentikan", "Berhenti", "✓ Done", "Interrupted", "✗ Stopped")  # both languages
        return self.wait(lambda e: e["type"] == "log" and any(w in e["html"] for w in words), timeout, after)


def is_type(etype, **match):
    def pred(ev):
        return ev["type"] == etype and all(v in str(ev.get(k, "")) for k, v in match.items())
    return pred


def test_security(g):
    status, _ = g.request("GET", "/")
    check("G1a halaman tanpa token -> 403", status == 403, str(status))
    status, body = g.request("GET", "/?t=" + g.token)
    check("G1b halaman dengan token -> 200", status == 200 and "claude-code-mini" in body, str(status))
    status, _ = g.request("GET", "/?t=" + g.token, headers={"Host": "evil.example:%d" % g.port})
    check("G1c Host bukan loopback (DNS rebinding) -> 403", status == 403, str(status))
    status, _ = g.request("POST", "/api/send", json.dumps({"text": "x"}), {"Content-Type": "application/json"})
    check("G1d API tanpa header token -> 403", status == 403, str(status))
    status, _ = g.request("POST", "/api/send", json.dumps({"text": "x"}),
                          {"Content-Type": "application/json", "X-CCMini-Token": g.token, "Origin": "https://evil.example"})
    check("G1e API dari Origin lain -> 403", status == 403, str(status))
    status, _ = g.request("GET", "/events")
    check("G1f SSE tanpa token -> 403", status == 403, str(status))


def test_flow(g):
    items = g.api("complete", {"text": "lihat @hal"}).get("items", [])
    check("G2 saran @path", any(i["label"] == "@halo.py" for i in items), json.dumps(items)[:200])

    m = g.mark()
    g.api("send", {"text": "tes [[sh:echo halo-gui]]"})
    g.wait(is_type("user", text="halo-gui"), 10, m)
    tool = g.wait(is_type("tool", summary="echo halo-gui"), 90, m)
    res = g.wait(lambda e: e["type"] == "tool_result" and e["id"] == tool["id"], 60, m)
    g.wait(is_type("assistant", html="SELESAI"), 60, m)
    g.turn_done(m)
    check("G3 pesan -> kartu tool + hasil + jawaban", "halo-gui" in res["summary"] and tool["name"] in ("Bash", "PowerShell"),
          json.dumps(res)[:300])
    check("G3b kartu command membawa command lengkap untuk tombol salin", tool.get("copy") == "echo halo-gui",
          json.dumps(tool)[:300])

    # izin: ya
    m = g.mark()
    g.api("send", {"text": f'[[sh:{PY} -c "print(424242)"]]'})
    ask = g.wait(is_type("ask", kind="permission"), 90, m)
    check("G4a pertanyaan izin dengan 3 pilihan", len(ask["options"]) == 3 and "424242" in ask["body"], json.dumps(ask)[:300])
    g.api("answer", {"id": ask["id"], "value": "yes"})
    g.wait(lambda e: e["type"] == "answered" and e["id"] == ask["id"], 10, m)
    g.wait(lambda e: e["type"] == "tool_result" and "424242" in e["summary"], 60, m)
    g.turn_done(m)
    check("G4b jawab Ya -> command jalan", True)

    # izin: tidak, dengan alasan
    m = g.mark()
    g.api("send", {"text": f'[[sh:{PY} -c "print(777)"]]'})
    ask = g.wait(is_type("ask", kind="permission"), 90, m)
    g.api("answer", {"id": ask["id"], "value": "no", "reason": "jangan, pakai cara lain"})
    ans = g.wait(lambda e: e["type"] == "answered" and e["id"] == ask["id"], 10, m)
    res = g.wait(lambda e: e["type"] == "tool_result" and e.get("error"), 60, m)
    g.turn_done(m)
    check("G4c jawab Tidak + alasan -> ditolak, alasan tercatat", "jangan, pakai cara lain" in ans["label"]
          and not any("777" in e.get("summary", "") and not e.get("error") for e in g.events[m:] if e["type"] == "tool_result"),
          json.dumps(res)[:300])

    # pesan susulan saat Claude bekerja
    m = g.mark()
    g.api("send", {"text": "[[sleep:3:3]]"})
    g.wait(lambda e: e["type"] == "tool" and "leep" in e.get("summary", ""), 90, m)
    g.wait(lambda e: e["type"] == "status" and e.get("busy"), 10, m)
    g.api("send", {"text": "[[say:42]]"})
    g.wait(lambda e: e["type"] == "status" and "[[say:42]]" in e.get("pending", []), 10, m)
    g.wait(is_type("user", text="[[say:42]]"), 60, m)
    g.wait(lambda e: e["type"] == "assistant" and ">42<" in e["html"], 60, m)
    g.turn_done(m)
    time.sleep(0.5)
    n_done = g.logs(m).count("Selesai")
    check("G5 pesan susulan saat Claude bekerja: dibaca, satu giliran", n_done == 1, str(n_done))

    # Stop
    m = g.mark()
    g.api("send", {"text": "[[sleep:4:3]]"})
    g.wait(lambda e: e["type"] == "tool" and "leep" in e.get("summary", ""), 90, m)
    time.sleep(1.0)
    g.api("stop")
    g.wait(lambda e: e["type"] == "log" and "Dihentikan oleh user" in e["html"], 60, m)
    check("G6 tombol Stop menghentikan Claude", True)

    # perintah ringan + /help versi GUI
    m = g.mark()
    g.api("send", {"text": "/help"})
    g.wait(lambda e: e["type"] == "log" and "Di GUI:" in e["html"], 20, m)
    check("G7 /help menampilkan pintasan GUI", True)

    # diff dari tool Edit
    (REPO / "kalkulator.py").write_text("def bagi(a, b):\n    return a * b\n", encoding="utf-8")
    m = g.mark()
    g.api("send", {"text": "[[edit:kalkulator.py|return a * b|return a / b]]"})
    tool = g.wait(lambda e: e["type"] == "tool" and e["name"] == "Update", 90, m)
    g.turn_done(m)
    check("G8 kartu edit dengan diff berwarna", "return a / b" in tool["detail"] and 'class="c2"' in tool["detail"]
          and "return a / b" in (REPO / "kalkulator.py").read_text(encoding="utf-8"), tool["detail"][:300])
    if shutil.which("git"):  # perubahan per giliran (diadopsi dari T3 Code): kartu + panel Perubahan + aksi proyek
        # after the edit: on a slow computer the file written above can still be counted for the turn that was stopped (G6)
        chg = g.wait(lambda e: e["type"] == "changes" and e["seq"] > tool["seq"], 20, m)
        data = g.api("changes", {"view": "turn"})
        status = g.wait(lambda e: e["type"] == "status" and e.get("is_git"), 20)
        (REPO / ".claude-code-mini.json").write_text(json.dumps({"scripts": [{"name": "Tes", "command": "echo ok"}]}),
                                                     encoding="utf-8")
        acts = g.api("actions", {})
        check("G25 giliran yang mengubah file: kartu 'file berubah', diff giliran di panel, lencana git, menu Aksi",
              chg and [f["path"] for f in chg["files"]] == ["kalkulator.py"] and data.get("ok")
              and "+    return a / b" in data.get("diff", "") and status and acts.get("items", [{}])[0].get("name") == "Tes",
              json.dumps([chg, data, acts])[:600])
        (REPO / ".claude-code-mini.json").unlink()

    # huruf Geist disajikan server GUI sendiri (offline), halaman mengizinkannya lewat CSP font-src 'self'
    conn = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
    conn.request("GET", "/font/geist.woff2")
    r = conn.getresponse(); font = r.read(); ctype = r.getheader("Content-Type"); conn.close()
    missing, _ = g.request("GET", "/font/../api.woff2")
    unknown, _ = g.request("GET", "/font/inter.woff2")
    _, page_html = g.request("GET", "/?t=" + g.token)
    conn = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
    conn.request("GET", "/?t=" + g.token); csp = conn.getresponse().getheader("Content-Security-Policy") or ""; conn.close()
    check("G26 huruf Geist: /font/geist.woff2 tersaji (woff2), nama lain 404, CSP font-src 'self', halaman memakai Geist",
          r.status == 200 and font[:4] == b"wOF2" and ctype == "font/woff2" and unknown == 404 and missing == 404
          and "font-src 'self'" in csp and 'url("/font/geist.woff2")' in page_html and "Inter," not in page_html,
          repr((r.status, font[:4], ctype, unknown, missing, csp)))
    # hasil audit: script hanya jalan dengan nonce milik respons itu, header isolasi, tanpa header Server
    def page_once():
        c = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
        c.request("GET", "/?t=" + g.token)
        resp = c.getresponse(); text = resp.read().decode("utf-8", "replace"); heads = {k.lower(): v for k, v in resp.getheaders()}
        c.close()
        return text, heads
    (html1, h1), (html2, h2) = page_once(), page_once()
    n1 = re.search(r"script-src 'nonce-([\w-]{16,})'", h1.get("content-security-policy", ""))
    n2 = re.search(r"script-src 'nonce-([\w-]{16,})'", h2.get("content-security-policy", ""))
    script_src = re.search(r"script-src[^;]*", h1.get("content-security-policy", ""))
    conn = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
    conn.request("GET", "/"); locked = conn.getresponse(); locked.read()
    locked_csp = locked.getheader("Content-Security-Policy") or ""; conn.close()
    check("G36 CSP: script hanya dengan nonce per respons (bukan 'unsafe-inline'), halaman terkunci tanpa script, header isolasi",
          n1 and n2 and n1.group(1) != n2.group(1) and html1.count('<script nonce="%s">' % n1.group(1)) == 2
          and html2.count('<script nonce="%s">' % n2.group(1)) == 2
          and html1.count("<script") == 2 and "__CCM_NONCE__" not in html1 and "unsafe-inline" not in script_src.group(0)
          and "script-src" not in locked_csp and "default-src 'none'" in locked_csp
          and h1.get("cross-origin-opener-policy") == "same-origin" and h1.get("cross-origin-resource-policy") == "same-origin"
          and h1.get("x-frame-options") == "DENY" and "server" not in h1,
          repr((h1.get("content-security-policy"), locked_csp, h1.get("server"))))
    slash = [i.get("label", "") for i in g.api("complete", {"text": "/"}).get("items", [])]
    check("G37 saran '/': command internal mesin (/__…) tidak ditawarkan, command biasa tetap ada",
          len(slash) > 5 and not any(x.startswith("/__") for x in slash) and "/help" in slash, repr(slash)[:400])
    check("G38 tema: menu tema dengan 7 tema + ikuti sistem, tema diterapkan sebelum halaman tampil (tanpa kedip)",
          all(k in page_html for k in ('id="thememenu" class="menu" role="menu"', "window.CCM_THEMES=", 'midnight:["dark","flat"]',
                                       'synthwave:["dark","neon"]', 'aurora:["dark","neon"]', 'contrast:["dark","flat"]',
                                       'paper:["light","flat"]', ':root[data-theme="paper"]', ':root[data-fx="neon"]'))
          and page_html.index("window.CCM_THEMES=") < page_html.index("<body"), "tema hilang dari halaman")
    icon = re.search(r'<link rel="icon" href="(data:image/svg\+xml,[^"]+)">', page_html)
    check("G30 aksesibilitas (ui-ux-pro-max): h1, log percakapan, wilayah status, combobox saran, error role=alert, Enter aman untuk IME",
          '<h1 class="sr-only"' in page_html and 'id="chat" role="log"' in page_html
          and 'id="sr" class="sr-only" role="status" aria-live="polite"' in page_html
          and 'aria-autocomplete="list" aria-controls="sugg"' in page_html and 'id="sugg" role="listbox"' in page_html
          and 'id="errtoast" class="toast on" role="alert"' in page_html and "e.isComposing || e.keyCode === 229" in page_html
          and "--faint:#8399C2" in page_html and "--faint:#6B6B73" in page_html, "atribut aksesibilitas hilang")
    check("G29 logo kurung sudut + inti: favicon SVG (ubin, 1 path kurung, 1 inti), tanda di bar atas dan layar kosong",
          icon and icon.group(1).count("%3Cpath") == 1 and icon.group(1).count("%3Ccircle") == 1
          and "%3Cellipse" not in icon.group(1) and "%3Cmask" not in icon.group(1)
          and page_html.count('<path class="lo" d="M') >= 2 and page_html.count('<circle class="la" cx="128" cy="128"') >= 2
          and '<div class="brand"><svg class="logo"' in page_html and "const LOGO = '<svg class=\"logo\"" in page_html
          and 'class="star"' not in page_html, (icon.group(1)[:200] if icon else "tanpa favicon"))

    # percakapan paralel: percakapan baru dibuka dan dijawab selagi percakapan pertama masih bekerja
    m = g.mark()
    g.api("send", {"text": "[[sleep:3:3]]"})
    g.wait(lambda e: e["type"] == "tool" and "leep" in e.get("summary", ""), 90, m)
    sp = g.api("spawn", {})
    slot2 = sp.get("slot", "")
    g.api("send", {"slot": slot2, "text": "[[say:jawaban-paralel]]"})
    got, first_busy, end = [], None, time.time() + 90
    while time.time() < end:
        got = g.replay(1.5, slot2)
        if any(e["type"] == "assistant" and "jawaban-paralel" in e.get("html", "") for e in got):
            first_busy = next((x["busy"] for x in g.api("slots").get("items", []) if x["id"] != slot2), None)
            break
    items = g.api("slots").get("items", [])
    hello2 = next((e for e in got if e["type"] == "hello"), {})
    leaked = any("jawaban-paralel" in e.get("html", "") for e in g.events[m:])
    same = g.api("spawn", {"resume": next((x["session"] for x in items if x["id"] == slot2), "")})
    g.turn_done(m)
    check("G27 percakapan paralel: dibuka & dijawab saat percakapan pertama masih bekerja, output tidak tercampur",
          sp.get("ok") and slot2 and hello2.get("slot") == slot2 and first_busy is True and len(items) == 2 and not leaked
          and same.get("slot") == slot2, json.dumps([sp, items, first_busy, leaked, same])[:600])
    closed = g.api("close", {"id": slot2})
    last = g.api("close", {"id": next((x["id"] for x in closed.get("items", [])), "")})
    check("G28 tutup percakapan paralel; percakapan terakhir tidak bisa ditutup",
          closed.get("ok") and [x["id"] for x in closed.get("items", [])] != [slot2] and len(closed.get("items", [])) == 1
          and not last.get("ok"), json.dumps([closed, last])[:400])

    if shutil.which("git"):  # percakapan paralel di worktree sendiri (repo perlu minimal satu commit)
        subprocess.run(["git", "add", "-A"], cwd=REPO, capture_output=True)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "dasar"], cwd=REPO, capture_output=True)
        sp = g.api("spawn", {"worktree": True, "name": "tes-paralel"})
        items = g.api("slots").get("items", [])
        wt_slot = next((x for x in items if x["id"] == sp.get("slot")), {})
        hello = next((e for e in g.replay(1.5, sp.get("slot", "")) if e["type"] == "hello"), {})
        check("G31 percakapan paralel di worktree: folder & branch ccm/<nama> sendiri, tercantum di daftar",
              sp.get("ok") and sp.get("branch") == "ccm/tes-paralel" and wt_slot.get("worktree") == "tes-paralel"
              and "tes-paralel" in hello.get("repo", "") and hello.get("repo") != str(REPO), json.dumps([sp, wt_slot, hello.get("repo")])[:500])
        g.api("close", {"id": sp.get("slot", "")})

    # Edit dari sini: percakapan kembali ke sebelum pesan kedua (cabang baru), teksnya kembali ke kolom ketik
    m = g.mark()
    g.api("send", {"text": "[[say:edit-satu]]"}); g.turn_done(m)
    m = g.mark()
    g.api("send", {"text": "[[say:edit-dua]]"}); g.turn_done(m)
    cp = g.wait(lambda e: e["type"] == "checkpoint" and "edit-dua" in e.get("text", ""), 30, m)
    sid_before = g.wait(lambda e: e["type"] == "status" and e.get("session"), 10)["session"]
    m = g.mark()
    g.api("send", {"text": "/edit " + cp["uuid"]})
    ask = g.wait(lambda e: e["type"] == "ask" and "Edit dari sini" in e.get("title", ""), 30, m)
    g.api("answer", {"id": ask["id"], "value": "keep"})
    pre = g.wait(lambda e: e["type"] == "prefill", 60, m)
    reset = g.wait(lambda e: e["type"] == "reset" and e.get("kind") == "resume", 60, m)
    replay = g.replay()
    shown = " ".join(e.get("text", "") + e.get("html", "") for e in replay if e["type"] in ("user", "assistant"))
    m2 = g.mark()
    g.api("send", {"text": "[[say:sesudah-edit]]"})
    after = g.wait(lambda e: e["type"] == "assistant" and "sesudah-edit" in e.get("html", ""), 90, m2)
    g.turn_done(m2)
    sid_after = g.wait(lambda e: e["type"] == "status" and e.get("session") and e["session"] != sid_before, 20, m2)
    ids = [x["id"] for x in g.api("sessions", {}).get("items", [])]
    check("G32 Edit dari sini: teks kembali ke kolom ketik, riwayat terpotong sebelum pesan itu, cabang baru jalan, aslinya tetap ada",
          pre.get("text") == "[[say:edit-dua]]" and reset and "edit-satu" in shown and "edit-dua" not in shown and after
          and sid_after and sid_before in ids and sid_after["session"] in ids,
          json.dumps([pre, shown[:200], sid_before, ids[:4]])[:600])
    us = g.api("usage", {})
    check("G33 dashboard biaya: 30 hari, total & giliran dari catatan lokal, rincian per model",
          us.get("ok") and len(us.get("days", [])) == 30 and us.get("turns", 0) >= 1 and us.get("month", 0) > 0
          and us.get("models") and us["models"][0]["cost"] > 0, json.dumps(us)[:400])

    m = g.mark()
    g.api("send", {"text": "[[limit:429:3]]"})
    ask = g.wait(lambda e: e["type"] == "ask" and "Kena limit API" in e.get("title", ""), 90, m)
    g.api("answer", {"id": ask["id"], "value": "otomatis"})
    pill = g.wait(lambda e: e["type"] == "status" and "lanjut otomatis" in (e.get("limit") or ""), 30, m)
    done = g.wait(lambda e: e["type"] == "assistant" and "LANJUT OK" in e.get("html", ""), 90, m)
    cleared = g.wait(lambda e: e["type"] == "status" and not e.get("limit") and not e.get("busy"), 60, m)
    check("G34 kena limit (GUI): kartu pilihan lanjut otomatis/manual, pill hitung mundur, saat reset Claude melanjutkan sendiri",
          [o["value"] for o in ask.get("options", [])] == ["otomatis", "selalu", "manual"] and pill and done and cleared,
          json.dumps([ask, pill.get("limit")], ensure_ascii=False)[:500])

    # plan mode -> persetujuan rencana (isi rencana dari file rencana)
    g.api("mode", {"mode": "plan"})
    g.wait(lambda e: e["type"] == "status" and e.get("mode") == "plan", 10)
    m = g.mark()
    g.api("send", {"text": "[[plan:## Rencana\\n1. Ubah bagi\\n2. Tambah tes]]"})
    ask = g.wait(is_type("ask", kind="plan"), 90, m)
    check("G9a kartu persetujuan rencana berisi rencananya", "Rencana" in ask["body"] and "Tambah tes" in ask["body"],
          ask["body"][:300])
    g.api("answer", {"id": ask["id"], "value": "1"})
    g.wait(lambda e: e["type"] == "status" and e.get("mode") == "acceptEdits", 30, m)
    g.turn_done(m)
    check("G9b setuju -> mode jadi acceptEdits", True)

    # /clear lalu /resume -> pilihan percakapan lama (percakapan tadi)
    m = g.mark()
    g.api("send", {"text": "/clear"})
    g.wait(is_type("reset", kind="clear"), 60, m)  # GUI: lembar baru yang kosong
    time.sleep(0.8)  # status terbaru (/clear memulai hitungan biaya dari 0)
    cost_before = [e for e in g.events if e["type"] == "status"][-1]["cost"]
    m = g.mark()
    g.api("send", {"text": "/resume"})
    ask = g.wait(is_type("ask", kind="choice"), 30, m)
    g.api("answer", {"id": ask["id"], "value": "0"})
    g.wait(lambda e: e["type"] == "log" and "Percakapan lama dilanjutkan" in e["html"], 60, m)
    check("G10 /resume: pilih percakapan lama lewat tombol", len(ask["options"]) >= 2)
    g.wait(lambda e: e["type"] == "status" and "Terhubung" in (e.get("conn") or ""), 60, m)  # proses baru + cek /goal lokal
    time.sleep(1.5)
    cost_after = [e for e in g.events if e["type"] == "status"][-1]["cost"]
    check("G10b /resume tidak menambah biaya (biaya lama yang dipulihkan mesin bukan pengeluaran baru)",
          cost_after == cost_before and "0 langkah" not in g.logs(m), f"{cost_before} -> {cost_after}")

    # menyalin: blok kode bernomor (tombol salin, /copy N di browser) + teks asli jawaban (/copy)
    m = g.mark()
    g.api("send", {"text": "[[say:Pakai:\\n```bash\\necho gui-salin\\n```]]"})
    ans = g.wait(lambda e: e["type"] == "assistant" and "gui-salin" in e["html"], 60, m)
    g.turn_done(m)
    check("G13 jawaban: blok kode bernomor untuk tombol salin + teks asli Markdown",
          re.search(r'<pre data-copy="\d+"><code', ans["html"]) is not None and "```bash" in ans.get("text", ""),
          json.dumps(ans)[:300])

    # sidebar riwayat: percakapan baru muncul paling atas dan ditandai; /resume ID (klik di sidebar) langsung pindah
    first = [e for e in g.events if e["type"] == "status"][-1].get("session")
    m = g.mark()
    g.api("send", {"text": "/clear"})
    g.wait(is_type("reset", kind="clear"), 60, m)  # GUI: lembar baru yang kosong
    m = g.mark()
    g.api("send", {"text": "percakapan kedua [[say:jawaban-kedua]]"})
    g.wait(is_type("assistant", html="jawaban-kedua"), 60, m)
    g.turn_done(m)
    r = g.api("sessions", {})
    items, cur = r.get("items", []), r.get("current")
    ids = [it.get("id") for it in items]
    check("G14a daftar riwayat: percakapan baru paling atas dan ditandai, yang lama tetap ada",
          len(items) >= 2 and ids[0] == cur and first in ids and all(it.get("title") and it.get("when") for it in items),
          json.dumps(r)[:400])
    m = g.mark()
    g.api("send", {"text": f"/resume {first}"})
    g.wait(lambda e: e["type"] == "log" and "Percakapan lama dilanjutkan" in e["html"], 60, m)
    g.wait(lambda e: e["type"] == "status" and e.get("session") == first, 60, m)
    check("G14b /resume ID (klik di sidebar) langsung pindah ke percakapan itu", True)
    after = g.events[m:]
    i = next((k for k, e in enumerate(after) if e["type"] == "reset"), None)
    shown = after[i + 1:] if i is not None else []
    check("G15 pindah percakapan = lembar baru berisi riwayat percakapan itu (bukan lanjut di bawah)",
          i is not None and after[i].get("kind") == "resume" and after[i].get("title")
          and any(e["type"] == "user" and "[[say:Pakai" in e.get("text", "") for e in shown)
          and any(e["type"] == "assistant" and 'data-copy="' in e["html"] and "gui-salin" in e["html"] for e in shown)
          and not any(e["type"] == "assistant" and "jawaban-kedua" in e["html"] for e in shown),
          json.dumps(after[i] if i is not None else after[-3:])[:300])
    # streaming: potongan jawaban (event draft) datang sebelum jawaban final dan tidak ikut diputar ulang
    m = g.mark()
    long = "Jawaban ini sengaja panjang supaya terlihat mengalir sedikit demi sedikit. " * 8
    g.api("send", {"text": f"[[say:{long}]]"})
    g.wait(lambda e: e["type"] == "assistant" and "mengalir" in e["html"], 60, m)
    g.turn_done(m)
    evs = g.events[m:]
    final = next(k for k, e in enumerate(evs) if e["type"] == "assistant")
    drafts = [e for e in evs[:final] if e["type"] == "draft"]
    check("G16 jawaban mengalir: beberapa draf sebelum jawaban final, tidak masuk replay",
          len(drafts) >= 2 and len(drafts[-1]["html"]) > len(drafts[0]["html"])
          and not any(e["type"] == "draft" for e in g.replay()), f"draf={len(drafts)}")

    # sidebar: ganti nama dan hapus (yang sedang dibuka tidak boleh dihapus)
    r = g.api("sessions", {})
    cur = r.get("current")
    other = next((it["id"] for it in r.get("items", []) if it["id"] != cur), None)
    ren = g.api("rename", {"id": other, "title": "Nama baru dari tes"})
    titles = {it["id"]: it["title"] for it in g.api("sessions", {}).get("items", [])}
    bad = g.api("delete", {"id": cur})
    gone = g.api("delete", {"id": other})
    ids = [it["id"] for it in g.api("sessions", {}).get("items", [])]
    check("G17 ganti nama + hapus percakapan dari sidebar (yang aktif ditolak)",
          ren.get("ok") and titles.get(other) == "Nama baru dari tes" and not bad.get("ok") and gone.get("ok")
          and other not in ids and cur in ids, json.dumps([ren, bad, gone])[:300])

    # lampiran: diunggah dari browser, lalu dibaca Claude dengan Read tanpa pertanyaan izin
    up = g.api("upload", {"name": "catatan uji.txt", "data": base64.b64encode(b"isi-lampiran-uji").decode()})
    m = g.mark()
    g.api("send", {"text": f"[[read:{up.get('path')}]]"})
    g.wait(is_type("assistant", html="DIBACA"), 90, m)
    g.turn_done(m)
    evs = g.events[m:]
    check("G18 lampiran: tersimpan di folder uploads, dibaca Claude tanpa pertanyaan izin",
          up.get("ok") and Path(up["path"]).read_bytes() == b"isi-lampiran-uji" and "uploads" in up["path"]
          and any(e["type"] == "tool" and e["name"] == "Read" for e in evs) and not any(e["type"] == "ask" for e in evs),
          json.dumps(up)[:200])

    # AskUserQuestion: kartu pertanyaan di browser, jawaban (JSON) sampai ke Claude
    m = g.mark()
    g.api("send", {"text": "[[ask:Pakai database apa?|Postgres|SQLite||*Fitur apa saja?|Login|Export|Cari]]"})
    ev = g.wait(lambda e: e["type"] == "ask" and e.get("kind") == "questions", 90, m)
    qs = ev.get("questions") or []
    ok_card = (len(qs) == 2 and not qs[0]["multi"] and qs[1]["multi"]
               and [o["label"] for o in qs[1]["options"]] == ["Login", "Export", "Cari"])
    r = g.api("answer", {"id": ev["id"], "value": json.dumps({"Pakai database apa?": "SQLite",
                                                              "Fitur apa saja?": "Login, Cari"})})
    g.wait(is_type("assistant", html="JAWABAN"), 90, m)
    g.turn_done(m)
    evs = g.events[m:]
    final = next(e for e in evs if e["type"] == "assistant" and "JAWABAN" in e["html"])
    answered = next((e for e in evs if e["type"] == "answered" and e.get("id") == ev["id"]), {})
    check("G19 Claude bertanya pilihan ganda di GUI: kartu, jawaban sampai ke Claude",
          ok_card and r.get("ok") and "SQLite" in final["html"] and "Login, Cari" in final["html"]
          and answered.get("answers", {}).get("Fitur apa saja?") == "Login, Cari", json.dumps([ev, answered])[:600])

    m = g.mark()
    g.api("send", {"text": "[[ask:Nama proyek?|alpha|beta]]"})
    ev = g.wait(lambda e: e["type"] == "ask" and e.get("kind") == "questions", 90, m)
    g.api("answer", {"id": ev["id"], "value": "skip"})
    g.wait(is_type("assistant", html="JAWABAN"), 90, m)
    g.turn_done(m)
    evs = g.events[m:]
    final = next(e for e in evs if e["type"] == "assistant" and "JAWABAN" in e["html"])
    check("G20 'Biarkan Claude memutuskan': Claude diminta memilih sendiri, tanpa kartu error",
          "keputusannya" in final["html"] and not any(e["type"] == "tool_result" and e.get("error") for e in evs),
          final["html"][:300])

    # effort dari GUI: berlaku mulai permintaan berikutnya, tampil di status
    r = g.api("effort", {"effort": "high"})
    st = g.wait(lambda e: e["type"] == "status" and e.get("effort") == "high", 30)
    log = OUT / "fakeapi.log"
    start = len(log.read_text(encoding="utf-8").splitlines())
    m = g.mark()
    g.api("send", {"text": "[[say:effort dari gui]]"})
    g.wait(is_type("assistant", html="effort dari gui"), 90, m)
    g.turn_done(m)
    efforts = [json.loads(x).get("effort") for x in log.read_text(encoding="utf-8").splitlines()[start:] if '"effort"' in x]
    check("G21b the GUI tells Claude when to make a plan", e2e.told_to_plan("effort dari gui") == {True}, repr(e2e.told_to_plan("effort dari gui")))
    bad = g.api("effort", {"effort": "turbo"})
    check("G21 pilih effort dari GUI: status + permintaan ke API memakai effort itu, nilai asing ditolak",
          r.get("ok") and st and efforts and set(efforts) == {"high"} and not bad.get("ok"), repr([r, efforts, bad]))
    g.api("effort", {"effort": ""})

    # !command di GUI: terlihat sedang jalan (busy) dan bisa dihentikan dengan Stop
    m = g.mark()
    g.api("send", {"text": f'!{PY} -c "import time; time.sleep(60)"'})
    busy = g.wait(lambda e: e["type"] == "status" and e.get("busy") and "command sedang berjalan" in (e.get("working") or ""), 30, m)
    t0 = time.time()
    stopped = g.api("stop")
    g.wait(lambda e: e["type"] == "log" and "dihentikan user" in e["html"], 30, m)
    idle = g.wait(lambda e: e["type"] == "status" and not e.get("busy"), 30, len(g.events) - 1)
    check("G22 !command di GUI: status sibuk + tombol Stop mematikannya (tidak menunggu 60 detik)",
          bool(busy) and stopped.get("ok") is not False and bool(idle) and time.time() - t0 < 25, f"{time.time() - t0:.1f}s")

    # daftar model dari mesin Claude Code (alias -> id, keterangan + harga) dan riwayat ber-timestamp
    info = {}
    for e in g.replay() + g.events:
        if e["type"] in ("hello", "models") and e.get("model_info"):
            info = e
    labels = [v.get("label", "") for v in (info.get("model_info") or {}).values()]
    items = g.api("sessions", {}).get("items", [])
    check("G23 pilihan model dari mesin (dengan harga) + riwayat membawa waktu untuk pengelompokan",
          info.get("models", {}).get("sonnet", "").startswith("claude-sonnet") and any("$" in x for x in labels)
          and items and all(it.get("ts", 0) > 1e9 for it in items), json.dumps([info.get("models"), labels])[:400])

    replay = g.replay()
    st_ev = [e for e in replay if e["type"] == "status"]
    check("G24 tab baru: status selalu ikut diputar ulang (seq 0) dan diakhiri penanda 'ready'",
          st_ev and st_ev[-1].get("seq") == 0 and replay[-1].get("type") == "ready"
          and any(e["type"] == "hello" for e in replay[:1]), json.dumps([e.get("type") for e in replay[-4:]]))
    check("G15b reload halaman sesudah pindah: hanya percakapan yang sedang dibuka yang diputar ulang",
          [e["type"] for e in replay[:2]] == ["hello", "reset"] and not any("jawaban-kedua" in e.get("html", "")
                                                                          for e in replay),
          json.dumps([e["type"] for e in replay][:12]))

    # /exit -> browser diberi tahu, proses selesai
    m = g.mark()
    g.api("send", {"text": "/exit"})
    g.wait(is_type("bye"), 30, m)
    code = g.proc.wait(30)
    out = "".join(g.out)
    check("G11 /exit: event bye, exit 0, petunjuk --gui --resume", code == 0 and "--gui --resume" in out
          and "Traceback" not in out, f"code={code} {out[-500:]}")


def test_jcode():
    """Dari jcode: kartu command berbahaya, /btw, pemberitahuan konflik file antar percakapan, /catchup, pill edit."""
    g = Gui()
    try:
        (REPO / "bersama.py").write_text("a = 1\n", encoding="utf-8")
        m = g.mark()
        g.api("send", {"text": "[[sh:git reset --hard]]"})
        ask = g.wait(lambda e: e["type"] == "ask" and "berbahaya" in e.get("title", ""), 60, m)
        g.api("answer", {"id": ask["id"], "value": "no", "reason": "jangan reset"})
        g.turn_done(m)
        check("GJ1 command berbahaya: kartu merah dengan alasannya, ditolak -> Claude diberi tahu",
              "git reset --hard" in ask.get("body", "") and "Tidak bisa dibatalkan" in ask.get("body", ""),
              json.dumps(ask, ensure_ascii=False)[:500])

        m = g.mark()
        g.api("send", {"text": "[[drop:4:gui]]"})
        g.turn_done(m, 90)
        end = time.time() + 15
        while True:  # the status after the answer is sent a moment later than the answer itself
            works = [e.get("working", "") for e in g.events[m:] if e["type"] == "status"]
            if time.time() > end or (works and "tidak bisa dihubungi" not in works[-1]):
                break
            time.sleep(0.2)
        check("GJ1b koneksi putus: baris status menyebutnya dan menghitung percobaannya, lalu kembali normal",
              any(re.search(r"API Claude tidak bisa dihubungi · dicoba lagi (dalam \d+s|sekarang) \(3 dari \d+\)", w) for w in works)
              and g.logs(m).count("API Claude tidak bisa dihubungi") == 1 and "tidak bisa dihubungi" not in works[-1],
              repr(works[-12:]) + g.logs(m)[-400:])

        m = g.mark()
        g.api("send", {"text": "[[err:retention]]"})
        g.turn_done(m, 60)
        said = [e for e in g.events[m:] if e["type"] == "assistant"]
        check("GJ1c an error from the API is shown as an error with its next step, not as Claude's answer",
              not said and "Error dari API: 400 In order to access this model" in g.logs(m) and "/model opus 5.5" in g.logs(m),
              json.dumps(said)[:300] + g.logs(m)[-600:])
        m = g.mark()
        g.api("send", {"text": "[[err:own]]"})
        ask = g.wait(lambda e: e["type"] == "ask" and "Kena limit API" in e.get("title", ""), 60, m)
        g.api("answer", {"id": ask["id"], "value": "manual"})
        g.wait(lambda e: e["type"] == "log" and "Kamu diberi tahu" in e["html"], 30, m)
        check("GJ1d a spending limit from the Console: when it resets, and where to raise it",
              "spending/spend-limits" in g.logs(m) and "1 Jan" in ask.get("body", ""),
              json.dumps(ask, ensure_ascii=False)[:300] + g.logs(m)[-600:])
        g.api("send", {"text": "/limit batal"})
        m = g.mark()
        g.api("send", {"text": "/btw [[err:credit]]"})
        g.wait(lambda e: e["type"] == "log" and "/btw gagal" in e["html"], 60, m)
        check("GJ1e /btw: an error isn't shown as the answer, and has its next step", "Saldo akun Anthropic-mu habis" in g.logs(m)
              and "Ngomong-ngomong" not in g.logs(m), g.logs(m)[-500:])

        m = g.mark()
        g.api("send", {"text": "/btw [[say:JAWABAN-SAMPING]]"})
        g.wait(lambda e: e["type"] == "log" and "JAWABAN-SAMPING" in e.get("html", ""), 90, m)
        check("GJ2 /btw: jawaban sampingan tampil di panel tanpa memulai giliran baru",
              "Ngomong-ngomong" in g.logs(m) and not any(e["type"] == "assistant" for e in g.events[m:]), g.logs(m)[-500:])

        m = g.mark()
        g.api("send", {"text": "[[read:bersama.py]]"})
        g.turn_done(m)
        sp = g.api("spawn", {})
        slot2 = sp.get("slot", "")
        g.api("send", {"slot": slot2, "text": "[[edit:bersama.py|a = 1|a = 2]]"})
        end = time.time() + 90
        while time.time() < end and "a = 2" not in (REPO / "bersama.py").read_text(encoding="utf-8"):
            time.sleep(0.3)
        note = g.wait(lambda e: e["type"] == "log" and "bersama.py" in e.get("html", "") and "dibaca percakapan ini" in e.get("html", ""), 30, m)
        check("GJ3 konflik: percakapan pertama diberi tahu bahwa percakapan lain mengubah file yang dibacanya", bool(note))
        time.sleep(2)
        m = g.mark()
        g.api("send", {"text": "/catchup"})
        g.wait(lambda e: e["type"] == "log" and "Yang terjadi" in e.get("html", ""), 30, m)
        st = [e for e in g.replay(1.5, slot2) if e["type"] == "status"]
        check("GJ4 /catchup: percakapan lain tampil dengan jawaban terakhirnya; pill edit di percakapan yang mengedit",
              "edit:bersama.py" in g.logs(m) or "SELESAI" in g.logs(m), g.logs(m)[-600:])
        check("GJ5 pill edit di status percakapan yang mengedit (+1 −1)", bool(st) and st[-1].get("edits") == "+1 −1",
              json.dumps(st[-1:], ensure_ascii=False)[:400])
        g.api("close", {"id": slot2})
    except Exception as e:
        check("GJ (exception)", False, str(e)[-1500:])
    finally:
        (OUT / "gui-jcode-events.json").write_text(json.dumps(g.events, ensure_ascii=False, indent=1), encoding="utf-8")
        if g.proc.poll() is None:
            g.proc.kill()
        with contextlib.suppress(OSError):
            (REPO / "bersama.py").unlink()


def test_jev():
    """/jev in the GUI: switched on, its card has three answers, and "don't ask again" holds for exactly that command."""
    g = Gui(TYPESAFE_API_KEY="fake-typesafe-key-0001", TYPESAFE_BASE_URL=start_jev(), CCMINI_JEV=None)
    cmd = f'{PY} -c "print(86420)  # npm publish"'
    try:
        m = g.mark()
        g.api("send", {"text": "/jev on"})
        g.wait(lambda e: e["type"] == "log" and "typesafe.ai/legal" in json.dumps(e), 30, m)
        check("GV1 /jev on: on, and it says what is sent", "nyala" in g.logs(m) and "command shell yang akan dijalankan Claude" in g.logs(m), g.logs(m)[-800:])
        m = g.mark()
        g.api("send", {"text": f"[[sh:{cmd}]]"})
        ask = g.wait(is_type("ask", kind="permission"), 90, m)
        g.api("answer", {"id": ask["id"], "value": "again"})
        g.wait(lambda e: e["type"] == "tool_result" and "86420" in e["summary"], 60, m)
        g.turn_done(m)
        asks = [e for e in g.events[m:] if e["type"] == "ask"]
        check("GV2 the card says it is Jev's doubt, with the reason; after a yes the command runs without a second question",
              "Jev ragu" in ask["title"] and "di luar komputer" in ask["body"] and "93%" in ask["body"]
              and [o["value"] for o in ask["options"]] == ["yes", "again", "no"] and len(asks) == 1, json.dumps(ask, ensure_ascii=False)[:600])
        m = g.mark()
        g.api("send", {"text": f"[[sh:{cmd}]]"})
        ask = g.wait(is_type("ask", kind="permission"), 90, m)
        g.api("answer", {"id": ask["id"], "value": "yes"})
        g.turn_done(m)
        check("GV3 'don't ask again' only silences Jev: the app's own permission question comes as before", "Jev" not in ask["title"] and len(ask["options"]) == 3
              and "always" in [o["value"] for o in ask["options"]], json.dumps(ask, ensure_ascii=False)[:600])
        g.api("send", {"text": "/jev off"})
    except Exception as e:
        check("GV Jev (exception)", False, str(e)[-1500:])
    finally:
        g.proc.kill()


def test_jcode2():
    """Dari jcode (batch 2): rumus, diagram, pratinjau HTML, Markdown & PDF di penampil, /fork, /speak, /autoreview,
    hibernasi percakapan yang menganggur."""
    g = Gui(CCMINI_HIBERNATE_MIN="0.05")  # 3 detik: cukup untuk tes
    try:
        conn = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
        conn.request("GET", "/?t=" + g.token)
        r = conn.getresponse(); r.read()
        csp, cookie = r.getheader("Content-Security-Policy") or "", (r.getheader("Set-Cookie") or "").split(";")[0]
        conn.close()
        hello = next((e for e in g.replay(1.5) if e["type"] == "hello"), {})
        check("GJB1 the page's policy names no other site, and scripts need the page's nonce; KaTeX comes from the app itself",
              "http" not in csp and "frame-src 'self'" in csp and re.fullmatch(r"script-src 'nonce-[\w-]+'", csp.split("; ")[1])
              and re.fullmatch(r"/lib/katex-[\d.]+/", hello.get("katex", "")), csp)
        st_lib = [g.request("GET", hello.get("katex", "") + f, headers=h)[0] for f, h in (
            ("katex.min.css", {}), ("../../prefs.json", {"Cookie": cookie}), ("package.json", {"Cookie": cookie}))]
        check("GJB1b /lib: only with the page's cookie, and only the files it knows", st_lib == [404, 404, 404], repr(st_lib))

        pv = g.api("preview", {"kind": "mermaid", "code": "graph TD; A-->B", "dark": True})
        conn = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
        conn.request("GET", pv.get("url", "/preview/x"))
        r = conn.getresponse(); body = r.read().decode()
        pcsp = r.getheader("Content-Security-Policy") or ""
        conn.close()
        st404, _ = g.request("GET", "/preview/tidak-ada")
        st403, _ = g.request("GET", pv.get("url", "/preview/x"), headers={"Host": "evil.example:%d" % g.port})
        check("GJB2 /preview: diagram di halaman sandbox (tanpa token), id tak dikenal 404, host asing 403",
              pv.get("ok") and r.status == 200 and "sandbox allow-scripts" in pcsp and "graph TD" in body
              and g.token not in body and st404 == 404 and st403 == 403, json.dumps([pv, pcsp, st404, st403])[:400])

        (REPO / "catatan.md").write_text("# Judul\n\nRumus $a^2+b^2$\n", encoding="utf-8")
        (REPO / "dok.pdf").write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n")
        md = g.api("file", {"path": "catatan.md"})
        pdf = g.api("file", {"path": "dok.pdf"})
        st, data = g.request("GET", pdf.get("pdf", "/preview/x"))
        check("GJB3 penampil file: Markdown ikut dalam bentuk HTML (dengan rumus), PDF dibuka sebagai PDF",
              md.get("ok") and "<h1" in md.get("html", "") and 'class="math"' in md.get("html", "") and md.get("text", "").startswith("# Judul")
              and pdf.get("ok") and st == 200 and data.startswith("%PDF"), json.dumps([md, pdf])[:500])

        m = g.mark()
        g.api("send", {"text": "/speak on"})
        sp = g.wait(lambda e: e["type"] == "speak", 30, m)
        g.api("send", {"text": "/speak off"})
        check("GJB4 /speak on: browser diberi tahu untuk membacakan jawaban (tersimpan)", sp.get("on") is True)

        m = g.mark()
        g.api("send", {"text": "[[edit:catatan.md|# Judul|# Judul Baru]]"})
        g.turn_done(m)
        time.sleep(1.5)
        m = g.mark()
        g.api("send", {"text": "/autoreview now"})
        g.wait(lambda e: e["type"] == "log" and "Review otomatis" in e.get("html", ""), 90, m)
        check("GJB5 /autoreview now: diff giliran terakhir ditinjau model kedua di latar, hasilnya tampil", "Review otomatis" in g.logs(m))

        first = next((e for e in reversed(g.events) if e["type"] == "status" and e.get("session")), {}).get("session", "")
        m = g.mark()
        g.api("send", {"text": "/fork"})
        g.wait(lambda e: e["type"] == "log" and "Dicabangkan" in e.get("html", ""), 60, m)
        m = g.mark()
        g.api("send", {"text": "[[say:DI-CABANG]]"})
        g.wait(lambda e: e["type"] == "assistant" and "DI-CABANG" in e.get("text", ""), 90, m)
        g.turn_done(m)
        with contextlib.suppress(TimeoutError):  # the status line follows the turn's end by up to a quarter second
            g.wait(lambda e: e["type"] == "status" and e.get("session") not in ("", first), 10, m)
        second = next((e for e in reversed(g.events) if e["type"] == "status" and e.get("session")), {}).get("session", "")
        check("GJB6 /fork: percakapan lanjut di salinan (id baru), yang asli tidak berubah", first and second and first != second,
              json.dumps([first, second]))

        sleep = g.wait(lambda e: e["type"] == "status" and e.get("sleeping") is True, 30, m)
        m = g.mark()
        g.api("send", {"text": "[[say:BANGUN-LAGI]]"})
        g.wait(lambda e: e["type"] == "assistant" and "BANGUN-LAGI" in e.get("text", ""), 90, m)
        with contextlib.suppress(TimeoutError):
            g.wait(lambda e: e["type"] == "status" and e.get("session") and e.get("sleeping") is False, 10, m)
        after = next((e for e in reversed(g.events[m:]) if e["type"] == "status" and e.get("session")), {})
        check("GJB7 hibernasi: percakapan menganggur menghentikan proses Claude; pesan berikutnya melanjutkan percakapan yang sama",
              bool(sleep) and after.get("sleeping") is False and after.get("session") == second, json.dumps(after)[:300])
    except Exception as e:
        check("GJB (exception)", False, str(e)[-1500:])
    finally:
        (OUT / "gui-jcode2-events.json").write_text(json.dumps(g.events, ensure_ascii=False, indent=1), encoding="utf-8")
        if g.proc.poll() is None:
            g.proc.kill()
        for f in ("catatan.md", "dok.pdf"):
            with contextlib.suppress(OSError):
                (REPO / f).unlink()


def test_extras():
    """Palet perintah, penampil file, tolak perubahan, commit file pilihan, sematan, proyek lain, MCP, QR."""
    g = Gui()
    try:
        status, page = g.request("GET", "/?t=" + g.token)
        conn = http.client.HTTPConnection("127.0.0.1", g.port, timeout=30)
        conn.request("GET", "/?t=" + g.token)
        policy = conn.getresponse().getheader("Permissions-Policy") or ""
        conn.close()
        check("GX1 halaman memuat palet perintah, tombol dikte, lembar penampil; mikrofon diizinkan hanya untuk halaman ini",
              all(x in page for x in ('id="palette"', 'id="mic"', 'id="sheet"', "openPalette", "lineNav")) and "microphone=(self)" in policy,
              policy)

        (REPO / "lihat.py").write_text("satu\ndua\ntiga\n", encoding="utf-8")
        (REPO / "biner.bin").write_bytes(b"\x00\x01\x02" * 20)
        ok = g.api("file", {"path": "lihat.py"})
        out = [g.api("file", {"path": p}) for p in ("../di-luar.txt", str(Path.home() / ".bashrc"), "tidak-ada.py", "biner.bin", "")]
        check("GX2 penampil file: isi file proyek; di luar folder, tidak ada, biner, kosong -> ditolak dengan pesan",
              ok.get("ok") and ok.get("text") == "satu\ndua\ntiga\n" and ok.get("path") == "lihat.py"
              and all(not o.get("ok") and o.get("error") for o in out), json.dumps([ok, out], ensure_ascii=False)[:600])
        (REPO / "biner.bin").unlink()

        fake_id = "11111111-2222-3333-4444-555555555555"
        on = g.api("pin", {"id": fake_id, "on": True})
        off = g.api("pin", {"id": fake_id, "on": False})
        bad = g.api("pin", {"id": "../../x", "on": True})
        check("GX3 sematan percakapan: pasang, lepas; id aneh ditolak", on.get("ok") and fake_id in on.get("pinned", [])
              and off.get("ok") and fake_id not in off.get("pinned", [fake_id]) and not bad.get("ok"), json.dumps([on, off, bad])[:300])

        cfg = REPO / ".claude-code-mini.json"
        before = cfg.read_text(encoding="utf-8") if cfg.exists() else None
        data = json.loads(before) if before else {}
        data["prompts"] = [{"name": "Rilis", "prompt": "Siapkan rilis.", "description": "cek changelog"}]
        data["scripts"] = [{"name": "siapkan", "command": PY + " -c \"open('siap.txt','w').write('x')\"", "runOnWorktreeCreate": True}]
        cfg.write_text(json.dumps(data), encoding="utf-8")
        pr = g.api("prompts")
        check("GX4 prompt siap pakai dari .claude-code-mini.json tampil untuk layar awal dan palet",
              pr.get("ok") and any(x["name"] == "Rilis" and x["prompt"] == "Siapkan rilis." for x in pr.get("items", [])), json.dumps(pr)[:300])

        sh, se, iss = g.api("share"), g.api("search", {"q": "kata-yang-tidak-ada-zz"}), g.api("issues")
        check("GX5 share tanpa --host: tanpa alamat & QR; cari isi pesan dan daftar issue menjawab rapi",
              sh.get("ok") and sh.get("urls") == [] and sh.get("qr") == [] and se.get("ok") and se.get("items") == []
              and iss.get("ok") and isinstance(iss.get("items"), list), json.dumps([sh, se, iss])[:300])

        add = g.api("mcp", {"op": "add", "name": "dok", "spec": "https://example.com/mcp"})
        bad = g.api("mcp", {"op": "add", "name": "nama jelek", "spec": "x"})
        rm = g.api("mcp", {"op": "remove", "name": "dok"})
        check("GX6 panel MCP: tambah (tertulis di .mcp.json, berstatus baru), nama aneh ditolak, hapus",
              add.get("ok") and any(x["name"] == "dok" and x["saved"] and x["what"] == "https://example.com/mcp" for x in add.get("items", []))
              and not bad.get("ok") and rm.get("ok") and not any(x["name"] == "dok" for x in rm.get("items", [])),
              json.dumps([add, bad, rm], ensure_ascii=False)[:500])
        with contextlib.suppress(OSError):
            (REPO / ".mcp.json").unlink()

        other = OUT / "proyek-lain"
        other.mkdir(exist_ok=True)
        (other / "isi.txt").write_text("proyek lain\n", encoding="utf-8")
        pj = g.api("projects")
        sp = g.api("spawn", {"project": str(other)})
        hello = next((e for e in g.replay(1.5, sp.get("slot", "")) if e["type"] == "hello"), {})
        there = g.api("file", {"path": "isi.txt", "slot": sp.get("slot", "")})
        items = g.api("slots").get("items", [])
        nope = g.api("spawn", {"project": str(OUT / "tidak-ada-folder")})
        check("GX7 ganti proyek: folder ini tercatat; percakapan baru jalan di folder lain; folder yang tidak ada ditolak",
              any(x["path"] == str(REPO) and x["current"] for x in pj.get("items", [])) and sp.get("ok") and hello.get("repo") == str(other)
              and there.get("text") == "proyek lain\n" and any(x["id"] == sp.get("slot") and x.get("folder") == "proyek-lain" for x in items)
              and not nope.get("ok"), json.dumps([pj, sp, hello.get("repo"), there, nope], ensure_ascii=False)[:600])
        g.api("close", {"id": sp.get("slot", "")})

        if shutil.which("git"):
            git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
            for key, val in (("user.email", "t@t"), ("user.name", "t")):  # /commit dari aplikasi butuh identitas git
                subprocess.run(["git", "config", key, val], cwd=REPO, capture_output=True)
            body = "".join(f"baris {i}\n" for i in range(40))
            (REPO / "tolak.txt").write_text(body, encoding="utf-8")
            (REPO / "ikut.txt").write_text("ikut\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=REPO, capture_output=True)
            subprocess.run(git + ["commit", "-qm", "dasar ekstra"], cwd=REPO, capture_output=True)
            (REPO / "tolak.txt").write_text(body.replace("baris 2\n", "BARIS DUA\n").replace("baris 35\n", "BARIS TIGA LIMA\n"), encoding="utf-8")
            (REPO / "ikut.txt").write_text("ikut berubah\n", encoding="utf-8")
            (REPO / "baru.txt").write_text("file baru\n", encoding="utf-8")
            ch = g.api("changes", {"view": "uncommitted"})
            d1 = g.api("discard", {"view": "uncommitted", "path": "tolak.txt", "hunk": 1})
            mid = (REPO / "tolak.txt").read_text(encoding="utf-8")
            wrong = [g.api("discard", {"view": "branch", "path": "tolak.txt"}), g.api("discard", {"view": "uncommitted", "path": "tidak-berubah.txt"}),
                     g.api("discard", {"view": "uncommitted", "path": "tolak.txt", "hunk": 7})]
            d2 = g.api("discard", {"view": "uncommitted", "path": "tolak.txt"})
            d3 = g.api("discard", {"view": "uncommitted", "path": "baru.txt"})
            check("GX8 tolak perubahan: satu potongan (yang lain tetap), seluruh file, file baru terhapus; permintaan keliru ditolak",
                  {"tolak.txt", "ikut.txt", "baru.txt"} <= {f["path"] for f in ch.get("files", [])} and d1.get("ok")
                  and "BARIS DUA" in mid and "BARIS TIGA LIMA" not in mid and "baris 35\n" in mid
                  and all(not w.get("ok") and w.get("error") for w in wrong) and d2.get("ok")
                  and (REPO / "tolak.txt").read_text(encoding="utf-8") == body and d3.get("ok") and not (REPO / "baru.txt").exists()
                  and (REPO / "ikut.txt").read_text(encoding="utf-8") == "ikut berubah\n",
                  json.dumps([d1, wrong, d2, d3], ensure_ascii=False)[:600])

            (REPO / "tolak.txt").write_text(body + "tambahan\n", encoding="utf-8")
            m = g.mark()
            cm = g.api("commit", {"paths": ["ikut.txt"], "message": "hanya ikut"})
            g.wait(is_type("log", html="hanya ikut"), 60, m)
            for _ in range(40):
                if "hanya ikut" in subprocess.run(["git", "log", "-1", "--format=%s"], cwd=REPO, capture_output=True, text=True).stdout:
                    break
                time.sleep(0.25)
            shown = subprocess.run(["git", "show", "--stat", "--format=%s", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout
            left = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True).stdout
            none = g.api("commit", {"paths": []})
            check("GX9 commit hanya file yang dicentang: file lain tetap belum masuk commit; tanpa file ditolak",
                  cm.get("ok") and "hanya ikut" in shown and "ikut.txt" in shown and "tolak.txt" not in shown and "tolak.txt" in left
                  and not none.get("ok"), shown[-300:] + left[-200:])
            subprocess.run(["git", "checkout", "--", "tolak.txt"], cwd=REPO, capture_output=True)

            subprocess.run(["git", "add", ".claude-code-mini.json"], cwd=REPO, capture_output=True)
            subprocess.run(git + ["commit", "-qm", "aksi setup", "--", ".claude-code-mini.json"], cwd=REPO, capture_output=True)
            n_before = len(g.api("slots").get("items", []))
            ask = g.api("spawn", {"worktree": True, "name": "tes-setup"})
            n_mid = len(g.api("slots").get("items", []))
            skip = g.api("spawn", {"worktree": True, "name": "tes-setup", "setup": "skip"})
            hello = next((e for e in g.replay(1.5, skip.get("slot", "")) if e["type"] == "hello"), {})
            ran_skip = (Path(hello.get("repo") or OUT) / "siap.txt").exists()
            g.api("close", {"id": skip.get("slot", "")})
            once = g.api("spawn", {"worktree": True, "name": "tes-setup-2", "setup": "once"})
            hello2 = next((e for e in g.replay(1.5, once.get("slot", "")) if e["type"] == "hello"), {})
            ran_once = (Path(hello2.get("repo") or OUT) / "siap.txt").exists()
            again = g.api("spawn", {"worktree": True, "name": "tes-setup-3"})
            g.api("close", {"id": once.get("slot", "")})
            check("GX10 worktree baru dari GUI: command runOnWorktreeCreate ditanyakan dulu (belum ada yang dibuat), 'lewati' tidak "
                  "menjalankan, 'sekali' menjalankan dan berikutnya ditanya lagi",
                  ask.get("confirm_setup") and not ask.get("ok") and any("siap.txt" in c["command"] for c in ask.get("commands", []))
                  and [o["value"] for o in ask.get("options", [])] == ["trust", "once", "skip"] and n_mid == n_before
                  and skip.get("ok") and not ran_skip and once.get("ok") and ran_once and again.get("confirm_setup"),
                  json.dumps([ask, skip, ran_skip, once, ran_once, again], ensure_ascii=False)[:700])
        if before is None:
            cfg.unlink()
        else:
            cfg.write_text(before, encoding="utf-8")
    except Exception as e:
        check("GUI ekstra (exception)", False, str(e)[-1500:])
    finally:
        (OUT / "gui-extras-out.txt").write_text("".join(g.out), encoding="utf-8")
        if g.proc.poll() is None:
            g.proc.kill()


def test_stopped_conversation():
    """Izin untuk file di luar proyek, pilihan yang diingat, lalu satu percakapan yang gagal (foldernya hilang): hanya
    percakapan itu yang berhenti, GUI dan percakapan lain tetap jalan, dan "Coba lagi" menyambungnya kembali."""
    prefs = e2e.APP_HOME / ".config" / "claude-code-mini" / "prefs.json"
    outside, other = OUT / "luar-gui", OUT / "proyek-pindah"
    for d in (outside, other, OUT / "proyek-disimpan"):
        shutil.rmtree(d, ignore_errors=True)
    outside.mkdir(), other.mkdir()
    (outside / "catatan.txt").write_text("ISI-LUAR-GUI\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=other, capture_output=True)
    g = Gui()

    def slot(sid):
        return next((s for s in g.api("slots").get("items", []) if s["id"] == sid), {})

    def until(cond, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.2)
        return False

    try:
        m = g.mark()
        g.api("send", {"text": f"[[read:{outside / 'catatan.txt'}]]"})
        ask = g.wait(is_type("ask", kind="permission"), 90, m)
        check("GS1 membaca file di luar proyek: kartu izin menyebut file-nya", "catatan.txt" in ask["body"], json.dumps(ask)[:400])
        g.api("answer", {"id": ask["id"], "value": "yes"})
        g.wait(is_type("assistant", html="DIBACA"), 60, m)
        g.turn_done(m)
        m = g.mark()
        g.api("send", {"text": "[[read:halo.py]]"})
        g.turn_done(m)
        check("GS2 membaca file proyek: tanpa kartu izin", not any(e["type"] == "ask" for e in g.events[m:]))

        for action, body in (("model", {"model": "sonnet"}), ("mode", {"mode": "default"}), ("effort", {"effort": "low"})):
            g.api(action, body)
        saved = {}

        def remembered():
            with contextlib.suppress(OSError, ValueError):
                saved.update(json.loads(prefs.read_text(encoding="utf-8")))
            return [saved.get(k) for k in ("model", "mode", "effort")] == ["sonnet", "default", "low"]
        check("GS3 model, mode, dan effort yang dipilih di GUI diingat", until(remembered), json.dumps(saved))

        if not e2e.WIN:  # Windows tidak mengizinkan folder yang sedang dipakai dipindah
            sid = g.api("spawn", {"project": str(other), "slot": "s1"}).get("slot")
            until(lambda: slot(sid) and not slot(sid).get("busy"))
            g.api("send", {"text": "[[say:dari-proyek-lain]]", "slot": sid})
            until(lambda: slot(sid).get("cost", "$0.0000") != "$0.0000" and not slot(sid)["busy"], 60)
            other.rename(OUT / "proyek-disimpan")
            g.api("send", {"text": "/clear", "slot": sid})
            stuck = until(lambda: slot(sid).get("stuck"), 60)
            status = next((e for e in reversed(g.replay(1.5, sid)) if e["type"] == "status"), {})
            check("GS4 folder satu percakapan hilang: hanya percakapan itu berhenti, dengan alasannya",
                  stuck and "sudah tidak ada" in slot(sid)["stuck"] and not slot("s1").get("stuck") and g.proc.poll() is None
                  and "sudah tidak ada" in status.get("stuck", ""), json.dumps([g.api("slots"), status], ensure_ascii=False)[:800])
            m = g.mark()
            g.api("send", {"text": "[[say:percakapan-satu-aman]]"})
            g.wait(is_type("assistant", html="percakapan-satu-aman"), 60, m)
            check("GS5 percakapan lain tetap menjawab", True)
            (OUT / "proyek-disimpan").rename(other)
            g.api("reopen", {"slot": sid})
            again = until(lambda: not slot(sid).get("stuck"), 30)
            g.api("send", {"text": "[[say:sudah-pulih]]", "slot": sid})
            html = ""

            def answered():
                nonlocal html
                html = json.dumps(g.replay(1.0, sid), ensure_ascii=False)
                return ">sudah-pulih<" in html
            check("GS6 'Coba lagi': percakapan itu jalan lagi", until(answered, 60) and again, html[-500:])
    except Exception as e:
        check("GS (exception)", False, str(e)[-1500:])
    finally:
        (OUT / "gui-stopped-out.txt").write_text("".join(g.out), encoding="utf-8")
        if g.proc.poll() is None:
            g.proc.kill()
        prefs.unlink(missing_ok=True)


def test_english():
    """Bahasa Inggris bawaan di GUI; menu bahasa (API "lang") mengganti semua teks ke Indonesia dan diingat."""
    cfg = e2e.APP_HOME / ".config" / "claude-code-mini" / "config.json"
    with contextlib.suppress(OSError):
        cfg.unlink()
    g = Gui(CCMINI_LANG=None)
    try:
        hello = g.wait(lambda e: e["type"] == "hello", 30)
        status, page = g.request("GET", "/?t=" + g.token)
        check("GE1 bawaan bahasa Inggris: hello lang=en, label mode Inggris, halaman lang=\"en\"",
              hello.get("lang") == "en" and set(hello.get("langs", {})) == {"en", "id"}
              and "ask before edits" in hello.get("modes", {}).get("default", "") and status == 200 and 'lang="en"' in page,
              json.dumps({k: hello.get(k) for k in ("lang", "langs", "modes")})[:400])
        n = g.mark()
        g.api("send", {"text": "[[say:english-gui]]"})
        done = g.wait(lambda e: e["type"] == "log" and "Done" in e.get("html", ""), 90, n)
        check("GE2 baris selesai berbahasa Inggris", "✓ Done" in done.get("html", "") and "english-gui" in json.dumps(g.events[n:], ensure_ascii=False),
              done.get("html", "")[:300])
        n = g.mark()
        r = g.api("lang", {"lang": "id"})
        ev = g.wait(lambda e: e["type"] == "lang", 20, n)
        saved = ""
        with contextlib.suppress(OSError, ValueError):
            saved = json.loads(cfg.read_text(encoding="utf-8")).get("language", "")
        bad = g.api("lang", {"lang": "klingon"})
        check("GE3 menu bahasa: semua teks dari server ikut Indonesia, pilihan disimpan, bahasa tak dikenal ditolak",
              r.get("ok") and ev.get("lang") == "id" and "tanya dulu" in ev.get("modes", {}).get("default", "")
              and ev.get("model_info") and saved == "id" and not bad.get("ok"), json.dumps([r, ev, saved, bad], ensure_ascii=False)[:600])
        n = g.mark()
        g.api("send", {"text": "[[say:sudah-indonesia]]"})
        done = g.turn_done(n)
        check("GE4 setelah ganti bahasa, giliran berikutnya berbahasa Indonesia", "✓ Selesai" in done.get("html", ""),
              done.get("html", "")[:300])
    except Exception as e:
        check("GE (exception)", False, str(e)[-1500:])
    finally:
        if g.proc.poll() is None:
            g.proc.kill()
        with contextlib.suppress(OSError):
            cfg.unlink()


def test_backup():
    """--backup on one computer, --restore on another one (its own home folder, the project in another place), and Claude
    goes on with the conversation there: the real engine reads the restored file."""
    old, new, zipped = OUT / "pc-old", OUT / "pc-new", OUT / "backup.zip"
    moved = OUT / "pc-new" / "code" / "project two"
    for d in (old, new):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    moved.mkdir(parents=True)
    zipped.unlink(missing_ok=True)
    home = "USERPROFILE" if e2e.WIN else "HOME"

    def run(folder, *args, say=""):
        r = subprocess.run([*APP, *args], env=env(CCMINI_LANG="en", **{home: str(folder)}), input=say.encode(), capture_output=True, timeout=120)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    g = None
    try:
        r = subprocess.run([*APP, str(REPO), "--model", "haiku", "-p", "[[say:first-answer]] my key is ghp_" + "a1B2" * 9], capture_output=True, timeout=120,
                           env=env(CCMINI_LANG="en", **{home: str(old)}), stdin=subprocess.DEVNULL)
        check("GB1 a conversation on the old computer", b"first-answer" in r.stdout, r.stdout.decode("utf-8", "replace")[-600:])
        code, out = run(old, "--backup", str(zipped))
        check("GB2 --backup works without a project or a question, and says what was removed", code == 0 and "1 conversations from 1 projects" in out
              and "keys or tokens inside conversations were removed" in out, out[-900:])
        code, out = run(new, "--restore", str(zipped), "--map", f"{REPO}={moved}")
        check("GB3 --restore without an answer changes nothing", code == 1 and "Nothing was changed" in out and not (new / ".claude").exists(), out[-900:])
        code, out = run(new, "--restore", str(zipped), "--map", f"{REPO}={moved}", say="y\n")
        check("GB4 --restore puts it back under the new folder", code == 0 and "1 conversations restored" in out, out[-900:])
        g = Gui(app=[*APP, str(moved)], environ=env(CCMINI_LANG="en", **{home: str(new)}), repo=False)
        items = g.api("sessions", {}).get("items", [])
        check("GB5 the new computer lists it", len(items) == 1 and "first-answer" in items[0]["title"], json.dumps(items)[:600])
        n = g.mark()
        g.api("send", {"text": "/resume " + items[0]["id"]})
        g.wait(lambda e: "first-answer" in json.dumps(e) and e["type"] in ("reply", "log", "answer", "md", "assistant"), 60, n)
        n = g.mark()
        g.api("send", {"text": "[[say:second-answer]]"})
        g.turn_done(n)
        last = [x for x in (OUT / "fakeapi.log").read_text(encoding="utf-8").splitlines() if "second-answer" in x][-1]
        there = "".join(f.read_text(encoding="utf-8") for f in (new / ".claude" / "projects").rglob("*.jsonl"))
        check("GB6 and Claude goes on with it: the old messages are sent along, and the key isn't there", "first-answer" in last
              and there.count("second-answer") >= 2 and "secret removed from the backup" in there and "ghp_" not in there, last[-1500:])
    except Exception as e:
        check("GB (exception)", False, str(e)[-1500:])
    finally:
        if g is not None and g.proc.poll() is None:
            g.proc.kill()


def test_host():
    """--host <address>: the page opens on that address and, for the window on this computer, on 127.0.0.1 too."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:  # this computer's own address (nothing is sent)
        try:
            s.connect(("10.255.255.255", 1))
        except OSError:
            print("     (GH1-GH3 skipped: no network address)", flush=True)
            return
        ip = s.getsockname()[0]
    g = None
    try:
        g = Gui("--host", ip, CCMINI_LANG="en", CCMINI_NO_QR="1")
        check("GH1 --host: the address for this computer opens (127.0.0.1)", g.request("GET", "/?t=" + g.token)[0] == 200)
        conn = http.client.HTTPConnection(ip, g.port, timeout=30)
        conn.request("GET", "/?t=" + g.token)
        check("GH2 --host: the address for the phone opens on the same port", conn.getresponse().status == 200)
        conn.close()
    except Exception as e:
        check("GH1 --host (exception)", False, str(e)[-600:])
    finally:
        if g is not None and g.proc.poll() is None:
            g.proc.kill()
    r = subprocess.run(APP + [str(REPO), "--gui", "--no-browser", "--host", "203.0.113.7"], env=env(CCMINI_LANG="en"), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    text = " ".join(r.stdout.decode("utf-8", "replace").split())
    check("GH3 --host with somebody else's address names this computer's own", r.returncode == 1 and "doesn't have that address" in text and ip in text, text[-300:])


LONG = 300  # questions: 1800 messages


def test_long():
    """A long conversation comes back whole, and a page that connects again gets only what it missed."""
    sid, sid2 = (save_conversation(long_turns(LONG), time.time() - 3600 * k) for k in (1, 2))
    try:  # this computer's own address, as a phone uses it (nothing is sent)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        ip = ""
    g = None

    def stream(host="127.0.0.1", query="", **headers):
        """The events up to "ready" and the ids of the lines, as one page gets them; the answer's encoding."""
        conn = http.client.HTTPConnection(host, g.port, timeout=30)
        conn.request("GET", f"/events?t={g.token}{query}", headers={k.replace("_", "-"): v for k, v in headers.items()})
        r, data = conn.getresponse(), b""
        encoding = r.getheader("Content-Encoding") or ""
        unpack = zlib.decompressobj(31) if encoding == "gzip" else None
        while b'"type": "ready"' not in data:  # it has to arrive although the answer goes on: nothing may wait in the packer
            chunk = r.read1(65536)
            if not chunk:
                break
            data += unpack.decompress(chunk) if unpack else chunk
        conn.close()
        lines = data.decode("utf-8", "replace").splitlines()
        return ([json.loads(x[6:]) for x in lines if x.startswith("data: ")], [x[4:] for x in lines if x.startswith("id: ")], encoding)

    try:
        g = Gui("--resume", sid, *(["--host", ip] if ip else []), CCMINI_LANG="en", CCMINI_NO_QR="1")
        whole, ids, encoding = stream()
        asked = [e["text"][:17] for e in whole if e["type"] == "user"]
        check("GL1 a conversation opened from the history is there from its first question on",
              asked == [f"Long question {i:03d}" for i in range(1, LONG + 1)] and encoding == "", f"{len(asked)} questions, from {asked[:1]}")
        numbered = [e for e in whole if e.get("seq")]
        check("GL2 every numbered event says its name (id), and hello how much follows",
              len(ids) == len(numbered) and all(i.endswith(":" + str(e["seq"])) for i, e in zip(ids, numbered, strict=True))
              and whole[0]["type"] == "hello" and whole[0]["resume"] is False and whole[0]["replay"] >= len(numbered), str((len(ids), len(numbered), whole[0].get("replay"))))
        for name, args in (("the page", {"query": "&after=" + ids[-4]}), ("the browser", {"Last_Event_ID": ids[-4]})):
            again, more, _ = stream(**args)
            check(f"GL3 connecting again ({name}): only what was missed", again[0]["resume"] is True and more[:3] == ids[-3:] and len(again) < 12,
                  str((again[0].get("resume"), len(again), more[:4])))
        check("GL4 up to date already: nothing is told twice", not [e for e in stream(query="&after=" + ids[-1])[0] if e.get("seq") and e["type"] == "user"])
        run, slot, last = ids[-1].split(":")
        for name, after in (("of an earlier run of the app", f"x{run}:{slot}:{last}"), ("of another conversation", f"{run}:{slot}9:{last}"),
                            ("from the future", f"{run}:{slot}:99999999"), ("that isn't one", f"{run}:{slot}:1e3")):
            other = stream(query="&after=" + after)[0]
            check(f"GL5 a name {name}: the whole conversation again", other[0]["resume"] is False and sum(e["type"] == "user" for e in other) == LONG)
        if ip:
            packed, _, encoding = stream(ip, Accept_Encoding="gzip, deflate")
            check("GL6 another device gets it packed, and at once", encoding == "gzip" and sum(e["type"] == "user" for e in packed) == LONG, encoding)
            check("GL7 ... unless its browser can't unpack", stream(ip)[2] == "" and stream(Accept_Encoding="gzip")[2] == "")
        before = len(g.events)
        g.api("send", {"text": "/resume " + sid2})
        g.wait(lambda e: e["type"] == "history_end", 60, before)
        new = g.events[before:]
        start = next(i for i, e in enumerate(new) if e["type"] == "reset")
        kinds = [e["type"] for e in new[start:]]
        check("GL8 opened while the page is there: it is told where the older conversation ends", new[start].get("history") is True
              and [e["text"][:17] for e in new[start:start + kinds.index("history_end")] if e["type"] == "user"] == asked, str(kinds[:6]))
        from_before = stream(query="&after=" + ids[-1])[0]
        check("GL9 a page that slept through that gets the new start too", from_before[0]["resume"] is True
              and any(e["type"] == "reset" for e in from_before) and sum(e["type"] == "user" for e in from_before) == LONG)
    except Exception as e:
        check("GL (exception)", False, repr(e)[-1500:])
    finally:
        if g is not None and g.proc.poll() is None:
            g.proc.kill()


# A command that shows whether it still runs: its file grows for two minutes. Python under the shell, like a real build.
BEAT = "import sys, time\nfor _ in range(400):\n    open(sys.argv[1], 'a').write('.')\n    time.sleep(0.3)\n"


def beat(name):
    """The command line; and beating(name) says whether it runs."""
    (REPO / "beat.py").write_text(BEAT, encoding="utf-8")
    return f"{Path(sys.executable).as_posix()} beat.py {name}.beat"


def beating(*names):
    def sizes():
        return [(REPO / f"{n}.beat").stat().st_size if (REPO / f"{n}.beat").exists() else 0 for n in names]
    before = sizes()
    time.sleep(1.5)
    return [now > old for old, now in zip(before, sizes(), strict=True)]


def test_follow_up_and_quit():
    """A message sent while Claude works stays in the conversation, and Quit ends the app with everything that runs in it."""
    g = Gui("--yolo")
    try:
        m = g.mark()
        g.api("send", {"text": "first request [[sleep:3:2]]"})
        g.wait(is_type("tool"), 60, m)
        time.sleep(0.5)
        g.api("send", {"text": "a follow-up [[say:both are done]]"})
        g.wait(is_type("assistant", text="both are done"), 60, m)
        g.turn_done(m)
        live = [e for e in g.events[m:] if e["type"] == "checkpoint"][-1]["uuid"]
        sid = g.api("slots")["items"][0]["session"]
        m = g.mark()
        g.api("send", {"text": "/clear"})
        g.wait(is_type("reset", kind="clear"), 30, m)
        m = g.mark()
        g.api("send", {"text": "/resume " + sid})
        g.wait(is_type("assistant", text="both are done"), 60, m)
        said = [e["text"].split(" [[")[0] for e in g.events[m:] if e["type"] in ("user", "assistant") and not e["text"].startswith("/")]
        check("GQ1 a message Claude read in the middle of its work is there again when the conversation is reopened, at its place",
              said == ["first request", "a follow-up", "both are done"], repr(said))
        m = g.mark()
        g.api("send", {"text": "/export talk.md"})
        g.wait(is_type("log", html="talk.md"), 30, m)
        found = g.api("search", {"q": "a follow-up"})
        check("GQ2 it is in the export and the search too", "a follow-up" in (REPO / "talk.md").read_text(encoding="utf-8")
              and sid in json.dumps(found), json.dumps(found)[:400])
        m = g.mark()
        g.api("send", {"text": "/edit " + live})
        ask = g.wait(is_type("ask"), 30, m)
        g.api("answer", {"id": ask["id"], "value": "keep"})
        back = g.wait(is_type("prefill"), 60, m)
        said = [e["text"].split(" [[")[0] for e in g.events[m:] if e["type"] in ("user", "assistant") and not e["text"].startswith("/")]
        check("GQ3 'Edit from here' on it goes back to before it", said == ["first request"] and back["text"].startswith("a follow-up")
              and not back.get("again"), repr(said) + g.logs(m)[-500:])

        slots = ["s1"] + [g.api("spawn", {})["slot"] for _ in range(4)]
        g.api("send", {"slot": slots[0], "text": f"[[sh:{beat('one')}]]"})
        g.api("send", {"slot": slots[1], "text": f"!{beat('two')}"})
        g.api("send", {"slot": slots[2], "text": f"[[bg:{beat('three')}]]"})
        g.api("send", {"slot": slots[3], "text": f"[[sh:{beat('four')}]]"})
        g.api("mode", {"slot": slots[4], "mode": "default"})
        g.api("send", {"slot": slots[4], "text": "[[sh:echo asked > asked.txt]]"})
        end = time.time() + 60
        while time.time() < end and not (all(beating("one", "two", "three", "four")) and g.api("slots")["items"][4]["asking"]):
            pass
        t0 = time.time()
        g.api("close", {"id": slots[3]})
        took = time.time() - t0
        runs = beating("one", "two", "three", "four")
        check("GQ4 closing a conversation stops its command, and only that one", runs == [True, True, True, False] and took < 15,
              f"{runs} {took:.1f}s")
        g.api("send", {"slot": slots[0], "text": "not read yet"})
        g.wait(lambda e: e["type"] == "status" and "not read yet" in e.get("pending", []), 10)
        t0, m = time.time(), g.mark()
        g.api("send", {"slot": slots[4], "text": "/exit"})
        code = g.proc.wait(60)
        took = time.time() - t0
        check("GQ5 Quit closes the app at once while Claude works, a !command runs and a question is open", code == 0 and took < 20
              and "Traceback" not in "".join(g.out), f"code={code} {took:.1f}s {''.join(g.out)[-600:]}")
        runs = beating("one", "two", "three")
        check("GQ6 and nothing goes on without it: Claude's command, the !command, the background task", runs == [False] * 3, repr(runs))
        kinds = [e["type"] for e in g.events[m:] if e["type"] in ("prefill", "bye")]
        check("GQ7 a message Claude hadn't read goes back to the message box", kinds == ["prefill", "bye"]
              and any(e.get("again") and e["text"] == "not read yet" for e in g.events[m:]), repr(kinds))
    except Exception as e:
        check("GQ (exception)", False, f"{type(e).__name__}: {e}"[-1500:] + "".join(g.out)[-600:])
    finally:
        (OUT / "gui-quit-events.json").write_text(json.dumps(g.events, ensure_ascii=False, indent=1), encoding="utf-8")
        if g.proc.poll() is None:
            g.proc.kill()


def test_ctrl_c():
    """Ctrl+C di terminal: GUI ditutup rapi (tanpa traceback), exit 0."""
    t = Term(APP + [str(REPO), "--model", "haiku", "--gui", "--no-browser", "--port", "0"], env=env(),
             log=str(OUT / "gui-ctrlc.raw"))
    try:
        t.wait(r"127\.0\.0\.1:\d+", timeout=60)
        time.sleep(2.0)
        t.key("C-c")
        ended = t.wait_exit(30)
        hist = t.history()
        check("G12 Ctrl+C di terminal menutup GUI dengan rapi", ended and t.exitstatus() == 0 and "Menutup GUI" in hist
              and "Traceback" not in hist, f"ended={ended} code={t.exitstatus()} {t.screen_text()[-600:]}")
    except Exception as e:
        check("G12 Ctrl+C di terminal menutup GUI dengan rapi", False, str(e)[-600:])
    finally:
        (OUT / "gui-ctrlc.txt").write_text(t.history(), encoding="utf-8")
        t.kill()


def main():
    make_repo()
    fake = start_fake()
    g = None
    try:
        g = Gui()
        test_security(g)
        test_flow(g)
    except Exception as e:
        check("GUI (exception)", False, str(e)[-1500:])
    finally:
        if g is not None:
            (OUT / "gui-events.json").write_text(json.dumps(g.events, ensure_ascii=False, indent=1), encoding="utf-8")
            (OUT / "gui-out.txt").write_text("".join(g.out), encoding="utf-8")
            if g.proc.poll() is None:
                g.proc.kill()
    try:
        test_jcode()
        test_jev()
        test_jcode2()
        test_extras()
        test_stopped_conversation()
        test_english()
        test_backup()
        test_host()
        test_long()
        test_follow_up_and_quit()
        test_ctrl_c()
    finally:
        fake.terminate()
    (OUT / "gui-results.txt").write_text("\n".join(e2e.results) + f"\nFAILS: {e2e.fails or 'none'}\n", encoding="utf-8")
    print("\nFAILS:", e2e.fails or "none", flush=True)
    sys.exit(1 if e2e.fails else 0)


if __name__ == "__main__":
    main()
