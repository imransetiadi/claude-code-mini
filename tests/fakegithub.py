"""A small stand-in for GitHub's release pages, for the installers, --update and the GUI's update button.

    site = FakeGitHub()                      # http://127.0.0.1:<port>
    site.publish("1.7.0", b"...")            # a release; the last one published is the newest
    env["CCMINI_GITHUB"] = site.url

`site.api = False` answers like GitHub's API after 60 questions in an hour (403); `site.damage` changes every download on its
way (a function from bytes to bytes)."""
import hashlib
import http.server
import json
import threading

APP = "claude-code-mini.py"


class FakeGitHub:
    def __init__(self) -> None:
        self.releases: dict[str, dict[str, bytes]] = {}
        self.api, self.damage, self.asked = True, None, []
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                site.asked.append(self.path)
                status, body, headers = site.answer(self.path)
                self.send_response(status)
                for k, v in {"Content-Length": str(len(body)), **headers}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def publish(self, version: str, app: bytes, sums: bool = True) -> None:
        self.releases.pop(version, None)
        self.releases[version] = {APP: app}
        if sums:
            self.releases[version]["SHA256SUMS"] = f"{hashlib.sha256(app).hexdigest()}  {APP}\n".encode()

    def answer(self, path: str) -> tuple[int, bytes, dict[str, str]]:
        parts = path.strip("/").split("/")
        newest = next(reversed(self.releases), "")
        if parts[:2] == ["api", "repos"]:  # /api/repos/<owner>/<repo>/releases/latest or .../tags/v1.7.0
            if not self.api:
                return 403, b'{"message": "API rate limit exceeded"}', {}
            version = newest if parts[-1] == "latest" else parts[-1].removeprefix("v")
            if version not in self.releases:
                return 404, b'{"message": "Not Found"}', {}
            assets = [{"name": n, "size": len(d), "digest": "sha256:" + hashlib.sha256(d).hexdigest()}
                      for n, d in self.releases[version].items()]
            return 200, json.dumps({"tag_name": f"v{version}", "assets": assets}).encode(), {"Content-Type": "application/json"}
        rest = parts[2:]  # /<owner>/<repo>/releases/…
        if rest == ["releases", "latest"]:
            return 302, b"", {"Location": f"/{parts[0]}/{parts[1]}/releases" + (f"/tag/v{newest}" if newest else "")}
        if rest[:1] == ["releases"] and (len(rest) == 1 or rest[1] == "tag"):
            return 200, b"<html>a page for people</html>", {"Content-Type": "text/html"}
        if rest[:3] == ["releases", "latest", "download"] and newest:
            return 302, b"", {"Location": f"/{parts[0]}/{parts[1]}/releases/download/v{newest}/{rest[-1]}"}
        if rest[:2] == ["releases", "download"]:
            data = self.releases.get(rest[2].removeprefix("v"), {}).get(rest[-1])
            if data is not None:
                return 200, self.damage(data) if self.damage and rest[-1] == APP else data, {"Content-Type": "application/octet-stream"}
        return 404, b"Not Found", {}
