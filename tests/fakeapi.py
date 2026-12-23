"""Fake Anthropic Messages API untuk menguji claude-code-mini tanpa API key (jawaban deterministik).

Mesin Claude Code yang asli diarahkan ke sini lewat ANTHROPIC_BASE_URL. Skenario dipicu penanda di teks user
(penanda TERAKHIR yang dipakai, jadi pesan susulan di tengah giliran langsung mengambil alih):
  [[say:TEKS]]       jawab TEKS (\n di TEKS = baris baru)
  [[sh:CMD]]         1x tool shell (Bash kalau ada, kalau tidak PowerShell) dengan CMD, lalu jawab "SELESAI"
  [[ps:CMD]]         sama, tapi memakai tool PowerShell kalau tersedia
  [[bg:CMD]]         sama dengan sh, tapi CMD jalan di latar (run_in_background)
  [[sleep:N:K]]      K x tool shell "sleep N" (PowerShell: Start-Sleep -Seconds N), lalu jawab "SELESAI"
  [[read:PATH]]      tool Read PATH, lalu jawab "DIBACA"
  [[grep:PATH]]      tool Grep semua baris di PATH, lalu jawab "DICARI" (atau "TANPA GREP" kalau tool-nya tidak ada)
  [[fetch:URL]]      tool WebFetch URL, lalu jawab "DIBUKA" (atau "TANPA WEBFETCH" kalau tool-nya tidak ada)
  [[edit:PATH|LAMA|BARU]]  Read PATH, lalu Edit (LAMA -> BARU), lalu jawab "SELESAI"
  [[plan:TEKS]]      ExitPlanMode dengan rencana TEKS (di plan mode), lalu jawab "SELESAI"
  [[readatt:]]       tool Read untuk lampiran pertama di pesan ("- PATH" di bawah baris "📎 Lampiran dari user" / "📎 Attachments from the user"),
                     lalu jawab "DIBACA"; tanpa lampiran: "TANPA LAMPIRAN"
  [[ask:Q|A|B||*Q2|C|D]]  AskUserQuestion: pertanyaan dipisah "||", pilihannya "|", awalan * = boleh pilih banyak;
                     lalu jawab "JAWABAN: " + isi tool_result-nya (jadi tes melihat jawaban yang sampai ke Claude)
  [[limit:KODE:DETIK]]  ditolak karena batas pemakaian (KODE 429 = rate limit, 400 = batas pemakaian bulanan
                     "regain access on ...") sampai DETIK detik sejak permintaan pertama dengan penanda ini;
                     sesudahnya (mis. setelah "lanjutkan") dijawab "LANJUT OK"
  [[err:KODE]]       ditolak dengan salah satu error API di ERRORS, mis. 401 (key salah) atau credit (saldo habis)
  [[drop:N]]         koneksi diputus tanpa jawaban untuk N permintaan pertama dengan penanda ini, lalu jawab "TERSAMBUNG LAGI"
  (tanpa penanda)    jawab "OK"

Mode skrip (untuk demo/screenshot, lihat tests/screenshots.py): FAKEAPI_SCRIPT=<file.json> berisi daftar
  {"match": "potongan pesan user", "steps": [{"tool": "Read", "input": {...}}, {"text": "jawaban"}, ...]}
Pesan user tanpa penanda dicocokkan dengan "match"; langkah ke-N dipakai setelah N tool dipanggil. Langkah boleh
punya "delay": detik menunggu sebelum menjawab (supaya ada waktu mengirim pesan susulan di tengah giliran), "think": isi
blok berpikir, dan "say": teks sebelum tool-nya; keduanya dikirim lebih dulu di balasan yang sama.

Jalankan: python fakeapi.py PORT LOGFILE
"""
import json
import os
import re
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MARK = re.compile(r"\[\[(say|sh|bg|ps|sleep|read|grep|fetch|readatt|edit|plan|ask|limit|err|drop):(.*?)\]\]", re.S)
# [[err:KODE]] -> HTTP status, type, message, error code. The shapes are the ones Anthropic documents (checked 2026-12-22):
# https://platform.claude.com/docs/en/api/errors and /api/rate-limits (spend, own, workspace), and
# /manage-claude/api-and-data-retention (retention). "credit" and "grant" aren't on those pages; they are what the API answers.
ERRORS = {
    "401": (401, "authentication_error", "invalid x-api-key"),
    "402": (402, "billing_error", "There's an issue with your billing or payment information."),
    "credit": (400, "invalid_request_error", "Your credit balance is too low to access the Anthropic API. Please go to "
                                             "Plans & Billing to upgrade or purchase credits."),
    "403": (403, "permission_error", "Your API key does not have permission to use the specified resource."),
    "grant": (403, "permission_error", "Access to this model requires an access grant your request does not have."),
    "404": (404, "not_found_error", "model: model-tes"),
    "retention": (400, "invalid_request_error", "In order to access this model, your organization or workspace must have data "
                                                "retention enabled."),
    "spend": (429, "rate_limit_error", "You have reached your API usage limits: your organization has crossed its monthly API "
                                       "usage threshold, set based on your organization's API tier. You will regain access on "
                                       "2099-01-01 at 00:00 UTC.", "enforced_spend_limit_reached"),
    "own": (400, "invalid_request_error", "You have reached your specified API usage limits. You will regain access on "
                                          "2099-01-01 at 00:00 UTC."),
    "workspace": (400, "invalid_request_error", "You have reached your specified workspace API usage limits. You will regain "
                                                "access on 2099-01-01 at 00:00 UTC."),
}
LOG_LOCK = threading.Lock()
SEQ = [0]
DROPPED: dict = {}  # penanda [[drop:N]] -> berapa kali koneksinya sudah diputus
LIMITED: dict = {}  # penanda [[limit:...]] -> waktu reset (ditolak sampai waktu itu lewat)
RUN = os.urandom(3).hex()  # ID unik per proses: restart server tiruan tidak membuat ID tool bentrok di percakapan lama


