#!/usr/bin/env python3
"""Overdrive backend: tiny local HTTP server (stdlib + psutil). Windows / Linux / macOS."""
import atexit, ctypes, json, mimetypes, os, platform, secrets, subprocess, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import psutil

ROOT = (Path(__file__).resolve().parent.parent / "frontend").resolve()
OS = platform.system()                      # Windows | Linux | Darwin
TOKEN = secrets.token_urlsafe(16)           # per-run token, blocks other websites from calling the API
PORT = int(os.environ.get("OVERDRIVE_PORT", 8787))
PROTECTED = {"system", "systemd", "init", "launchd", "kernel_task", "explorer.exe", "winlogon.exe", "csrss.exe",
             "wininit.exe", "services.exe", "lsass.exe", "smss.exe", "dwm.exe", "svchost.exe", "windowserver",
             "loginwindow", "xorg", "xwayland", "gnome-shell", "kwin_x11", "kwin_wayland", "sshd", "dbus-daemon"}
KEEP_AWAKE_APPS = ("chrome", "firefox", "msedge", "edge", "safari", "brave", "opera", "vivaldi", "terminal",
                   "iterm", "cmd.exe", "powershell", "pwsh", "python", "code", "konsole", "gnome-terminal")
HI = psutil.HIGH_PRIORITY_CLASS if OS == "Windows" else -10
LO = psutil.BELOW_NORMAL_PRIORITY_CLASS if OS == "Windows" else 10
state, logs, lock = {"s": None}, [], threading.RLock()
_aw = None

def say(m):
    logs.append({"t": time.strftime("%H:%M:%S"), "m": m}); del logs[:-40]

def is_admin():
    try: return bool(ctypes.windll.shell32.IsUserAnAdmin()) if OS == "Windows" else os.geteuid() == 0
    except Exception: return False

def nice(p, v):
    try: p.nice(v); return True
    except Exception: return False

def power(on):
    try:
        if OS == "Windows": subprocess.run(["powercfg", "/setactive", "SCHEME_MIN" if on else "SCHEME_BALANCED"], capture_output=True)
        elif OS == "Linux": subprocess.run(["powerprofilesctl", "set", "performance" if on else "balanced"], capture_output=True)
    except Exception: pass

def awake(on):
    global _aw
    try:
        if on and not _aw:
            if OS == "Darwin": _aw = subprocess.Popen(["caffeinate", "-dis"])
            elif OS == "Linux": _aw = subprocess.Popen(["systemd-inhibit", "--what=idle:sleep", "--who=Overdrive", "--why=Boost", "sleep", "infinity"])
            else:
                ev = threading.Event()
                def w(): ctypes.windll.kernel32.SetThreadExecutionState(0x80000003); ev.wait()
                threading.Thread(target=w, daemon=True).start(); _aw = ev
        elif not on and _aw:
            _aw.set() if isinstance(_aw, threading.Event) else _aw.terminate()
            _aw = None
    except Exception: _aw = None

def groups():
    g, n = {}, psutil.cpu_count() or 1
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
        i = p.info
        if not i["name"] or i["pid"] == os.getpid(): continue
        e = g.setdefault(i["name"], {"name": i["name"], "pids": [], "cpu": 0, "mem": 0})
        e["pids"].append(i["pid"]); e["cpu"] += (i["cpu_percent"] or 0) / n
        e["mem"] += i["memory_info"].rss if i["memory_info"] else 0
    for e in g.values(): e["count"] = len(e["pids"]); e["protected"] = e["name"].lower() in PROTECTED
    return list(g.values())

def stop():
    with lock:
        s = state["s"]
        if not s: return
        state["s"] = None
        for pid, old in s["saved"]:
            try: psutil.Process(pid).nice(old)
            except Exception: pass
        for pid in s["frozen"]:
            try: psutil.Process(pid).resume()
            except Exception: pass
        if s["o"].get("power"): power(False)
        awake(False); say(f"Restored everything after boosting {s['name']}")

