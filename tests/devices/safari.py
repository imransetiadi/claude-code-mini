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
d = webdriver.Safari(options=opt); d.set_script_timeout(60)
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
    print("TIMEOUT", js, flush=True); shot("timeout"); return False
def el(css): return d.find_element(By.CSS_SELECTOR, css)
def step(name, f):
    try: f()
    except Exception as e:
        print("FAIL", name, type(e).__name__, str(e)[:300], flush=True)
        try: shot("fail-" + name)
        except Exception as x: print("no screenshot", type(x).__name__)
d.get(info["url"]); wait("document.getElementById('conn').classList.length==0&&/connected|terhubung/.test(document.getElementById('conn').textContent)"); time.sleep(1)
d.execute_script("localStorage.setItem('ccmini.notify','0');window.__err=[];addEventListener('error',e=>__err.push(e.message))")
print("speech", d.execute_script("return [typeof SpeechRecognition,typeof webkitSpeechRecognition,'mic hidden '+document.getElementById('mic').hidden,'secure '+isSecureContext,typeof Notification,navigator.platform,String(matchMedia('(pointer:coarse)').matches)].join()"))
view("start"); shot("start")
def send(text):
    el("#input").send_keys(text); el("#send").click()
def one():
    el("#input").click(); time.sleep(2); view("message box tapped"); shot("keyboard")
    el("#input").send_keys("[[say:Hello **world**]]"); time.sleep(1); view("typed"); shot("typed"); el("#send").click()
    wait("[...document.querySelectorAll('.reply .md')].some(x=>/Hello world/.test(x.textContent))"); wait("document.getElementById('working').hidden"); time.sleep(1); view("answered"); shot("answered")
step("say", one)
def two():
    send("[[sh:python3 -c 'print(6*7)' && echo a-long-command-that-has-to-wrap-on-a-small-screen]]"); wait("document.querySelector('.ask:not(.done)')"); time.sleep(2); view("permission"); shot("permission")
    el(".ask:not(.done) .opts button[data-value=no]").click(); time.sleep(2); view("reason field"); shot("reason")
    el(".ask:not(.done) .reason input").send_keys("not now"); el(".ask:not(.done) .reason button").click(); wait("document.getElementById('working').hidden"); time.sleep(1); view("after the answer"); shot("after-reason")
step("permission", two)
def three():
    lines = "\\n".join(f"- line {i}" for i in range(50)); send(f"[[say:{lines}]]"); wait("[...document.querySelectorAll('.reply .md')].some(x=>/line 49/.test(x.textContent))"); wait("document.getElementById('working').hidden"); time.sleep(1); view("long answer"); shot("long")
    el("#input").click(); time.sleep(2); view("long answer with keyboard"); shot("long-keyboard")
    d.execute_script("document.activeElement.blur()"); time.sleep(2); view("keyboard closed"); shot("keyboard-closed")
step("long", three)
def four():
    el("#sidetoggle").click(); time.sleep(1.5); shot("history"); el("#sesssearch").click(); time.sleep(2); view("history search"); shot("history-search")
    d.execute_script("document.activeElement.blur()"); time.sleep(1); view("after search"); (el("#sidehide").click() if IOS else None)
    time.sleep(1); el("#gitbtn").click(); time.sleep(2); shot("changes"); el("#chgclose").click(); time.sleep(1); el("#morebtn").click(); time.sleep(1); shot("more"); el("#morebtn").click()
    el("#setbtn").click(); time.sleep(1); shot("settings"); el("#setbtn").click()
step("panels", four)
def five():
    png = OUT / "red.png"; import base64; png.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAYAAACNMs+9AAAAFUlEQVR42mP8z8BQz0AEYBxVSF+FABJADveWkH6oAAAAAElFTkSuQmCC"))
    if not IOS: d.execute_script("document.getElementById('fileinput').hidden=false"); el("#fileinput").send_keys(str(png)); d.execute_script("document.getElementById('fileinput').hidden=true")
    else: d.execute_script("const b=Uint8Array.from(atob(arguments[0]),c=>c.charCodeAt(0));const dt=new DataTransfer();dt.items.add(new File([b],'foto.png',{type:'image/png'}));const f=document.getElementById('fileinput');f.files=dt.files;f.dispatchEvent(new Event('change'))", __import__("base64").b64encode(png.read_bytes()).decode())
    wait("document.querySelectorAll('.chip').length"); time.sleep(2); view("attached"); shot("attached"); send("[[readatt:]]"); wait("[...document.querySelectorAll('.reply .md')].some(x=>/DIBACA/.test(x.textContent))"); time.sleep(1); shot("attachment-read")
step("attach", five)
print("errors", d.execute_script("return JSON.stringify(window.__err)"))
if IOS:
    def six():
        dev = os.environ["UDID"]; subprocess.run(["xcrun", "simctl", "launch", dev, "com.apple.Preferences"], capture_output=True); time.sleep(25)
        subprocess.run([sys.executable, "-c", "import sys,json,urllib.request as u;i=json.load(open(sys.argv[1]));u.urlopen(u.Request('http://127.0.0.1:%d/api/send'%i['port'],json.dumps({'text':'[[say:written while away]]'}).encode(),{'Content-Type':'application/json','X-CCMini-Token':i['token']})).read()", str(OUT / "url.json")]); time.sleep(5)
        subprocess.run(["xcrun", "simctl", "launch", dev, "com.apple.mobilesafari"], capture_output=True); t = time.time()
        ok = wait("[...document.querySelectorAll('.reply .md')].some(x=>/written while away/.test(x.textContent))", 45); print("back from another app: answer visible", ok, round(time.time() - t, 1), "s"); shot("back")
    step("away", six)
d.quit(); os.kill(info["pid"], 2); time.sleep(2); srv.kill()
