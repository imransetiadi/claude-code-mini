"""Real Safari through safaridriver: `safari.py mac` = Safari on this Mac, `safari.py ios` = Mobile Safari in the Simulator."""
import json, os, subprocess, sys, time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.safari.options import Options
IOS, OUT, SHOTS = sys.argv[1] == "ios", Path(os.environ["CCMINI_OUT"]), Path(os.environ["SHOTS"])
OUT.mkdir(parents=True, exist_ok=True); SHOTS.mkdir(exist_ok=True)
srv = subprocess.Popen([sys.executable, str(Path(__file__).with_name("serve.py")), "--host", "0.0.0.0"], stdout=open(SHOTS / f"serve-{sys.argv[1]}.log", "w"), stderr=subprocess.STDOUT)
for _ in range(90):
    if (OUT / "url.json").exists(): break
    time.sleep(1)
time.sleep(3); info = json.loads((OUT / "url.json").read_text())
opt = Options()
if IOS:
    opt.set_capability("platformName", "iOS"); opt.set_capability("safari:useSimulator", True); opt.set_capability("safari:deviceType", "iPhone")
    if os.environ.get("UDID"): opt.set_capability("safari:deviceUDID", os.environ["UDID"])
if IOS: subprocess.run(["xcrun", "simctl", "openurl", os.environ["UDID"], "http://127.0.0.1:1/"], capture_output=True); time.sleep(60)
for left in (3, 2, 1, 0):  # the first start of Safari in a cold simulator takes longer than the driver waits
    try: d = webdriver.Safari(options=opt); break
    except Exception as e:
        print("no session yet", left, str(e)[:120], flush=True); time.sleep(20)
        if not left: raise
d.set_script_timeout(60)
print("capabilities", {k: v for k, v in d.capabilities.items() if "ersion" in k or "ame" in k})
n = 0
def shot(name):
    global n; n += 1; f = str(SHOTS / f"{sys.argv[1]}-{n:02d}-{name}.png")
    if IOS: subprocess.run(["xcrun", "simctl", "io", os.environ.get("UDID") or "booted", "screenshot", f], capture_output=True)
    else: subprocess.run(['screencapture', '-x', f])
VIEW = """const v=visualViewport,i=document.getElementById('input').getBoundingClientRect(),h=document.querySelector('header').getBoundingClientRect(),a=document.activeElement;
return JSON.stringify({inner:[innerWidth,innerHeight],visual:[Math.round(v.width),Math.round(v.height),'top '+Math.round(v.offsetTop),'scale '+v.scale.toFixed(2)],scrollY:Math.round(scrollY),body:Math.round(document.body.getBoundingClientRect().height),input:[Math.round(i.top),Math.round(i.bottom)],header:[Math.round(h.top),Math.round(h.bottom)],focus:a.tagName+'#'+a.id,wide:document.documentElement.scrollWidth-document.documentElement.clientWidth})"""
def view(what): print(what, d.execute_script(VIEW), flush=True)
def wait(js, sec=40):
    end = time.time() + sec
    while time.time() < end:
        if d.execute_script("return !!(" + js + ")"): return True
        time.sleep(0.3)
    print("TIMEOUT", js, flush=True); shot("timeout"); why(); return False
def why():
    print("   page:", d.execute_script("return JSON.stringify([document.visibilityState,document.hasFocus(),document.getElementById('conn').textContent,document.getElementById('working').hidden,document.getElementById('working').innerText,document.getElementById('errtext').textContent,document.getElementById('chat').innerText.slice(-300),document.getElementById('input').value.slice(0,80)])"), flush=True)
    for f in ("fakeapi.log", "fakeapi.err"):
        t = (OUT / f).read_text().splitlines() if (OUT / f).exists() else ["(none)"]; print("  ", f, len(t), [x[:200] for x in t[-4:]], flush=True)
    for f in sorted(OUT.glob("home/.local/share/claude-code-mini/logs/*.log")): print("  ", f.name, f.read_text()[-1500:], flush=True)
    print("   serve:", (SHOTS / f"serve-{sys.argv[1]}.log").read_text()[-600:], flush=True)
class Tap:  # the bubble with a Safari tip covers the Send button in the simulator, and real taps take a minute there
    def __init__(self, css): self.css = css
    def click(self): d.execute_script("const e=document.querySelector(arguments[0]);e.focus();e.click()", self.css)
def el(css): return Tap(css) if IOS else d.find_element(By.CSS_SELECTOR, css)
def step(name, f):
    try: f()
    except Exception as e:
        print("FAIL", name, type(e).__name__, str(e)[:300], flush=True)
        try: shot("fail-" + name)
        except Exception as x: print("no screenshot", type(x).__name__)
