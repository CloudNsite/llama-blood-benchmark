"""Offline tests for the stop limits. Uses a tiny fake server and fake machine readings; no model."""
import json, os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import client as C
import bench as B

os.chdir(tempfile.mkdtemp())
G, bad = 2 ** 30, []
def check(name, ok, info=""):
    print("PASS" if ok else "FAIL", name, info if not ok else "")
    if not ok: bad.append(name)

now = {"swap": 7 * G, "pressure": 1, "disk_free": 25 * G}
C.vitals = lambda: {"t": time.time(), **now}
FAKE = [sys.executable, "-c", """
import http.server, sys, time
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()
    def do_POST(self):
        time.sleep(60)
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
""", "{port}"]
def reset(**k): now.update(swap=7 * G, pressure=1, disk_free=25 * G); now.update(k)
def stopped(fn):
    try: fn()
    except C.SafetyStop as e: return str(e)
    return None

b = {"swap": 7 * G}
check("exactly 4 GiB is allowed, more is not", C.breach({"swap": 11 * G, "pressure": 1, "disk_free": 25 * G}, b) is None and "swap" in C.breach({"swap": 11 * G + 1, "pressure": 1, "disk_free": 25 * G}, b))
check("pressure and disk limits", "pressure" in C.breach({"swap": 0, "pressure": 4, "disk_free": 25 * G}, b) and "disk" in C.breach({"swap": 0, "pressure": 1, "disk_free": 10 * G - 1}, b))

s = C.Server(FAKE, "ok.log"); time.sleep(1.2); s.close(); s.check()
rows = [json.loads(l) for l in open("ok.log.vitals.jsonl")]
check("healthy server closes cleanly with samples at least once a second", s.proc.poll() is not None and len(rows) >= 2 and max(y["t"] - x["t"] for x, y in zip(rows, rows[1:])) <= 1.0)

for name, k in (("swap", {"swap": 12 * G}), ("pressure", {"pressure": 4}), ("disk", {"disk_free": 9 * G})):
    reset(); s = C.Server(FAKE, name + ".log"); reset(**k); t0 = time.time(); s.proc.wait(5)
    check("limit kills our server: " + name, time.time() - t0 < 2 and bool(stopped(s.check))); s.close()
    check("no new server while over the limit: " + name, "not started" in (stopped(lambda: C.Server(FAKE, name + "2.log")) or ""))
reset()
check("baseline was written once and never moved", json.load(open(C.BASELINE))["swap"] == 7 * G)

s = C.Server(FAKE, "read.log"); keep = C.vitals
def broken(): raise OSError("no reading")
C.vitals = broken; s.proc.wait(5); s.close(); C.vitals = keep
check("a failed machine reading stops the server", "reading failed" in (stopped(s.check) or ""))

# A limit hit during a real round: the round is saved, the folder is FAILED, and later jobs never start.
open("shared.txt", "w").write("shared")
B.command = lambda e, m, n, v="default": (FAKE, {})
B.machine = lambda: {}
B.REST, B.files, B.stamps = 0, lambda: {}, lambda: 1
import threading
threading.Timer(1.5, lambda: now.update(swap=12 * G)).start()
kw = dict(engine="llama", model="3b", cond="A", asks_by_round=[["q"]], warm=["w"])
t0 = time.time(); why = stopped(lambda: B.go([("one", kw), ("two", kw)]))
check("a limit mid-round ends the whole batch", bool(why) and time.time() - t0 < 10 and not os.path.exists("two"))
check("the stopped folder is kept, marked and has its raw round", os.path.exists("one/FAILED") and not os.path.exists("one/COMPLETE") and B.failed("one") and os.path.exists("one/warm.json.gz") and json.load(open("one/info.json"))["stopped"])

def refusal(fn):
    try: fn()
    except ValueError as e: return str(e)
    return ""
reset()
check("starting the batch again is refused", "not continued" in refusal(lambda: B.go([("one", kw), ("two", kw)])) and not os.path.exists("two"))
for e in ("blood", "llama"): os.makedirs("run/8b-C-b2-" + e)
open("run/8b-C-b2-llama/FAILED", "w").write(open("one/FAILED").read())
sys.argv = ["bench.py", "rerun", "8b-C-b2", "owner"]
check("rerun refuses a block stopped by a limit", "never rerun" in refusal(lambda: B.rerun({})) and not os.path.exists("rerun.json"))
sys.argv = ["bench.py"]

real_round = C.raw_round
def breaking(*a, **k):
    now.update(swap=12 * G); time.sleep(1.2); raise OSError("disk write failed")
C.raw_round = breaking
check("a limit outranks another error in the same round", bool(stopped(lambda: B.go([("three", kw), ("four", kw)]))) and B.limit_stopped("three") and not os.path.exists("four"))
C.raw_round = real_round; reset()

open("taken.log.vitals.jsonl", "w").close()
check("no readings log, no server", "not started" in (stopped(lambda: C.Server(FAKE, "taken.log")) or "") and not os.path.exists("taken.log"))