def log(path, entry):
    with LOG_LOCK:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def texts_of(msg):
    c = msg.get("content")
    if isinstance(c, str):
        return [c]
    out = []
    for b in c or []:
        if isinstance(b, dict) and b.get("type") == "text":
            out.append(b.get("text", ""))
    return out


def tool_uses_of(msg):
    c = msg.get("content")
    if not isinstance(c, list):
        return []
    return [b for b in c if isinstance(b, dict) and b.get("type") == "tool_use"]


def all_texts(body):
    sysp = body.get("system")
    out = [sysp] if isinstance(sysp, str) else [b.get("text", "") for b in sysp or [] if isinstance(b, dict)]
    for m in body.get("messages") or []:
        out += texts_of(m)
    return out


def last_tool_result(msgs):
    """Teks tool_result terakhir (jawaban AskUserQuestion yang dikirim mesin ke model)."""
    for m in reversed(msgs):
        c = m.get("content")
        if m.get("role") != "user" or not isinstance(c, list):
            continue
        for b in reversed(c):
            if isinstance(b, dict) and b.get("type") == "tool_result":
                v = b.get("content")
                if isinstance(v, list):
                    v = " ".join(x.get("text", "") for x in v if isinstance(x, dict))
                return ("ERROR " if b.get("is_error") else "") + str(v or "")
    return ""


def ask_input(arg):
    qs = []
    for part in arg.split("||"):
        q, *opts = part.split("|")
        multi = q.startswith("*")
        q = q.lstrip("*")
        qs.append({"question": q, "header": q[:12], "multiSelect": multi,
                   "options": [{"label": o, "description": f"pilihan {o}"} for o in opts]})
    return {"questions": qs}


def plan_path(body):
    """Lokasi file rencana yang diberikan Claude Code di prompt plan mode."""
    for text in reversed(all_texts(body)):
        m = re.search(r"(?:create your plan at|plan file already exists at) (\S+?\.md)", text)
        if m:
            return m.group(1)
    return None


SCRIPT = []
if os.environ.get("FAKEAPI_SCRIPT"):
    with open(os.environ["FAKEAPI_SCRIPT"], encoding="utf-8") as _f:
        SCRIPT = json.load(_f)
WAIT = threading.local()  # jeda sebelum menjawab (mode skrip), per permintaan


def scripted(msgs):
    """Mode skrip: cari pesan user terakhir yang cocok dengan salah satu "match", lalu ambil langkah berikutnya."""
    for i in range(len(msgs) - 1, -1, -1):
        if msgs[i].get("role") not in ("user", "system"):
            continue
        text = "\n".join(texts_of(msgs[i]))
        for entry in SCRIPT:
            if entry["match"] in text:
                done = sum(len(tool_uses_of(m)) for m in msgs[i + 1:] if m.get("role") == "assistant")
                step = entry["steps"][min(done, len(entry["steps"]) - 1)]
                WAIT.seconds = float(step.get("delay") or 0)
                WAIT.first = ([{"type": "thinking", "thinking": step["think"], "signature": "ZmFrZQ=="}] if step.get("think") else []) + \
                    ([{"type": "text", "text": step["say"]}] if step.get("say") else [])
                if "tool" in step:
                    return ("tool", step["tool"], step.get("input") or {})
                return ("text", step.get("text", "OK"))
    return None