if not IOS:
    d.get("data:text/html,<body style='background:gold'><h1>a plain page</h1>"); time.sleep(2); shot("plain-page")
d.get(info["url"]); wait("document.getElementById('conn').classList.length==0&&/connected|terhubung/.test(document.getElementById('conn').textContent)"); time.sleep(1)
d.execute_script("localStorage.setItem('ccmini.notify','0');window.__err=[];addEventListener('error',e=>__err.push(e.message))")
print("speech", d.execute_script("return [typeof SpeechRecognition,typeof webkitSpeechRecognition,'mic hidden '+document.getElementById('mic').hidden,'secure '+isSecureContext,typeof Notification,navigator.platform,String(matchMedia('(pointer:coarse)').matches)].join()"))
view("start"); shot("start")
def frames(): return d.execute_async_script("const done=arguments[0],t=performance.now();let n=0;const f=()=>{n++;if(performance.now()-t<1000)requestAnimationFrame(f);else done(n)};requestAnimationFrame(f);setTimeout(()=>done('only '+n),4000)")
def look():
    css = "const s=document.createElement('style');s.id='x'+arguments[0].length;s.textContent=arguments[0];document.head.append(s)"
    print("look", d.execute_script("const c=getComputedStyle(document.body);return JSON.stringify([document.visibilityState,document.hasFocus(),c.backgroundColor,c.backgroundImage.slice(0,80),document.documentElement.dataset.theme,document.documentElement.dataset.fx,devicePixelRatio,innerWidth,innerHeight])"), "frames in a second", frames(), flush=True)
    d.execute_script(css, "*,*::before,*::after{animation:none!important;transition:none!important}"); time.sleep(2); shot("look-no-animation")
    d.execute_script(css, "*,*::before,*::after{backdrop-filter:none!important;-webkit-backdrop-filter:none!important;filter:none!important;mask:none!important;-webkit-mask:none!important}"); time.sleep(2); shot("look-no-filters")
    d.execute_script("delete document.documentElement.dataset.fx"); time.sleep(2); shot("look-no-neon")
    d.execute_script("document.body.innerHTML='<h1 style=color:red>only this</h1>'"); time.sleep(2); shot("look-only-heading")
    d.get(info["url"]); time.sleep(4); d.set_window_size(1000, 650); time.sleep(2); shot("look-again-resized"); d.save_screenshot(str(SHOTS / "mac-00-from-the-driver.png"))
    subprocess.run(["osascript", "-e", 'tell application "Safari" to activate']); time.sleep(2); shot("look-activated")
def fill(css, text):
    if IOS: d.execute_script("const e=document.querySelector(arguments[0]);e.focus();e.value=arguments[1];e.dispatchEvent(new Event('input',{bubbles:true}))", css, text)
    else: el(css).send_keys(text)
def send(text): fill("#input", text); el("#send").click()
def one():
    el("#input").click(); time.sleep(2); view("message box tapped"); shot("keyboard")
    fill("#input", "[[say:Hello **world**]]"); time.sleep(1); view("typed"); shot("typed"); el("#send").click()
    wait("[...document.querySelectorAll('.reply .md')].some(x=>/Hello world/.test(x.textContent))"); wait("document.getElementById('working').hidden"); time.sleep(1); view("answered"); shot("answered")
step("say", one)
def two():
    send("[[sh:python3 -c 'print(6*7)' && echo a-long-command-that-has-to-wrap-on-a-small-screen]]"); wait("document.querySelector('.ask:not(.done)')"); time.sleep(2); view("permission"); shot("permission")
    el(".ask:not(.done) .opts button[data-value=no]").click(); time.sleep(2); view("reason field"); shot("reason")
    fill(".ask:not(.done) .reason input", "not now"); el(".ask:not(.done) .reason button").click(); wait("document.getElementById('working').hidden"); time.sleep(1); view("after the answer"); shot("after-reason")
step("permission", two)
def three():
    lines = "\\n".join(f"- line {i}" for i in range(50)); send(f"[[say:{lines}]]"); wait("[...document.querySelectorAll('.reply .md')].some(x=>/line 49/.test(x.textContent))"); wait("document.getElementById('working').hidden"); time.sleep(1); view("long answer"); shot("long")
    el("#input").click(); time.sleep(2); view("long answer with keyboard"); shot("long-keyboard")
    d.execute_script("document.activeElement.blur()"); time.sleep(2); view("keyboard closed"); shot("keyboard-closed")