s = C.Server(FAKE, "stall.log"); keep = C.vitals
def stuck(): time.sleep(8); return keep()
C.vitals = stuck; t0 = time.time(); s.proc.wait(5); took = time.time() - t0; C.vitals = keep; s.close()
check("a stuck reading stops the server within about a second", took < 1.8 and "no machine reading" in (stopped(s.check) or ""), took)

IGNORE = [sys.executable, "-c", "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + FAKE[2], "{port}"]
s = C.Server(IGNORE, "slow.log"); threading.Timer(1, lambda: now.update(pressure=4)).start(); t0 = time.time(); s.close()
check("limits still apply while a server is shutting down", time.time() - t0 < 5 and "pressure" in (stopped(s.check) or "")); reset()

t0 = time.time(); err = ""
try: C.Server([sys.executable, "-c", "import time; time.sleep(60)"], "never.log", wait=1)
except RuntimeError as e: err = str(e)
check("a server that never answers is closed", "did not start" in err and time.time() - t0 < 5)

class BadLog:
    def __init__(self, f): self.f = f
    def write(self, x): raise OSError("disk full")
    def close(self): self.f.close(); raise OSError("disk full on close")
real_ready = C.Server.wait_ready
def ready_bad(self, wait, log):
    self.vlog = BadLog(self.vlog); self.proc.wait(5); raise RuntimeError("server did not start")
C.Server.wait_ready = ready_bad
check("a limit outranks a log-close error during startup", "reading failed" in (stopped(lambda: C.Server(FAKE, "close.log")) or ""))
C.Server.wait_ready = real_ready

def full(path, *a, **k):
    if str(path).endswith("/FAILED"): raise OSError("disk full")
    return open(path, *a, **k)
now.update(disk_free=9 * G); B.open = full; err = ""
try: B.go([("run/8b-B-b1-blood", kw), ("later", kw)])
except OSError as e: err = str(e)
del B.open; reset()
check("a stop is remembered even if FAILED cannot be written", "disk full" in err and not os.path.exists("run/8b-B-b1-blood/FAILED") and B.limit_stopped("run/8b-B-b1-blood") and not os.path.exists("later"))
check("and the batch is still not continued", "not continued" in refusal(lambda: B.go([("run/8b-B-b1-blood", kw), ("later", kw)])) and not os.path.exists("later"))
sys.argv = ["bench.py", "rerun", "8b-B-b1", "owner"]
check("and rerun still refuses it", "never rerun" in refusal(lambda: B.rerun({})) and not os.path.exists("rerun.json")); sys.argv = ["bench.py"]

real_remove = os.remove
def stuck_marker(p, *a, **k):
    if str(p).endswith("/LIMIT"): raise OSError("no space")
    return real_remove(p, *a, **k)
def ordinary(*a, **k): raise OSError("ordinary error")
C.raw_round = ordinary; os.remove = stuck_marker; err = ""
try: B.go([("run/8b-B-b3-blood", kw), ("later", kw)])
except OSError as e: err = str(e)
os.remove = real_remove
check("a marker that cannot be removed ends the batch and blocks it", "no space" in err and not os.path.exists("later") and "not continued" in refusal(lambda: B.go([("run/8b-B-b3-blood", kw), ("later", kw)])))
C.raw_round = lambda *a, **k: []
tries = []
def once(p, *a, **k):
    if str(p).endswith("/LIMIT") and not tries: tries.append(p); raise OSError("no space")
    return real_remove(p, *a, **k)
os.remove = once; err = ""
try: B.go([("finished", kw), ("later", kw)])
except OSError as e: err = str(e)
os.remove = real_remove
check("a finished session with a stuck marker ends the batch and is not marked failed", "no space" in err and all(os.path.exists("finished/" + x) for x in ("LIMIT", "COMPLETE")) and not os.path.exists("finished/FAILED") and not os.path.exists("later"))
C.raw_round = ordinary
B.go([("plain", kw)])
check("an ordinary failure is recorded and leaves no limit marker", os.path.exists("plain/FAILED") and not B.limit_stopped("plain"))
def interrupt(*a, **k): raise KeyboardInterrupt
C.raw_round = interrupt; hit = False
try: B.go([("byhand", kw), ("later", kw)])
except KeyboardInterrupt: hit = True
C.raw_round = real_round
check("stopping by hand ends the batch and is not called a limit stop", hit and os.path.exists("byhand/FAILED") and not B.limit_stopped("byhand") and not os.path.exists("later"))

os.remove(C.BASELINE); C.vitals = broken
check("a failed first reading starts nothing and leaves no baseline", "not started" in (stopped(lambda: C.Server(FAKE, "b.log")) or "") and not os.path.exists(C.BASELINE) and not os.path.exists("b.log"))
C.vitals = keep
print("ALL PASS" if not bad else "%d FAILED" % len(bad)); sys.exit(bool(bad))