def start(name, pids, o):
    with lock:
        stop()
        s = {"name": name, "pids": pids, "since": time.time(), "saved": [], "frozen": [], "notes": [], "o": o}
        tree = {}
        for pid in pids:
            try:
                p = psutil.Process(pid)
                for q in [p] + p.children(recursive=True): tree[q.pid] = q
            except psutil.Error: pass
        for q in tree.values():
            try:
                old = q.nice()
                if nice(q, HI): s["saved"].append((q.pid, old))
                if hasattr(q, "cpu_affinity"): q.cpu_affinity(list(range(psutil.cpu_count())))
                if OS == "Windows": q.ionice(psutil.IOPRIO_HIGH)
                elif OS == "Linux": q.ionice(psutil.IOPRIO_CLASS_BE, 0)
            except Exception: pass
        hi = len(s["saved"])
        s["notes"].append(f"High priority on {hi} process(es), all CPU cores allowed" if hi else
                          "Could not raise priority (needs administrator/sudo). Other boosts still apply.")
        if o.get("trim") or o.get("freeze"):
            t = f = 0
            for p in psutil.process_iter(["pid", "name", "cpu_percent"]):
                i, nm = p.info, (p.info["name"] or "").lower()
                if i["pid"] in tree or i["pid"] == os.getpid() or i["pid"] <= 4 or nm in PROTECTED or (i["cpu_percent"] or 0) < 1: continue
                try:
                    old = p.nice()
                    if o.get("trim") and nice(p, LO): s["saved"].append((p.pid, old)); t += 1
                    if o.get("freeze") and not any(k in nm for k in KEEP_AWAKE_APPS): p.suspend(); s["frozen"].append(p.pid); f += 1
                except Exception: pass
            if o.get("trim"): s["notes"].append(f"Lowered priority of {t} busy background process(es)")
            if o.get("freeze"): s["notes"].append(f"Froze {f} background hog(s), resumed on restore")
        if o.get("power"): power(True); s["notes"].append("Performance power profile on")
        if o.get("awake"): awake(True); s["notes"].append("Sleep and screen-off blocked")
        state["s"] = s; say(f"Boosting {name}")

def full_state():
    g, s, sess = groups(), state["s"], None
    if s:
        me = next((x for x in g if x["name"] == s["name"]), None)
        sess = {"name": s["name"], "since": s["since"], "notes": s["notes"], "o": s["o"],
                "cpu": me["cpu"] if me else 0, "mem": me["mem"] if me else 0}
    per, vm = psutil.cpu_percent(percpu=True), psutil.virtual_memory()
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return {"os": OS, "host": platform.node(), "admin": is_admin(), "cores": psutil.cpu_count(),
            "sys": {"cpu": sum(per) / len(per), "per": per, "ram": vm.percent, "used": vm.used, "total": vm.total,
                    "bat": bat.percent if bat else None}, "apps": g, "session": sess, "log": logs}

def watch():
    while True:
        time.sleep(2); s = state["s"]
        if s and not any(psutil.pid_exists(p) for p in s["pids"]):
            say(f"{s['name']} closed"); stop()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, body, ct="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def bad(self): return self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost")
    def do_GET(self):
        if self.bad(): return self.out(403, {})
        path = self.path.split("?")[0]
        if path == "/api/state":
            return self.out(200, full_state()) if self.headers.get("X-Token") == TOKEN else self.out(403, {"error": "bad token"})
        f = (ROOT / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if ROOT not in f.parents or not f.is_file(): return self.out(404, {})
        data = f.read_bytes()
        if f.name == "index.html": data = data.replace(b"__TOKEN__", TOKEN.encode())
        self.out(200, data, mimetypes.guess_type(str(f))[0] or "application/octet-stream")
    def do_POST(self):
        if self.bad() or self.headers.get("X-Token") != TOKEN: return self.out(403, {"error": "forbidden"})
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 2) or b"{}")
        with lock:
            if self.path == "/api/boost": start(d["name"], d["pids"], d.get("options", {}))
            elif self.path == "/api/restore": stop()
            elif self.path == "/api/kill":
                for pid in d["pids"]:
                    try:
                        p = psutil.Process(pid)
                        if p.name().lower() not in PROTECTED: p.terminate()
                    except Exception: pass
                say(f"Closed {d.get('name', 'app')}")
        self.out(200, {"ok": True})

def main():
    atexit.register(stop); psutil.cpu_percent(percpu=True)
    threading.Thread(target=watch, daemon=True).start()
    url = f"http://localhost:{PORT}"
    print(f"\n  Overdrive running on {url}  ({OS}{', admin' if is_admin() else ''})\n  Ctrl+C to quit and restore all settings\n")
    if not os.environ.get("OVERDRIVE_NO_BROWSER"): threading.Timer(0.8, webbrowser.open, [url]).start()
    try: ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
    except KeyboardInterrupt: pass

if __name__ == "__main__": main()