step("long", three)
def four():
    (None if d.execute_script("return document.body.classList.contains('side-open')") else el("#sidetoggle").click()); time.sleep(1.5); shot("history"); el("#sesssearch").click(); time.sleep(2); view("history search"); shot("history-search")
    d.execute_script("document.activeElement.blur()"); time.sleep(1); view("after search"); (el("#sidehide").click() if IOS else None)
    time.sleep(1); el("#gitbtn").click(); time.sleep(2); shot("changes"); el("#chgclose").click(); time.sleep(1); el("#morebtn").click(); time.sleep(1); shot("more"); el("#morebtn").click()
    el("#setbtn").click(); time.sleep(1); shot("settings"); el("#setbtn").click()
step("panels", four)
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAYAAACNMs+9AAAAFUlEQVR42mP8z8BQz0AEYBxVSF+FABJADveWkH6oAAAAAElFTkSuQmCC"
def chips(): return d.execute_script("return document.getElementById('chips').innerText")
def five():
    if not IOS:
        import base64; png = Path.home() / "Downloads" / "red.png"; png.parent.mkdir(exist_ok=True); png.write_bytes(base64.b64decode(PNG))
        d.execute_script("document.getElementById('fileinput').hidden=false"); el("#fileinput").send_keys(str(png)); d.execute_script("document.getElementById('fileinput').hidden=true"); time.sleep(3)
        print("chosen by the driver:", repr(chips()), flush=True); d.execute_script("document.querySelectorAll('#chips button').forEach(b=>b.click())")
    d.execute_script("const b=Uint8Array.from(atob(arguments[0]),c=>c.charCodeAt(0));const dt=new DataTransfer();dt.items.add(new File([b],'foto.png',{type:'image/png'}));const f=document.getElementById('fileinput');f.files=dt.files;f.dispatchEvent(new Event('change'))", PNG)
    time.sleep(3); print("made in the page:", repr(chips()), flush=True); shot("attached"); send("[[readatt:]]"); wait("[...document.querySelectorAll('.reply .md')].some(x=>/DIBACA/.test(x.textContent))", 20); time.sleep(1); shot("attachment-read")
step("attach", five)
print("errors", d.execute_script("return JSON.stringify(window.__err)"))
if IOS:
    def six():
        dev = os.environ["UDID"]; subprocess.run(["xcrun", "simctl", "launch", dev, "com.apple.Preferences"], capture_output=True); time.sleep(25)
        subprocess.run([sys.executable, "-c", "import sys,json,urllib.request as u;i=json.load(open(sys.argv[1]));u.urlopen(u.Request('http://127.0.0.1:%d/api/send'%i['port'],json.dumps({'text':'[[say:written while away]]'}).encode(),{'Content-Type':'application/json','X-CCMini-Token':i['token']})).read()", str(OUT / "url.json")]); time.sleep(5)
        subprocess.run(["xcrun", "simctl", "launch", dev, "com.apple.mobilesafari"], capture_output=True); t = time.time()
        ok = wait("[...document.querySelectorAll('.reply .md')].some(x=>/written while away/.test(x.textContent))", 45); print("back from another app: answer visible", ok, round(time.time() - t, 1), "s"); shot("back")
    step("away", six)
d.quit()
if IOS:  # a normal Safari tab, a real tap, and what the on-screen keyboard leaves of the page
    dev = os.environ["UDID"]; run = lambda *a: print("  ", a[0], subprocess.run(a, capture_output=True, text=True).stdout.strip()[-300:], flush=True)
    run("xcrun", "simctl", "openurl", dev, info["url"]); time.sleep(12); shot("tab")
    pos = subprocess.run(["osascript", "-e", 'tell application "Simulator" to activate', "-e", 'delay 1', "-e", 'tell application "System Events" to tell process "Simulator" to get {position, size} of window 1'], capture_output=True, text=True); print("window", pos.stdout, pos.stderr)
    try:
        x, y, w, h = [int(v) for v in pos.stdout.replace(" ", "").strip().split(",")]; k = w / 402; top = y + h - 874 * k
        for name, px, py in (("tip-closed", 365, 619), ("real-keyboard", 200, 646)):
            run("cliclick", f"c:{round(x + px * k)},{round(top + py * k)}"); time.sleep(4); shot(name)
        subprocess.run(["screencapture", "-x", str(SHOTS / "ios-99-the-whole-desktop.png")])
    except Exception as e: print("no real tap", e)
os.kill(info["pid"], 2); time.sleep(2); srv.kill()
