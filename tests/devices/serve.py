import sys, os, re, subprocess, threading, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import e2e
from e2e import APP, REPO, env, make_repo, start_fake, OUT
make_repo()
git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
subprocess.run([*git, "add", "-A"], cwd=REPO, capture_output=True)
subprocess.run([*git, "commit", "-qm", "start"], cwd=REPO, capture_output=True)
fake = start_fake()
args = sys.argv[1:] or ["--host", "0.0.0.0"]
p = subprocess.Popen(APP + [str(REPO), "--model", "haiku", "--gui", "--no-browser", "--port", "0", *args],
    env=env(CCMINI_LANG="en", CCMINI_NO_UPDATE_CHECK="1", CCMINI_NO_QR="1"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
buf = ""
for raw in iter(p.stdout.readline, b""):
    s = raw.decode("utf-8", "replace"); buf += s; print(s, end="", flush=True)
    m = re.search(r"http://127\.0\.0\.1:(\d+)/\?t=([\w-]+)", buf)
    if m and not os.path.exists(OUT / "url.json"):
        (OUT / "url.json").write_text(json.dumps({"url": m.group(0), "port": int(m.group(1)), "token": m.group(2), "pid": p.pid, "file": str(REPO / "halo.py")}))
