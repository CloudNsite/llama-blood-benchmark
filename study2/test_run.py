"""Offline test. A small fake server stands in for both engines; the real client, runner and scoring are used."""
import collections, glob, http.client, json, os, shutil, signal, sys, tempfile, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, H + "/../harness"]
import client as C, bench as B, run as R
os.chdir(tempfile.mkdtemp()); bad = []
def check(name, ok, info=""):
    print("PASS" if ok else "FAIL", name, "" if ok else info, flush=True); ok or bad.append(name)
def stops(f, word):
    try: f()
    except (R.Stop, C.SafetyStop, SystemExit) as e: return word in str(e) or "said: " + str(e)
    return "did not stop"
def expect(name, f, word): r = stops(f, word); check(name, r is True, r)
FAKE = r"""
import http.server, json, os, sys, time
rate, X, short = float(sys.argv[2]), json.load(open("expected.json")), open("short.txt").read()
class S(http.server.ThreadingHTTPServer): request_queue_size = 64
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        mode = open("mode").read() if os.path.exists("mode") else ""
        if self.path == "/tokenize":
            open("asked", "a").write("x")
            if mode == "count500" and os.path.getsize("asked") > 1: self.send_response(500); self.send_header("Content-Length", "0"); self.end_headers(); return
            b = json.dumps({"tokens": [0] * (125 if mode.startswith("count") else 128)}).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if mode == "500": self.send_response(500); self.send_header("Content-Length", "0"); self.end_headers(); return
        if mode == "exit": os._exit(1)
        if mode == "late" and "round2" in open("now").read(): import threading; threading.Timer(0.35, os._exit, (18,)).start()
        if mode == "touch": open("shared.txt", "a").close(); os.utime("shared.txt")
        if mode == "hang": time.sleep(30)
        q = d["messages"][1]["content"]; n = X["short.txt" if d["messages"][0]["content"] == short else "shared.txt"][q]
        self.send_response(200); self.end_headers()
        e = lambda x: self.wfile.write(b"data: " + json.dumps(x).encode() + b"\n\n")
        time.sleep(rate / 2); e({"choices": [{"delta": {"content": q.split()[0]}, "finish_reason": None}]})
        time.sleep(rate / 2); e({"choices": [{"delta": {"content": (" short" if d["messages"][0]["content"] == short and q[0] < "M" else "") + (" v%s" % rate if len(q) % 2 else "") + " story ends."}, "finish_reason": None}]})
        e({"choices": [{"delta": {}, "finish_reason": "stop" if mode == "early" else "length"}]}); e({"choices": [], "usage": {"prompt_tokens": n + (mode == "prompt"), "completion_tokens": 128}})
        self.wfile.write(b"data: [DONE]\n\n")
print("listening", flush=True); S(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""
def mode(m=""): open("mode", "w").write(m)
for a, b in ((H + "/questions.json", "questions.json"), (H + "/expected.json", "expected.json"), (H + "/short.txt", "short.txt"), (H + "/../record/shared_3072.txt", "shared.txt")): shutil.copy(a, b)
open("engine", "w").write("x")
json.dump({f: R.sha(f) for f in ("engine", "shared.txt")}, open("phase1.json", "w"))
json.dump({f: R.sha(f) for f in ("questions.json", "expected.json", "short.txt", "phase1.json")}, open("approved.json", "w"))

real = R.command
check("arms differ only by -cram 0", real("llama_cram0", "8b")[0] == real("llama", "8b")[0] + ["-cram", "0"] and "blood" in real("blood", "8b")[0][0])
p = R.plan(); pos = collections.Counter((c, a, i % 3) for i, (b, c, a) in enumerate(p))
check("162 servers, every arm in every position twice", len(p) == 162 == len(set(p)) and set(pos.values()) == {2} and p == R.plan())
check("solo covers every question of every condition", sum(len(j["rounds"]) for j in R.solo_jobs().values()) == 3 * (96 + 128))
OK = {"powermode": "0", "power": "Now drawing from 'AC Power'", "game": "0", "models_running": []}
for k, v in (("powermode", ""), ("powermode", "1"), ("power", "Battery Power"), ("game", "1"), ("game", ""), ("models_running", ["x"])):
    check(f"refuses to start with {k}={v!r}", bool(R.not_ready({**OK, k: v})))
check("starts on a ready machine", R.not_ready(OK) is None)
PS = "40390 17189232 /opt/homebrew/Python.app/Contents/MacOS/Python - otherjob attach64\n"
check("sees the other Python job", len(R.model_programs(PS)) == 1)
check("sees a small llama-server", len(R.model_programs("12 900 /x/llama-server -m a.gguf\n")) == 1)
check("ignores Chrome and an ssh listing otherjob-test", R.model_programs("1398 715488 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome\n77 4000 ls otherjob-test\n") == [])

C.vitals = lambda: {"t": time.time(), "swap": 0, "pressure": 1, "disk_free": 50 * C.GIB}
now = dict(OK); R.machine = lambda: dict(now); R.REST = 0
SPEED = {"blood": 0.04, "llama": 0.10, "llama_cram0": 0.01}
R.command = lambda arm, model: ([sys.executable, "-c", FAKE, "{port}", str(SPEED[arm])], {})
B.command = lambda *a, **k: ([sys.executable, "-c", FAKE, "{port}", "0"], {})
ALL = R.COND

# failures during a session
R.COND = {"8b-q70": ALL["8b-q70"]}
def flags():
    for f in ["STOPPED", "RUNNING", "asked"] + glob.glob("recount*"):
        if os.path.exists(f): os.remove(f)
def clean():
    mode(); now.update(OK); flags()
    for d in ("solo", "run"): shutil.rmtree(d, ignore_errors=True)
    for f in ("solo-done.json", "run-done.json", "solo-ok.json", "checks.json"):
        if os.path.exists(f): os.remove(f)
for m, word in (("500", "status 500"), ("early", "finish stop"), ("prompt", "prompt tokens, expected"), ("exit", ""), ("touch", "input changed")):
    clean(); mode(m); expect(f"stops the batch: {m}", lambda: R.batch("run", R.run_jobs()), word)
    d = os.listdir("run"); one = "run/" + d[0]
    check(f"  one folder, not complete, reason kept: {m}", len(d) == 1 and not os.path.exists(one + "/COMPLETE") and os.path.exists(one + "/FAILED"))
    if m in ("500", "early", "prompt"): check(f"  no round after the bad warmup: {m}", [x for x in os.listdir(one) if x.endswith(".gz")] == ["warm.json.gz"])
    mode(); expect(f"  restart is blocked: {m}", lambda: R.batch("run", R.run_jobs()), "needs a decision")
clean(); k = iter([dict(OK), dict(OK), {**OK, "power": "Battery Power"}]); R.machine = lambda: next(k)
expect("stops when power changes during a session", lambda: R.batch("run", R.run_jobs()), "AC power"); R.machine = lambda: dict(now)
clean(); now["models_running"] = ["x"]; expect("does not start beside another model", lambda: R.batch("run", R.run_jobs()), "another model"); check("  and leaves no folder", not os.path.exists("run/b0-8b-q70-blood") and not os.path.isdir("run"))
check("  and a refusal before any server is not a stop", not os.path.exists("STOPPED") and not os.path.exists("RUNNING") and "another model" in open("refused.log").read())
expect("the recount goes through the same start check", lambda: R.guarded("recount", R.count_all), "another model"); now.update(OK)
clean(); k = iter([dict(OK)] * 3 + [{**OK, "power": "Battery Power"}]); R.machine = lambda: next(k)
expect("stops when power is lost between sessions", lambda: R.batch("run", R.run_jobs()), "AC power"); R.machine = lambda: dict(now)
check("  one good session, no failed folder", len(os.listdir("run")) == 1 and os.path.exists("run/" + os.listdir("run")[0] + "/COMPLETE"))
expect("  and power coming back does not restart it", lambda: R.batch("run", R.run_jobs()), "needs a decision")
expect("  nor allow a recount", lambda: R.guarded("recount", R.count_all), "needs a decision")
clean(); R.COND = {"8b-q70": ALL["8b-q70"]}; real_time, tick = time.time, [0]
def back(): tick[0] += 1; return real_time() - 100 * tick[0]
time.time = back
try: R.batch("run", R.run_jobs()); R.finished(R.run_jobs()); fine = True
except R.Stop as e: fine = str(e)
time.time = real_time; check("a clock that jumps back does not spoil a run", fine is True, fine)
clean(); open("RUNNING", "w").write("batch"); expect("a run that was killed outright blocks the next one", lambda: R.batch("run", R.run_jobs()), "needs a decision")

# logs that vanish while a session is still running
for g in ("server.log", "server.log.vitals.jsonl"):
    clean(); real_load = C.load_raw
    def lose(f):
        p = os.path.dirname(f) + "/" + g
        if "round2" in f and os.path.exists(p): os.rename(p, "lost")
        return real_load(f)
    C.load_raw = lose; expect("a session cannot complete without its " + g, lambda: R.batch("run", R.run_jobs()), "missing or empty"); C.load_raw = real_load
    check("  and no second server starts", len(os.listdir("run")) == 1 and not glob.glob("run/*/COMPLETE") and not os.path.exists("run-done.json"))

# a server that dies by itself is never accepted, even after its last reply
clean(); mode("late"); real_save, real_load = C.save_raw, C.load_raw
def slow_load(f):
    if "round2" in f: time.sleep(0.8)  # the server exits while its last round is read back
    return real_load(f)
real_round = C.raw_round; count = [0]
def noted(*a, **k): open("now", "w").write(["warm", "round0", "round1", "round2"][count[0] % 4]); count[0] += 1; return real_round(*a, **k)
C.raw_round, C.load_raw = noted, slow_load
expect("a crash after the last reply stops the batch", lambda: R.batch("run", R.run_jobs()), "did not end normally")
C.raw_round, C.load_raw = real_round, real_load; one = "run/" + os.listdir("run")[0]
check("  no second server, not complete, exit code kept", len(os.listdir("run")) == 1 and not os.path.exists(one + "/COMPLETE") and json.load(open(one + "/info.json"))["end"]["early"] == 18 and os.path.exists("STOPPED"))
check("  all four rounds had been saved", len([x for x in os.listdir(one) if x.endswith(".gz")]) == 4)
check("only a requested exit is normal", [R.bad_end(e) for e in (None, {"early": 0, "code": 0}, {"early": None, "code": -9}, {"early": None, "code": -11}, {"early": None, "code": 0}, {"early": None, "code": -15})] == [True] * 4 + [False] * 2)

# a kill closes the server
clean(); mode("hang"); pid = os.fork()
if not pid:
    os.dup2(os.open(os.devnull, os.O_WRONLY), 2); sys.argv = ["run.py", "solo"]
    try: R.main()
    except BaseException: pass
    finally: os._exit(0)
t = time.time(); port = None
while time.time() - t < 20 and not port:
    time.sleep(0.2)
    try: port = json.load(open("solo/8b-blood/info.json")).get("port")
    except (OSError, ValueError): pass
time.sleep(0.5); expect_lock = os.system(f"cd {os.getcwd()} && {sys.executable} -c \"import fcntl; fcntl.flock(open('lock','a'), fcntl.LOCK_EX | fcntl.LOCK_NB)\" 2>/dev/null")
check("a second command in the folder is refused", expect_lock != 0)
os.kill(pid, signal.SIGTERM); os.waitpid(pid, 0)
try: c = http.client.HTTPConnection("127.0.0.1", port, timeout=2); c.request("GET", "/health"); c.getresponse(); up = True
except OSError: up = False
check("SIGTERM leaves no server behind", port and not up); check("  and the folder is not complete", not os.path.exists("solo/8b-blood/COMPLETE"))

def killed(name, patch):
    """Runs solo in a child that sends itself SIGTERM at an awkward moment, then looks for a live server."""
    clean(); pid = os.fork()
    if not pid:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 2); sys.argv = ["run.py", "solo"]; patch()
        try: R.main()
        except BaseException: pass
        finally: os._exit(0)
    os.waitpid(pid, 0); time.sleep(0.6); port = int(open("port").read())
    try: c = http.client.HTTPConnection("127.0.0.1", port, timeout=2); c.request("GET", "/health"); c.getresponse(); up = True
    except OSError: up = False
    done = [x for x in os.listdir("solo") if os.path.exists(f"solo/{x}/COMPLETE")]
    check(f"SIGTERM {name}: no server left, not complete, stop kept", not up and not done and os.path.exists("STOPPED"), (up, done))
def at_spawn():
    real = C.subprocess.Popen
    def spawn(cmd, *a, **k):
        p = real(cmd, *a, **k)
        if k.get("start_new_session"): open("port", "w").write(cmd[3]); time.sleep(0.3); os.kill(os.getpid(), signal.SIGTERM)
        return p
    C.subprocess.Popen = spawn
def at_return():
    real = R.Server.__init__
    def init(self, *a, **k): real(self, *a, **k); open("port", "w").write(str(self.port)); os.kill(os.getpid(), signal.SIGTERM)
    R.Server.__init__ = init
def at_close():
    real = C.Server.close
    def close(self): open("port", "w").write(str(self.port)); os.kill(os.getpid(), signal.SIGTERM); real(self)
    C.Server.close = close
for n, f in (("as the server process starts", at_spawn), ("as the start-up returns", at_return), ("as the server closes", at_close)): killed(n, f)

# timing and prompt checks on made-up rounds
Q = json.load(open("questions.json"))["70"]["warm"]; X = json.load(open("expected.json"))
def fake_round(t, prompt="shared.txt", add=0):
    ev = lambda d: b"data: " + json.dumps(d).encode() + b"\n\n"
    return [{"status": 200, "due": s, "sent": s, "error": None, "chunks": [(s + 1, ev({"choices": [{"delta": {"content": "x"}, "finish_reason": "length"}]}) + ev({"choices": [], "usage": {"prompt_tokens": X[prompt][q] + add, "completion_tokens": 128}}) + b"data: [DONE]\n\n")]} for q, s in zip(Q, t)]
def verdict(t, gap=0.0, prompt="shared.txt", **k): return R.round_problems({}, fake_round(t, prompt, **k), ("r", prompt, Q, gap), {})[1]
check("exact schedules pass", not verdict([10.0] * 8) and not verdict([10 + 0.05 * i for i in range(8)], 0.05) and not verdict([10 + 0.25 * i for i in range(8)], 0.25) and not verdict([10.0] * 8, prompt="short.txt"))
check("98 ms spread is not simultaneous", bool(verdict([10, 10.049, 9.951, 10, 10, 10, 10, 10])))
check("12 ms gap is not a 50 ms stagger", bool(verdict([10, 10.069, 10.081, 10.15, 10.2, 10.25, 10.3, 10.35], 0.05)))
check("152 ms gap is not a 250 ms stagger", bool(verdict([10, 10.299, 10.451, 10.75, 11, 11.25, 11.5, 11.75], 0.25)))
check("a wrong prompt count is caught, long and short", bool(verdict([10.0] * 8, add=1)) and bool(verdict([10.0] * 8, prompt="short.txt", add=-104)))

# full path
flags(); clean(); keep = ("8b-q70", "8b-gap50", "8b-short"); R.COND = {k: ALL[k] for k in keep}
expect("run needs the solo replies", R.run, "not complete"); R.solo(); expect("run needs the solo replies read", R.run, "have not been read")
json.dump({"replies": R.text_id(R.reading(R.solo_jobs())[0])}, open("solo-ok.json", "w"))
R.run(); check("all sessions complete", len(os.listdir("run")) == 54); expect("run works once", R.run, "not repeated"); expect("solo works once", R.solo, "not repeated"); check("  and nothing was added", len(os.listdir("run")) == 54 and not os.path.exists("STOPPED"))
def without(paths, name, tries):
    for i, g in enumerate(paths): os.rename(g, "gone%d" % i)
    for f in tries: r = stops(f, ""); check(f"{name}: {f.__name__} refuses", r is True, r)
    check("  and nothing was measured again", not any(os.path.exists(g) for g in paths))
    for i, g in enumerate(paths): os.rename("gone%d" % i, g)
order = list(R.run_jobs())
def losses(tries):
    without(order[-1:], "last timed session lost", tries); without(order[-3:], "last three lost", tries); without(["run"], "all timed sessions lost", tries)
    without(["run-done.json"], "record of the timed stage lost", tries); without(["run", "run-done.json"], "timed stage and record lost", tries[1:]); without([list(R.solo_jobs())[-1]], "last solo session lost", tries); without(["solo"], "all solo sessions lost", tries)
losses([R.run, R.solo, R.recount])
def accept(void={}): json.dump({"replies": R.text_id(R.reading({**R.solo_jobs(), **R.run_jobs()})[0]), "void": void}, open("checks.json", "w"))
def score():
    if os.path.exists("score.json"): os.remove("score.json")
    R.score(); return json.load(open("score.json"))
mode("count"); expect("a 3-token mismatch stops the recount", R.recount, "token count not confirmed"); L = [json.loads(x) for x in open("recount-log.jsonl")]
check("  at once, with the count kept", os.path.getsize("asked") == 1 and len(L) == 1 and L[0]["counted"] == 125 and L[0]["reported"] == 128 and os.path.exists("recount-machine.json") and not os.path.exists("recount.json") and not os.path.exists("recount-done.json")); mode()
expect("  it cannot be repeated", R.recount, "needs a decision"); expect("  and scoring refuses", score, "needs a decision"); check("  and nothing is written", not os.path.exists("score.json"))
os.remove("STOPPED"); os.remove("RUNNING"); expect("  not even without the stop files", R.recount, "not repeated")
flags(); k = iter([dict(OK)] * 2 + [{**OK, "power": "Battery Power"}]); R.machine = lambda: next(k); expect("power lost during the recount stops it", R.recount, "AC power"); R.machine = lambda: dict(now)
flags(); mode("count500"); expect("a bad count followed by an error is still the bad count", R.recount, "counted 125"); mode()
flags(); R.recount(); expect("scoring needs the replies read", score, "have not been read"); accept(); losses([R.run, R.solo, R.recount, R.score]); expect("recount works once", R.recount, "not repeated"); s = score()
M = json.load(open("recount-machine.json")); check("the recount keeps its readings and exit codes", [m["model"] for m in M] == ["8b"] and all(m["before"] and m["after"] and not R.bad_end(m["end"]) for m in M))
def forged(name, f, text):
    """Changes one recount file and also renews its hash, so only the content check can catch it."""
    old, done = open(f).read(), open("recount-done.json").read(); open(f, "w").write(text(old)); expect("changed recount stops scoring: " + name, score, "has changed")
    json.dump(R.fingerprints(R.recount_files()) if text(old) else {}, open("recount-done.json", "w")); r = stops(score, ""); check("  also with a renewed hash", r is True, r); open(f, "w").write(old); open("recount-done.json", "w").write(done)
lines = lambda t: t.splitlines(True)
forged("one line gone", "recount-log.jsonl", lambda t: "".join(lines(t)[:-1])); forged("one line twice", "recount-log.jsonl", lambda t: t + lines(t)[-1]); forged("two lines swapped", "recount-log.jsonl", lambda t: "".join([lines(t)[1], lines(t)[0]] + lines(t)[2:]))
forged("no readings", "recount-machine.json", lambda t: "[]"); forged("no reading afterwards", "recount-machine.json", lambda t: json.dumps([{k: v for k, v in m.items() if k != "after"} for m in json.loads(t)])); forged("no exit code", "recount-machine.json", lambda t: json.dumps([{**m, "end": None} for m in json.loads(t)]))
forged("one count gone", "recount.json", lambda t: json.dumps(dict(list(json.loads(t).items())[1:])))
g = "recount-log.jsonl"; os.rename(g, "tmp"); open(g, "w").close(); expect("an empty recount log stops scoring", score, "missing or empty"); os.remove(g); os.rename("tmp", g)
check("faster and slower arms are called right", all(s[c]["blood_vs_llama"]["verdict"] == "llama.blood faster" and s[c]["blood_vs_llama_cram0"]["verdict"] == "llama.cpp faster" for c in ("8b-q70", "8b-short")), {c: s[c]["blood_vs_llama"] for c in s})
text, conds = R.reading({**R.solo_jobs(), **R.run_jobs()})
check("the reading text hides the engines and shows every question", not any(a in text for a in ("llama", "blood", "cram")) and all(q in text for q in Q))
first = collections.Counter(); three = 0
for block in text.split("##### ")[1:]:
    v = [x.split(" v")[1].split()[0] for x in block.splitlines() if " v0." in x and "story ends" in x]
    if len(v) == 3: three += 1; first[v[0]] += 1
check("reply order does not give the engine away", three >= 10 and len(first) == 3 and max(first.values()) < 0.6 * three, (three, first))
n = next(k for k, v in conds.items() if v == ["8b-short", "solo"]); accept({str(n): "garbage"}); s = score()
check("a voided reply blocks only its condition", s["8b-short"]["blood_vs_llama"]["verdict"] == "no claim" and s["8b-q70"]["blood_vs_llama"]["verdict"] != "no claim")
n = next(k for k, v in conds.items() if v == ["8b-gap50", "8b-q70", "solo"]); accept({str(n): "garbage"}); s = score()
check("one rejection covers every condition with that reply", s["8b-q70"]["blood_vs_llama"]["verdict"] == s["8b-gap50"]["blood_vs_llama"]["verdict"] == "no claim" and s["8b-short"]["blood_vs_llama"]["verdict"] != "no claim")
n = next(k for k, v in conds.items() if v == ["8b-gap50", "8b-q70", "8b-short", "solo"]); accept({str(n): "garbage"}); s = score()
check("and every shared prompt with that reply", all(s[c]["blood_vs_llama"]["verdict"] == "no claim" for c in keep))
accept({str(n): " "}); expect("a rejection without a reason is refused", score, "needs a listed number"); accept({"99999": "x"}); expect("a rejection of an unknown reply is refused", score, "needs a listed number")
accept(); f = "run/b5-8b-q70-blood/round0.json.gz"; meta, raw = C.load_raw(f); shutil.copy(f, "keep.gz"); os.remove(f)
raw[0]["chunks"], raw[1]["chunks"] = raw[1]["chunks"], raw[0]["chunks"]; C.save_raw(f, raw, meta)
r = stops(score, ""); check("swapped answers stop scoring", r is True, r); 
try: t2 = R.reading({**R.solo_jobs(), **R.run_jobs()})[0]
except Exception as e: t2 = repr(e)
check("  and are flagged in the reading text", t2 != text and "SAME TEXT GIVEN TO ANOTHER QUESTION" in t2); shutil.copy("keep.gz", f)
for b in range(6): x = f"run/b{b}-8b-q70-llama"; os.rename(x, "tmp"); os.rename(x + "_cram0", x); os.rename("tmp", x + "_cram0")
check("exchanged engine folders stop scoring", stops(score, "") is True)
z = "run/b0-8b-q70-llama"; check("  and each folder knows its own engine", any("other settings" in w for w in R.read(z, R.run_jobs()[z])[1]))
for b in range(6): x = f"run/b{b}-8b-q70-llama"; os.rename(x, "tmp"); os.rename(x + "_cram0", x); os.rename("tmp", x + "_cram0")
x, y = "run/b0-8b-q70-blood", "run/b1-8b-q70-blood"
def swap(): os.rename(x, "tmp"); os.rename(y, x); os.rename("tmp", y)
swap(); check("two exchanged blocks of one engine stop scoring", stops(score, "") is True)
swap(); r1, r2 = x + "/round0.json.gz", y + "/round0.json.gz"
def swap2(): os.rename(r1, "tmp"); os.rename(r2, r1); os.rename("tmp", r2)
swap2(); expect("two exchanged rounds stop scoring", score, "changed after"); bad_id = R.read(x, R.run_jobs()[x])[1]; check("  and each round knows its own session", any("session or round" in z for z in bad_id)); swap2()
open(x + "/FAILED", "w").close(); expect("FAILED beside COMPLETE stops scoring", score, "not complete"); os.remove(x + "/FAILED")
for g in (x + "/server.log", x + "/server.log.vitals.jsonl"): os.rename(g, "tmp"); expect("a missing log stops scoring: " + g[-12:], score, "missing or empty"); os.rename("tmp", g)
for g in ["solo-ok.json", "checks.json", "recount-done.json"] + R.recount_files(): os.rename(g, "tmp"); r = stops(score, ""); check("missing evidence stops scoring: " + g, r is True, r); os.rename("tmp", g)
i = json.load(open(x + "/info.json")); j = dict(i, prev="0"); R.dump(j, x + "/info.json"); c0 = open(x + "/COMPLETE").read(); json.dump(R.hashes(x, R.run_jobs()[x]), open(x + "/COMPLETE", "w"), indent=1)
expect("a session out of order stops scoring", score, "place in the schedule" ); R.dump(i, x + "/info.json"); open(x + "/COMPLETE", "w").write(c0)
open("run/.DS_Store", "w").close()  # a stray Finder file must not matter below
check("undoing all of it restores the score", score()["8b-q70"]["blood_vs_llama"]["verdict"] == "llama.blood faster")
expect("no more runs after scoring", R.run, "not repeated"); os.remove("score.json")
open("short.txt", "a").write("x"); expect("a changed input stops scoring", R.score, "not the reviewed files"); clean(); expect("a changed input stops the batch", lambda: R.batch("run", R.run_jobs()), "not the reviewed files")
print("ALL PASS" if not bad else "%d FAILED: %s" % (len(bad), bad)); sys.exit(bool(bad))