def decide(body):
    """-> ("text", str) | ("tool", name, input)"""
    tools = [t.get("name") for t in body.get("tools") or [] if isinstance(t, dict)]
    msgs = body.get("messages") or []
    WAIT.seconds = 0.0
    # cari penanda terakhir di pesan user (pesan susulan di tengah giliran dikirim mesin sebagai pesan role "system")
    where, mark = None, None
    for i in range(len(msgs) - 1, -1, -1):
        if msgs[i].get("role") not in ("user", "system"):
            continue
        found = []
        for t in texts_of(msgs[i]):
            found += MARK.findall(t)
        if found:
            where, mark = i, found[-1]
            break
    if mark is None:
        return (scripted(msgs) if SCRIPT else None) or ("text", "OK")
    kind, arg = mark
    done = sum(len(tool_uses_of(m)) for m in msgs[where + 1:] if m.get("role") == "assistant")
    shell = "Bash" if "Bash" in tools else ("PowerShell" if "PowerShell" in tools else None)
    if kind == "limit":
        code, _, secs = arg.partition(":")
        reset = LIMITED.setdefault(arg, time.time() + float(secs or 60))
        if time.time() >= reset:
            return ("text", "LANJUT OK")
        return ("limit", int(code or 429), reset)
    if kind == "err":
        return ("err", arg)
    if kind == "drop":
        DROPPED[arg] = DROPPED.get(arg, 0) + 1
        return ("drop",) if DROPPED[arg] <= int(arg.split(":")[0]) else ("text", "TERSAMBUNG LAGI")
    if kind == "say":
        return ("text", arg.replace("\\n", "\n"))  # \n = baris baru (mis. untuk blok kode)
    if kind in ("sh", "ps", "bg"):
        tool = "PowerShell" if kind == "ps" and "PowerShell" in tools else shell
        if done == 0 and tool:
            return ("tool", tool, {"command": arg, "description": "Perintah tes", **({"run_in_background": True} if kind == "bg" else {})})
        return ("text", "SELESAI")
    if kind == "sleep":
        n, _, k = arg.partition(":")
        k = int(k or 1)
        if done < k and shell:
            cmd = f"sleep {n}" if shell == "Bash" else f"Start-Sleep -Seconds {n}"
            return ("tool", shell, {"command": cmd, "description": f"Tidur {n} detik ({done + 1} dari {k})"})
        return ("text", "SELESAI")
    if kind == "read":
        if done == 0 and "Read" in tools:
            return ("tool", "Read", {"file_path": arg})
        return ("text", "DIBACA")
    if kind in ("grep", "fetch"):
        tool, inp, answer = (("Grep", {"pattern": ".", "path": arg, "output_mode": "content"}, "DICARI") if kind == "grep"
                             else ("WebFetch", {"url": arg, "prompt": "isi halaman"}, "DIBUKA"))
        used = [b.get("name") for m in msgs[where + 1:] if m.get("role") == "assistant" for b in tool_uses_of(m)]
        if tool in used:
            return ("text", answer)
        if tool in tools:
            return ("tool", tool, inp)
        if "ToolSearch" in tools and "ToolSearch" not in used:  # tool tertunda, seperti AskUserQuestion
            return ("tool", "ToolSearch", {"query": f"select:{tool}", "max_results": 1})
        return ("text", f"TANPA {tool.upper()}")
    if kind == "readatt":
        text = "\n".join(texts_of(msgs[where]))
        m = re.search(r"📎 (?:Lampiran dari user|Attachments from the user)[^\n]*\n- (.+?)(?: \((?:gambar|image)\))?\s*(?:\n|$)", text)
        if not m:
            return ("text", "TANPA LAMPIRAN")
        if done == 0 and "Read" in tools:
            return ("tool", "Read", {"file_path": m.group(1).strip()})
        return ("text", "DIBACA")
    if kind == "edit":
        path, old, new = (arg.split("|") + ["", ""])[:3]
        if done == 0:
            return ("tool", "Read", {"file_path": path})
        if done == 1:
            return ("tool", "Edit", {"file_path": path, "old_string": old, "new_string": new})
        return ("text", "SELESAI")
    if kind == "plan":  # seperti model sungguhan: tulis file rencana, muat ExitPlanMode (tool tertunda), lalu panggil
        used = [b.get("name") for m in msgs[where + 1:] if m.get("role") == "assistant" for b in tool_uses_of(m)]
        if "ExitPlanMode" in used:
            return ("text", "SELESAI")
        path = plan_path(body)
        if path and "Write" not in used and "Write" in tools:
            return ("tool", "Write", {"file_path": path, "content": arg.replace("\\n", "\n") + "\n"})
        if "ExitPlanMode" in tools:
            return ("tool", "ExitPlanMode", {"plan": arg.replace("\\n", "\n")})
        if "ToolSearch" in tools and "ToolSearch" not in used:
            return ("tool", "ToolSearch", {"query": "select:ExitPlanMode", "max_results": 1})
        return ("text", "SELESAI")
    if kind == "ask":  # AskUserQuestion bisa berupa tool tertunda (dimuat lewat ToolSearch), seperti ExitPlanMode
        used = [b.get("name") for m in msgs[where + 1:] if m.get("role") == "assistant" for b in tool_uses_of(m)]
        if "AskUserQuestion" in used:
            return ("text", "JAWABAN: " + last_tool_result(msgs)[:1500])
        if "AskUserQuestion" in tools:
            return ("tool", "AskUserQuestion", ask_input(arg))
        if "ToolSearch" in tools and "ToolSearch" not in used:
            return ("tool", "ToolSearch", {"query": "select:AskUserQuestion", "max_results": 1})
        return ("text", "TIDAK ADA AskUserQuestion")
    return ("text", "OK")


