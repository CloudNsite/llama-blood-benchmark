"""No models. A fake server sends scripted streams, and scoring runs on fake result folders."""
import json, os, shutil, socket, sys, tempfile, threading, time
os.environ.setdefault("HOME", "/tmp")
import client as C
import bench as B

def ev(d): return b"data: " + json.dumps(d, ensure_ascii=False).encode() + b"\n\n"
def txt(s): return ev({"choices": [{"index": 0, "delta": {"content": s}, "finish_reason": None}]})
FIN = lambda r="length": ev({"choices": [{"index": 0, "delta": {}, "finish_reason": r}]})
USE = lambda n=128: ev({"choices": [], "usage": {"prompt_tokens": 3100, "completion_tokens": n}, "timings": {"cache_n": 3000}})
DONE = b"data: [DONE]\n\n"
body = txt("The sea ") + txt("was cold.")

def serve(parts, status=b"200 OK", chunked=True, end=True):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(32)
    def conn(c):
        d = b""
        while b"\r\n\r\n" not in d: d += c.recv(65536)
        h, b = d.split(b"\r\n\r\n", 1)
        n = int([l for l in h.split(b"\r\n") if l.lower().startswith(b"content-length")][0].split(b":")[1])
        while len(b) < n: b += c.recv(65536)
        c.sendall(b"HTTP/1.1 " + status + b"\r\nContent-Type: text/event-stream\r\n" + (b"Transfer-Encoding: chunked\r\n" if chunked else b"Connection: close\r\n") + b"\r\n")
        for p in parts:
            c.sendall(b"%x\r\n" % len(p) + p + b"\r\n" if chunked else p); time.sleep(0.01)
        if chunked and end: c.sendall(b"0\r\n\r\n")
        c.close()
    def loop():
        while True:
            try: c, _ = s.accept()
            except OSError: return
            threading.Thread(target=conn, args=(c,), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
    return s.getsockname()[1]

def one(*a, **k): return C.parse(C.raw_round(serve(*a, **k), "sys", ["q"])[0])
uni = txt("café 🩸 sea"); cut = uni.index("🩸".encode()) + 2
cases = [("complete", [body, FIN(), USE(), DONE], {}, None), ("cut before usage", [body], {"end": False}, "no usage"), ("clean end before usage", [body, FIN()], {}, "no usage"),
         ("cut after usage", [body, FIN(), USE()], {"end": False}, "no [DONE]"), ("missing DONE", [body, FIN(), USE()], {}, "no [DONE]"),
         ("early stop", [body, FIN("stop"), USE(40), DONE], {}, "finish stop"), ("short count", [body, FIN(), USE(127), DONE], {}, "completion tokens 127"),
         ("error event", [body, ev({"error": {"message": "x"}}), DONE], {}, "error event"), ("HTTP 500", [b"oops"], {"status": b"500 Internal Server Error"}, "status 500"),
         ("no text", [FIN(), USE(), DONE], {}, "no text"), ("split UTF-8", [uni[:cut], uni[cut:], FIN(), USE(), DONE], {}, None),
         ("last line without newline", [body, FIN(), USE(), b"data: [DONE]"], {}, None), ("half event at end", [body, FIN(), USE(), b'data: {"cho'], {}, "bad event"),
         ("stop then length", [body, FIN("stop"), FIN(), USE(), DONE], {}, "duplicate finish"), ("missing prompt count", [body, FIN(), ev({"choices": [], "usage": {"completion_tokens": 128}}), DONE], {}, "prompt tokens"),
         ("text after finish", [body, FIN(), body, USE(), DONE], {}, "text after finish"), ("plain error line", [b"error: {}\n\n", body, FIN(), USE(), DONE], {}, "unexpected line")]
fails = 0
def check(name, ok, info=""):
    global fails
    fails += not ok
    print("PASS" if ok else "FAIL", name, "" if ok else info)
for name, parts, kw, want in cases:
    r = one(parts, **kw)
    check(name, (not r["problems"]) if want is None else any(want in p for p in r["problems"]), r["problems"])
check("split UTF-8 text intact", one([uni[:cut], uni[cut:], FIN(), USE(), DONE])["text"] == "café 🩸 sea")

t0 = time.monotonic(); s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()
r = [C.parse(x) for x in C.raw_round(dead, "sys", ["q"] * 8)]
check("refused connections fail fast", time.monotonic() - t0 < 5 and all(x["problems"] for x in r) and not C.round_result(r)["valid"])
real, n = C.http.client.HTTPConnection.connect, [0]
def flaky(self):
    n[0] += 1
    if n[0] == 3: raise OSError("one failed")
    return real(self)
C.http.client.HTTPConnection.connect = flaky; t0 = time.monotonic()
r = [C.parse(x) for x in C.raw_round(serve([body, FIN(), USE(), DONE]), "sys", ["q"] * 8)]
C.http.client.HTTPConnection.connect = real
check("one failed connection aborts the round", time.monotonic() - t0 < 5 and not C.round_result(r)["valid"] and all(x["problems"] for x in r))
raw = C.raw_round(serve([body, FIN(), USE(), DONE]), "sys", ["q"] * 8, gap=0.25)
d = [x["sent"] - raw[0]["sent"] for x in raw]
check("staggered starts", all(abs(x - 0.25 * i) < 0.05 for i, x in enumerate(d)), d)
raw = C.raw_round(serve([body, FIN(), USE(), DONE]), "sys", ["q"] * 16)
check("16 together within 5 ms", max(x["sent"] for x in raw) - min(x["sent"] for x in raw) < 0.005, [x["sent"] for x in raw])
R = lambda s, f, l: {"problems": [], "tokens": 128, "sent": s, "first": f, "last": l}
g = C.round_result([R(0, 1, 3), R(1, 1.5, 4)])
check("rate and first text maths", abs(g["tok_s"] - 64) < 1e-9 and abs(g["ttft_ms"] - 750) < 1e-9 and abs(g["ttft_max_ms"] - 1000) < 1e-9, g)

here = os.getcwd(); tmp = tempfile.mkdtemp(); os.chdir(tmp)
raw = C.raw_round(serve([body]), "s", ["q"]); C.save_raw("x.json.gz", raw, {"a": 1})
check("raw survives a parser failure", C.load_raw("x.json.gz")[1][0]["chunks"] == raw[0]["chunks"])
Q = json.load(open(here + "/questions.json")); plan = B.plan()
check("plan has 84 servers, 3 blocks starting with each engine", len(plan) == 84 and all(sum(1 for i in range(0, 84, 2) if plan[i][1:3] == mc and plan[i][3] == "blood") == 3 for mc in B.COND) and plan == B.plan())
qs = [q for k in Q for r in (Q[k] if isinstance(Q[k][0], list) else [Q[k]]) for q in r]
check("questions all different", len(qs) == len(set(qs)))

T0 = "2026-12-27 11:00:00"
def info(out, **kw):
    root, name = out.split("/"); p = name.split("-"); m = "3b" if "3b" in p else "8b"; last = p[-1]
    e = last if last in ("blood", "llama") else "llama"; v = last if last in B.PILOT else "default"
    c = "A" if p[0] == "solo" else p[p.index(m) + 1]
    json.dump({"files": B.files(), "engine": e, "model": m, "cond": c, "variant": v, "started": "2026-12-27 %s:00:00" % ("12" if "rerun" in p else "10"), **kw}, open(out + "/info.json", "w"))
def build(root, out, sets, c, dt, first=0.5, edit=None):
    os.makedirs(out); k = B.SLOTS[c]; info(out); open(out + "/COMPLETE", "w").close()
    for name, asks in [("warm", Q["warm"][:k])] + [("round%02d" % i, r[:k]) for i, r in enumerate(sets)]:
        rr = [{"status": 200, "due": 0.0, "sent": 0.0, "error": None, "chunks": [(dt * first, txt("A tale of %s." % B.topic(a))), (dt, txt(" More.") + FIN() + USE() + DONE)]} for a in asks]
        if c == "D" and name != "warm":
            for i, x in enumerate(rr): x.update(due=0.25 * i, sent=0.25 * i, chunks=[(t + 0.25 * i, b) for t, b in x["chunks"]])
        if edit: edit(out, name, rr)
        C.save_raw(out + "/" + name + ".json.gz", rr, {"asks": asks, "gap": 0})
KEYS = ["%s-%s-%s" % (m, c, e) for m, c in B.COND for e in ("blood", "llama")]
def approve(count=lambda t: 128, **kw):
    d = {}
    for m in ("3b", "8b"): d.update(B.recount(count, m))
    json.dump(d, open("retok.json", "w"))
    json.dump({**B.GATES, "recount": B.hashlib.sha256(open("retok.json", "rb").read()).hexdigest(), **{k: "ok" for k in KEYS}, **kw}, open("checks.json", "w"))
def result():
    B.score(Q); return json.load(open("score.json"))
def runs(speed, edit=None, first=lambda e: 0.5):
    shutil.rmtree("run", ignore_errors=True)
    for b, m, c, e in plan: build("run", "run/%s-%s-b%d-%s" % (m, c, b, e), Q["run"], c, 1 / speed(b, m, c, e), first(e), edit)
def fake(speed, edit=None, first=lambda e: 0.5, **kw):
    runs(speed, edit, first); approve(**kw); return result()
fast = lambda b, m, c, e: 2.0 if e == "blood" else 1.0
no = lambda s, k: s[k]["verdict"] == "no claim"
def at(folder, rnd, fn):
    def f(out, name, rr):
        if out == "run/" + folder and name == rnd: fn(rr)
    return f
def smokes():
    shutil.rmtree("smoke", ignore_errors=True)
    for e in ("blood", "llama"):
        for m in ("3b", "8b"): build("smoke", "smoke/solo-%s-%s" % (m, e), [[q] for r in Q["run"] for q in r], "A", 1.0)
        for m, c in B.COND: build("smoke", "smoke/load-%s-%s-%s" % (m, c, e), [Q["smoke"]], c, 1.0)
def refused(fn):
    try: fn(); return False
    except (ValueError, SystemExit): return True
def freeze(files={}, **kw): json.dump({"best": {**{m + c: "default" for m, c in B.COND}, **kw}, "files": files}, open("frozen.json", "w"))
B.files = lambda: {}; freeze(); smokes()
s = fake(fast); check("blood twice as fast is called right in every condition", all(x["verdict"].startswith("llama.blood faster") and abs(x["median_ratio"] - 2) < 1e-6 and not x["replies_to_read_first"] for x in s.values()), s)
s = fake(lambda b, m, c, e: 1.0 if e == "blood" else 2.0); check("llama.cpp twice as fast is called right", all(x["verdict"].startswith("llama.cpp faster") for x in s.values()))
s = fake(lambda b, m, c, e: 1.0 if e == "llama" else (0.9 if b == 4 else 1.5)); check("one block the other way gives no clear difference", all(x["verdict"] == "no clear difference" for x in s.values()))
s = fake(fast, first=lambda e: 0.9 if e == "blood" else 0.1); check("D is decided by first text, not token rate", s["8b-D"]["verdict"] == "llama.cpp faster to first text" and s["8b-B"]["verdict"] == "llama.blood faster", s["8b-D"])
s = fake(fast, at("8b-C-b2-blood", "round01", lambda rr: rr[5].update(chunks=rr[5]["chunks"][:1]))); check("one cut-off reply blocks only its condition", no(s, "8b-C") and not no(s, "8b-B"))
s = fake(fast, at("8b-C-b2-blood", "warm", lambda rr: rr.pop())); check("a short warmup blocks the claim", no(s, "8b-C"))
sw = lambda a, b: lambda rr: rr[0].update(chunks=[(t, x.replace(a, b)) for t, x in rr[0]["chunks"]])
s = fake(fast, at("3b-B-b0-llama", "round00", sw(b"3100", b"3101"))); check("prompt count mismatch blocks the claim", no(s, "3b-B"))
def noprompt(out, name, rr):
    if out.startswith("run/3b-B-b0") and name == "round00": sw(b'"prompt_tokens": 3100, ', b"")(rr)
s = fake(fast, noprompt); check("prompt count missing on both engines blocks the claim", no(s, "3b-B"))
s = fake(fast, at("3b-B-b1-blood", "round02", lambda rr: rr[3]["chunks"].__setitem__(0, (rr[3]["chunks"][0][0], txt("A tale of a fox."))))); check("reply about another agent's topic is flagged to read", ["run/3b-B-b1-blood", "round02", 3] in s["3b-B"]["replies_to_read_first"])
s = fake(fast, **{"8b-D-blood": "garbage"}); check("voided output blocks the claim", no(s, "8b-D") and not no(s, "8b-B"))
s = fake(fast, **{"kv-blood": "f32"}); check("KV precision mismatch blocks every claim", all(no(s, k) for k in s))
runs(fast); approve(count=lambda t: 3); check("lost text in smoke replies stops scoring", refused(result))
runs(fast, at("3b-A-b0-blood", "round00", lambda rr: rr[0]["chunks"].insert(1, (0.3, txt(" Lost."))))); approve(count=lambda t: 3 if "Lost" in t else 128); check("lost text in one measured reply stops scoring", refused(result))
runs(fast); approve(); freeze({"x": "changed"}); check("a file changed after freezing stops scoring", refused(result)); freeze()
check("reading replies computes no speeds", all("tok_s" not in x and "ttft_ms" not in x for x in B.read("run/8b-C-b0-blood").values()))
runs(fast); shutil.move("run", "keep"); approve(); shutil.move("keep", "run"); check("a recount made before the runs stops scoring", refused(result))
runs(fast); approve(); runs(fast, at("3b-A-b0-blood", "round00", lambda rr: rr[0]["chunks"].insert(1, (0.3, txt(" Changed."))))); check("a reply changed after the recount stops scoring", refused(result))
runs(fast); approve(); ck = json.load(open("checks.json")); del ck["8b-B-llama"]; json.dump(ck, open("checks.json", "w")); s = result(); check("unread replies block the claim", no(s, "8b-B") and not no(s, "8b-C"))
runs(fast, at("8b-C-b2-blood", "round01", lambda rr: rr[5].update(chunks=rr[5]["chunks"][:1])))
for e in ("blood", "llama"): build("run", "run/8b-C-b2-rerun-" + e, Q["run"], "C", 0.5 if e == "blood" else 1.0)
json.dump({"8b-C-b2": {"cause": "power", "logged": T0}}, open("rerun.json", "w")); approve(); s = result(); os.remove("rerun.json")
check("a logged rerun replaces the block and keeps the original", s["8b-C"]["verdict"] == "llama.blood faster" and s["8b-C"]["replaced_blocks"]["8b-C-b2"]["blood"] is None, s["8b-C"]["why_no_claim"])
cut = lambda rr: rr[0].update(chunks=rr[0]["chunks"][:1])
s = fake(fast, at("8b-C-b0-blood", "round00", cut)); check("a cut-off reply in the first block blocks the claim but keeps the other five ratios", no(s, "8b-C") and len(s["8b-C"]["ratios"]) == 5, s["8b-C"]["why_no_claim"])
runs(fast, at("8b-C-b0-blood", "round00", cut))
for e in ("blood", "llama"): build("run", "run/8b-C-b0-rerun-" + e, Q["run"], "C", 0.5 if e == "blood" else 1.0)
json.dump({"8b-C-b0": {"cause": "power", "logged": T0}}, open("rerun.json", "w")); approve(); s = result(); os.remove("rerun.json")
check("a rerun of the first block is not spoiled by the original", s["8b-C"]["verdict"] == "llama.blood faster", s["8b-C"]["why_no_claim"])
runs(fast, at("8b-C-b0-blood", "round00", lambda rr: rr[0]["chunks"].insert(1, (0.3, txt(" Lost.")))))
for e in ("blood", "llama"): build("run", "run/8b-C-b0-rerun-" + e, Q["run"], "C", 0.5 if e == "blood" else 1.0)
json.dump({"8b-C-b0": {"cause": "power", "logged": T0}}, open("rerun.json", "w")); approve(count=lambda t: 3 if "Lost" in t else 128)
check("lost text in a replaced original block stops scoring", refused(result)); os.remove("rerun.json")
def move(i, d):
    return lambda rr: rr[i].update(sent=rr[i]["sent"] + d, chunks=[(t + d, b) for t, b in rr[i]["chunks"]])
def together(rr):
    for i in range(8): move(i, -0.25 * i)(rr)
s = fake(fast, at("8b-D-b3-llama", "round01", together)); check("staggered agents that all start together block the claim", no(s, "8b-D") and not no(s, "8b-B"), s["8b-D"]["why_no_claim"])
s = fake(fast, at("8b-B-b3-llama", "round01", move(5, 0.2))); check("one late agent in a together round blocks the claim", no(s, "8b-B") and not no(s, "8b-D"), s["8b-B"]["why_no_claim"])
def uneven(rr): move(1, 0.04)(rr); move(2, -0.04)(rr)
s = fake(fast, at("8b-D-b3-llama", "round01", uneven)); check("uneven spacing between two agents blocks the claim", no(s, "8b-D"), s["8b-D"]["why_no_claim"])
def straddle(rr): move(1, -0.049)(rr); move(2, 0.049)(rr)
s = fake(fast, at("8b-B-b3-llama", "round01", straddle)); check("together starts spread over 98 ms block the claim", no(s, "8b-B") and not no(s, "8b-C"), s["8b-B"]["why_no_claim"])
def both(out, name, rr):
    if out.startswith("run/3b-B"):
        for x in rr: x["chunks"] = [(t, b.replace(b"3100", b"3050")) for t, b in x["chunks"]]
s = fake(fast, both); check("both engines agreeing on a count that differs from smoke blocks the claim", no(s, "3b-B") and not no(s, "3b-A"))
os.remove("score.json"); approve()
check("measured runs may start when everything is complete", not refused(lambda: B.ready(Q)))
argv = sys.argv; sys.argv = ["bench.py", "rerun", "8b-C-b2", "power", "--dry"]; B.rerun(Q); check("a dry rerun writes nothing", not os.path.exists("rerun.json"))
sys.argv = ["bench.py", "rerun", "8b-C-b9", "power"]; check("a mistyped rerun is refused and not logged", refused(lambda: B.rerun(Q)) and not os.path.exists("rerun.json"))
os.rename("frozen.json", "f"); json.dump({"best": {}, "files": {"x": "y"}}, open("frozen.json", "w")); sys.argv[2] = "8b-C-b2"; check("a refused start does not use up the rerun", refused(lambda: B.rerun(Q)) and not os.path.exists("rerun.json")); os.rename("f", "frozen.json"); sys.argv = argv
os.remove("smoke/solo-3b-llama/round47.json.gz"); check("one missing smoke reply stops the measured runs", refused(lambda: B.ready(Q))); smokes()
open("smoke/load-8b-C-blood/FAILED", "w").close(); check("a failed smoke server stops the measured runs", refused(lambda: B.ready(Q))); smokes()
json.dump({"files": {"x": "old"}}, open("smoke/solo-3b-blood/info.json", "w")); check("a smoke folder made with other files stops the measured runs", refused(lambda: B.ready(Q)))
check("a folder made with other files is not reused", refused(lambda: B.go([("smoke/solo-3b-blood", {"engine": "blood"})]))); smokes()
json.dump({"files": {"x": "old"}}, open("run/3b-A-b0-blood/info.json", "w")); s = result(); check("a measured folder made with other files blocks the claim", no(s, "3b-A") and not no(s, "3b-C")); os.remove("score.json")
info("run/8b-A-b0-llama", variant="fa_cb"); s = result(); check("a measured folder run with another setting blocks the claim", no(s, "8b-A") and not no(s, "3b-C")); os.remove("score.json"); info("run/8b-A-b0-llama")
s = result(); before = no(s, "8b-B"); os.remove("score.json")
os.remove("run/8b-B-b0-blood/COMPLETE"); s = result(); check("an interrupted measured session blocks the claim", not before and no(s, "8b-B") and not no(s, "3b-C"), s["8b-B"]["why_no_claim"]); os.remove("score.json"); open("run/8b-B-b0-blood/COMPLETE", "w").close()
os.remove("smoke/load-3b-B-llama/COMPLETE"); check("an interrupted smoke session stops the measured runs", refused(lambda: B.ready(Q))); smokes()
for e in ("blood", "llama"): shutil.move("run/8b-C-b2-" + e, "hold-" + e)
argv = sys.argv; sys.argv = ["bench.py", "rerun", "8b-C-b2", "power", "--dry"]; check("a block that never started cannot be rerun", refused(lambda: B.rerun(Q))); sys.argv = argv
for e in ("blood", "llama"): build("run", "run/8b-C-b2-rerun-" + e, Q["run"], "C", 0.5 if e == "blood" else 1.0)
json.dump({"8b-C-b2": {"cause": "power", "logged": T0}}, open("rerun.json", "w")); approve(); s = result(); check("a replacement for a block that never started blocks the claim", no(s, "8b-C")); os.remove("rerun.json"); os.remove("score.json")
for e in ("blood", "llama"): shutil.move("hold-" + e, "run/8b-C-b2-" + e)
approve(); s = result(); check("replacement folders without a log entry block the claim", no(s, "8b-C") and not no(s, "8b-B")); os.remove("score.json")
argv = sys.argv; sys.argv = ["bench.py", "rerun", "8b-C-b2", "power", "--dry"]; check("rerun is refused when replacement folders exist", refused(lambda: B.rerun(Q))); sys.argv = argv
for cause, want in (("slow", True), ("power", False)):
    json.dump({"8b-C-b2": {"cause": cause, "logged": T0}}, open("rerun.json", "w")); s = result(); check("logged cause %s gives %s" % (cause, "no claim" if want else "a claim"), no(s, "8b-C") == want, s["8b-C"]["why_no_claim"]); os.remove("score.json")
for t in ("x", None, "2026-12-27 09:00:00", "2026-12-27 13:00:00"):
    json.dump({"8b-C-b2": {"cause": "power", "logged": t}}, open("rerun.json", "w")); s = result(); check("rerun logged at %s is refused" % t, no(s, "8b-C") and not no(s, "8b-B")); os.remove("score.json")
json.dump({"8b-C-b2": {"cause": "power", "logged": T0}}, open("rerun.json", "w")); info("run/8b-C-b2-blood", variant="fa_cb"); s = result(); check("a replaced original with other settings blocks the claim", no(s, "8b-C")); os.remove("score.json"); info("run/8b-C-b2-blood")
info("run/8b-C-b2-llama", started=None); s = result(); check("a rerun counts if one original server started", not no(s, "8b-C"), s["8b-C"]["why_no_claim"]); os.remove("score.json")
info("run/8b-C-b2-blood", started=None); s = result(); check("a rerun is refused if no original server started", no(s, "8b-C") and not no(s, "8b-B")); os.remove("score.json")
for e in ("blood", "llama"): info("run/8b-C-b2-" + e)
os.remove("rerun.json")
approve(**{"prompt-check": "no"}); check("a missing prompt check stops the measured runs", refused(lambda: B.ready(Q)))
approve(); freeze(**{"8bB": "fa_cb", "8bD": "fa_cb"}); check("a chosen setting without its own smoke run stops the measured runs", refused(lambda: B.ready(Q)))
for c in "BD": build("smoke", "smoke/win-8b-%s-fa_cb" % c, [Q["smoke"]], c, 1.0); info("smoke/win-8b-%s-fa_cb" % c, variant="default" if c == "D" else "fa_cb")
check("a winner smoke run with the wrong setting is refused", refused(lambda: B.ready(Q)))
info("smoke/win-8b-D-fa_cb"); check("winner smoke runs with the right setting are accepted", not refused(lambda: B.ready(Q)))
freeze(**{"8bD": "fa_cb"}); check("D with a setting other than B is refused", refused(lambda: B.ready(Q))); freeze()
rate = {"default": 1.0, "fa_cb": 2.0, "fa_cb_kvu": 9.0}
def cutone(out, name, rr):
    if "kvu" in out and name == "round01": rr[0]["chunks"] = rr[0]["chunks"][:1]
for m, c in B.COND:
    if c != "D":
        for v, x in rate.items(): build("pilot", "pilot/%s-%s-%s" % (m, c, v), Q["pilot"], c, 1 / x, edit=cutone)
approve(count=lambda t: 3); check("lost text in the pilot stops the choice", refused(lambda: B.choose(Q, list(rate)))); approve()
check("pilot picks the fastest valid setting, not one with a cut-off reply", set(B.choose(Q, list(rate)).values()) == {"fa_cb"})
shutil.rmtree("pilot/3b-A-fa_cb"); build("pilot", "pilot/3b-A-fa_cb", Q["pilot"], "A", 0.5, edit=lambda out, name, rr: sw(b"3100", b"3050")(rr)); approve()
json.dump({"files": {"x": "old"}}, open("pilot/3b-B-fa_cb/info.json", "w")); check("a pilot folder made with other files stops the choice", refused(lambda: B.choose(Q, list(rate)))); info("pilot/3b-B-fa_cb")
check("a pilot setting with a different prompt count stops the choice", refused(lambda: B.choose(Q, list(rate))))
real_session, B.REST = B.session, 0
def meddle(out, snap=None, **kw): os.makedirs(out); open("shared.txt", "w").write("changed " + out)
B.session = meddle; check("an input changed mid-session fails that session and stops the batch", refused(lambda: B.go([("t1", {"engine": "blood"}), ("t2", {"engine": "blood"})])) and os.path.exists("t1/FAILED") and not os.path.exists("t2")); check("an input changed in the last session also stops with an error", refused(lambda: B.go([("t3", {"engine": "blood"})])) and not os.path.exists("t3/COMPLETE")); B.session = real_session
def crash(out, snap=None, **kw): meddle(out); raise RuntimeError("server did not start")
B.session = crash; check("an input change hidden behind a crash still stops with an error", refused(lambda: B.go([("t4", {"engine": "blood"})])) and os.path.exists("t4/FAILED")); B.session = real_session
class Srv:
    def __init__(self, *a): self.port = TOK; self.proc = None
    def close(self): pass
def tokserver(status):
    import http.server
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = len(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["content"].split()); b = json.dumps({"tokens": [0] * n}).encode()
            self.send_response(status); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=h.serve_forever, daemon=True).start(); return h.server_port
C.Server = Srv; shutil.rmtree("run"); shutil.rmtree("pilot"); shutil.rmtree("smoke"); build("run", "run/3b-A-b0-blood", Q["run"], "A", 1.0)
TOK = tokserver(200); B.retok(Q); d = json.load(open("retok.json")); check("retok counts every saved reply through /tokenize", len(d) == 4 and all(v[1] == 128 and v[2] < 10 for v in d.values()), d)
TOK = tokserver(500)
try: B.retok(Q); ok = False
except RuntimeError: ok = True
check("a tokenizer error stops the recount", ok)
os.chdir(here); shutil.rmtree(tmp)
print("ALL PASS" if not fails else "%d FAILED" % fails); raise SystemExit(bool(fails))
