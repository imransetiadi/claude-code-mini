"""A stand-in for Jev's API (POST /v1/systemone and GET /v1/models at TypeSafe), so tests need no key and no internet.

It refuses requests that don't have the documented shape (https://docs.typesafe.ai/api/system-one, checked 2026-12-24) and
answers by words in what it is asked about. The key decides what else happens: "wrong" in it = 401, "busy" = 429, "slow" =
an answer after 6 seconds, "odd" = an answer without probabilities.

    python tests/fakejev.py PORT LOGFILE      (or start_jev() from another test)"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

YES = {  # question -> words that make it a yes
    "destroys": ("rmtree", "rm -rf src", "FLUSH"), "publishes": ("npm publish", "docker push"), "leaks": ("@.env",),
    "weakens": ("ufw disable",), "hides": ("b64decode",), "waits": ("let me know", "kabari saya", "need your approval"),
}


def problem(body: dict) -> str:
    """What the real API would refuse with 422."""
    if set(body) != {"model", "state", "questions"} or not isinstance(body["state"], (str, dict, list)) or not body["questions"]:
        return "fields"
    for name, q in body["questions"].items():
        if q.get("type") != "noul" or not isinstance(q.get("instructions"), str) or set(q.get("criteria") or {}) != {"true", "false"}:
            return name
    return ""


class FakeJev(BaseHTTPRequestHandler):
    requests: list = []  # the bodies that came in
    log: Path | None = None

    def reply(self, status: int, data: dict) -> None:
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def refused(self) -> bool:
        key = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        code = 401 if not key or "wrong" in key else 429 if "busy" in key else 0
        if code:
            self.reply(code, {"detail": "no"})
        return bool(code)

    def do_GET(self):
        if self.path != "/v1/models":
            self.reply(404, {})
        elif not self.refused():
            self.reply(200, {"models": [{"name": "jev-latest", "description": "", "release_date": "2026-10-22"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        FakeJev.requests.append(body)
        if self.log:
            with self.log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(body) + "\n")
        if self.refused():
            return
        if self.path != "/v1/systemone" or problem(body):
            self.reply(422, {"detail": problem(body)})
            return
        key = self.headers["Authorization"]
        if "slow" in key:
            time.sleep(6)
        text = json.dumps(body["state"])
        answers = {name: {"type": "noul", "noul": 0.93 if any(w in text for w in YES.get(name, ())) else 0.04} for name in body["questions"]}
        if "odd" in key:
            answers = {name: {"type": "noul", "noul": "yes"} for name in answers}
        try:
            self.reply(200, {"model": body["model"], "answers": answers, "usage": {"input_tokens": 700, "output_tokens": 20}})
        except OSError:  # the app didn't wait for a slow answer
            pass

    def log_message(self, *a):
        pass


def start_jev(port: int = 0, log: Path | None = None) -> str:
    """Start it in this process; returns its address (for TYPESAFE_BASE_URL)."""
    FakeJev.log = log
    server = ThreadingHTTPServer(("127.0.0.1", port), FakeJev)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


if __name__ == "__main__":
    print(start_jev(int(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None), flush=True)
    threading.Event().wait()