def sse(handler, event, data):
    handler.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
    handler.wfile.flush()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    logfile = "fakeapi.log"

    def log_message(self, fmt, *args):  # stdout bersih
        pass

    def _body(self):
        n = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return {}

    def _json(self, code, obj, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.send_header("request-id", "req_fake")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        log(self.logfile, {"method": "GET", "path": self.path})
        if self.path.split("?")[0].endswith("/v1/models"):  # cek API key oleh installer: hanya key tes yang diterima
            if (self.headers.get("x-api-key") or "").startswith("sk-ant-fake"):
                return self._json(200, {"data": [{"type": "model", "id": "claude-haiku-5-5"}], "has_more": False})
            return self._json(401, {"type": "error", "error": {"type": "authentication_error",
                                                              "message": "invalid x-api-key"}})
        self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": "fake"}})

    def do_HEAD(self):
        log(self.logfile, {"method": "HEAD", "path": self.path})
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        body = self._body()
        path = self.path.split("?")[0]
        if path.endswith("/count_tokens"):
            log(self.logfile, {"method": "POST", "path": self.path, "count_tokens": True})
            return self._json(200, {"input_tokens": 2000})
        if not path.endswith("/v1/messages"):
            log(self.logfile, {"method": "POST", "path": self.path})
            return self._json(404, {"type": "error", "error": {"type": "not_found_error", "message": "fake"}})
        SEQ[0] += 1
        seq = SEQ[0]
        decision = decide(body)
        if getattr(WAIT, "seconds", 0):
            time.sleep(WAIT.seconds)
        last_user = next((m for m in reversed(body.get("messages") or []) if m.get("role") == "user"), {})
        log(self.logfile, {
            "seq": seq, "path": self.path, "model": body.get("model"), "stream": body.get("stream"),
            "tools": [t.get("name") for t in body.get("tools") or [] if isinstance(t, dict)][:60],
            "n_messages": len(body.get("messages") or []), "max_tokens": body.get("max_tokens"),
            "system_head": (json.dumps(body.get("system"))[:300] if body.get("system") else None),
            "plan_prompt": "This app shows your task list" in json.dumps(body.get("system")),  # 59_plan.py: when to make a plan
            "last_user": json.dumps(last_user.get("content"), ensure_ascii=False)[-600:],
            "tail": [(m.get("role"), json.dumps(m.get("content"), ensure_ascii=False)[-260:])
                     for m in (body.get("messages") or [])[-4:]],
            "decision": decision,
            "key_tail": (self.headers.get("x-api-key") or "")[-6:],  # tes --set-key: key mana yang dipakai
            "effort": (body.get("output_config") or {}).get("effort"),  # tes pilihan effort
        })
        with open(self.logfile + ".last", "w", encoding="utf-8") as f:  # the whole last request (tests/move.py)
            json.dump(body, f)
        if decision[0] == "drop":  # seperti internet yang putus: koneksi ditutup tanpa satu byte pun
            self.close_connection = True
            return self.connection.close()
        if decision[0] == "limit":
            return self._limit(decision[1], decision[2])
        if decision[0] == "err":
            status, etype, msg, *code = ERRORS[decision[1]]
            error = {"type": etype, "message": msg, **({"details": {"error_code": code[0]}} if code else {})}
            # x-should-retry: without it the engine tries a 429 again for three minutes
            return self._json(status, {"type": "error", "error": error, "request_id": "req_fake"}, {"x-should-retry": "false"})
        model = body.get("model") or "claude-haiku-5-5"
        msg_id = f"msg_fake{RUN}{seq:04d}"
        if decision[0] == "text":
            content = [{"type": "text", "text": decision[1]}]
            stop = "end_turn"
        else:
            content = [{"type": "tool_use", "id": f"toolu_fake{RUN}{seq:04d}", "name": decision[1], "input": decision[2]}]
            stop = "tool_use"
        content = getattr(WAIT, "first", []) + content
        WAIT.first = []
        # cukup besar supaya biaya per giliran terlihat di tampilan 4 desimal (± $0.002)
        usage = {"input_tokens": 12000, "output_tokens": 1200, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
        if not body.get("stream"):
            return self._json(200, {"id": msg_id, "type": "message", "role": "assistant", "model": model,
                                    "content": content, "stop_reason": stop, "stop_sequence": None, "usage": usage})
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-cache")
        self.send_header("request-id", "req_fake")
        self.end_headers()
        sse(self, "message_start", {"type": "message_start", "message": {
            "id": msg_id, "type": "message", "role": "assistant", "model": model, "content": [],
            "stop_reason": None, "stop_sequence": None, "usage": {**usage, "output_tokens": 1}}})
        for n, block in enumerate(content):
            if block["type"] == "text":
                empty, field, text = {"type": "text", "text": ""}, "text", block["text"]
            elif block["type"] == "thinking":
                empty, field, text = {"type": "thinking", "thinking": "", "signature": ""}, "thinking", block["thinking"]
            else:
                empty, field, text = {"type": "tool_use", "id": block["id"], "name": block["name"], "input": {}}, "", json.dumps(block["input"])
            sse(self, "content_block_start", {"type": "content_block_start", "index": n, "content_block": empty})
            for i in range(0, len(text), 24 if field else len(text)):
                delta = {"type": field + "_delta", field: text[i:i + 24]} if field else {"type": "input_json_delta", "partial_json": text}
                sse(self, "content_block_delta", {"type": "content_block_delta", "index": n, "delta": delta})
                if field:
                    time.sleep(0.02)
            if block["type"] == "thinking":
                sse(self, "content_block_delta", {"type": "content_block_delta", "index": n,
                                                  "delta": {"type": "signature_delta", "signature": block["signature"]}})
            sse(self, "content_block_stop", {"type": "content_block_stop", "index": n})
        sse(self, "message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                    "usage": {"output_tokens": 1200}})
        sse(self, "message_stop", {"type": "message_stop"})


    def _limit(self, code, reset):
        secs = max(1, int(reset - time.time()))
        if code == 429:
            msg = "This request would exceed the rate limit for your organization of 50,000 input tokens per minute."
            body = {"type": "error", "error": {"type": "rate_limit_error", "message": msg}}
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(reset))
            headers = {"retry-after": str(int(secs)), "anthropic-ratelimit-input-tokens-reset": stamp,
                       "x-should-retry": "false"}
        else:
            when = time.strftime("%Y-%m-%d at %H:%M UTC", time.gmtime(reset + 59))
            body = {"type": "error", "error": {"type": "invalid_request_error", "message":
                    f"You have reached your specified API usage limits. You will regain access on {when}."}}
            headers = {}
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("request-id", "req_fake")
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(ThreadingHTTPServer):
    def server_bind(self):
        """Without http.server's search for this computer's full name: on a Mac that takes seconds and makes macOS ask
        "Allow Python to find devices on local networks?"."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    Handler.logfile = sys.argv[2] if len(sys.argv) > 2 else "fakeapi.log"
    srv = Server(("127.0.0.1", port), Handler)
    print(f"fakeapi listening on {port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
