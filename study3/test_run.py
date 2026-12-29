"""Offline tests for study 3. A small fake server stands in for both engines; the real client, runner and scoring are used."""
import collections, glob, json, os, shutil, sys, tempfile, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, H + "/../harness"]
import client as C, bench as B, follow as F, run as R
os.chdir(tempfile.mkdtemp()); bad = []
def check(name, ok, info=""):
    print("PASS" if ok else "FAIL", name, "" if ok else info, flush=True); ok or bad.append(name)
def stops(f, word=""):
    try: f()
    except (F.Stop, C.SafetyStop, SystemExit) as e: return word in str(e) or "said: " + str(e)
    except Exception as e: return "raised %r" % e
    return "did not stop"
def expect(name, f, word=""): r = stops(f, word); check(name, r is True, r)
FAKE = r"""
import http.server, json, os, sys, time
arm, line, wait, small, X = sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5][:2] == "3b", json.load(open("candidates.json"))["tokens"]
class S(http.server.ThreadingHTTPServer): request_queue_size = 64
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): b = json.dumps({"steps": 5} if arm == "blood" else {}).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        mode = open("mode").read() if os.path.exists("mode") else ""
        if self.path == "/tokenize":
            n = len(d["content"].split()) + (3 if mode == "count" else 0)
            b = json.dumps({"tokens": [0] * n}).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if mode == "500": self.send_response(500); self.send_header("Content-Length", "0"); self.end_headers(); return
        q, limit = d["messages"][1]["content"], d["max_tokens"]
        stop = 31 if mode == "stop31" else 639 if os.path.exists("weak") and q in open("weak").read().split("\n") else 10**9
        n = min(limit, stop); ended = limit > stop
        words = [q.split()[0]] + ["w%d" % i for i in range(1, n)]
        if small and n > 1: words[1] = "zqx"
        if arm != "blood" and len(q) % 3 == 0 and n > 40 and limit < 600: words[40] = "other"
        self.send_response(200); self.end_headers(); time.sleep(wait)
        e = lambda x: b"data: " + json.dumps(x).encode() + b"\n\n"
        k = n - 1 if mode == "cut" else n
        self.wfile.write(b"".join(e({"choices": [{"delta": {"content": (" " if i else "") + w}, "finish_reason": None}]}) for i, w in enumerate(words)))
        self.wfile.write(e({"choices": [{"delta": {}, "finish_reason": "stop" if ended else "length"}]}) + e({"choices": [], "usage": {"prompt_tokens": X[q], "completion_tokens": k + (ended and arm != "blood")}}))
        if mode != "broken": self.wfile.write(b"data: [DONE]\n\n")
print("other settings" if os.path.exists("mode") and open("mode").read() == "otherlog" else line, flush=True); S(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""
def mode(m=""): open("mode", "w").write(m)
shutil.copy(H + "/candidates.json", "candidates.json"); shutil.copy(H + "/../record/shared_3072.txt", "shared.txt"); open("engine", "w").write("x")
os.mkdir("models"); [open(f"models/{m}.gguf", "w").write("x") for m in ("3b", "8b")]
json.dump({f: F.sha(f) for f in ("engine", "shared.txt")}, open("phase1.json", "w")); json.dump({f: F.sha(f) for f in ("candidates.json", "phase1.json")}, open("approved.json", "w"))
can = json.load(open("candidates.json"))

# commands
a, b, c = (" ".join(R.command(x, "8b:16")[0]) for x in R.ARMS)
check("16-agent commands match the plan", "--agents 16 --ctx 4096 --tail 1024 --no-think" in a and "-np 16 -c 65536 --jinja -ctk f16 -ctv f16 -cram 0" in b and "-np 16 -c 20480 --jinja -ctk f16 -ctv f16 -fa on -cb -kvu -cram 0" in c)
check("8-agent and solo sizes match the plan", "-c 12288" in " ".join(R.command("shared", "8b:8")[0]) and "-c 5120" in " ".join(R.command("shared", "3b:1")[0]) and "-c 4096" in " ".join(R.command("separate", "3b:1")[0]) and "-c 32768" in " ".join(R.command("separate", "8b:8")[0]))

# schedule
p = R.plan(); by = collections.defaultdict(list)
for i, (bl, co, ar) in enumerate(p): by[co, bl].append(ar)
check("216 sessions, 108 a day, repeatable", len(p) == 216 == len(set(p)) and sum(x[0] < 3 for x in p) == 108 and p == R.plan())
check("each day every arm is first, second and third once", all({by[co, bl][k] for bl in d} == set(R.ARMS) for co in R.COND for d in R.DAYS.values() for k in range(3)))
check("all six orders are used once per condition", all(len({tuple(by[co, bl]) for bl in range(6)}) == 6 for co in R.COND))
bank = {"q70": can["q70"][:96], "q240": can["q240"][:32]}; json.dump(bank, open("picked.json", "w"))
J = {**R.jobs_of("day1"), **R.jobs_of("day2")}
n = lambda f: sum(len(g) for s in J.values() for r in s["rounds"] if f(s, r) for g in r[2])
check("8,640 replies: 1,728 first, 5,184 later, 1,728 continuous", (n(lambda s, r: 1), n(lambda s, r: r[0] == "first"), n(lambda s, r: r[0].startswith("later")), n(lambda s, r: s["cond"] == "8b-cont")) == (8640, 1728, 5184, 1728))
def same(co): return all(len({json.dumps(J[f"{'day1' if bl < 3 else 'day2'}/b{bl}-{co}-{x}"]["rounds"]) for x in R.ARMS}) == 1 for bl in range(6))
check("every arm gets identical rounds", all(map(same, R.COND)))
qs = lambda co, bl=0: [[q for g in r[2] for q, _ in g] for r in R.rounds(co, bl, bank, can["limits"])]
check("reply-length and arrival conditions share their questions", qs("8b-q70-32") == qs("8b-q70-128") == qs("8b-q70-512") == qs("8b-mid50") == qs("8b-mid250") == qs("3b-q70-32") and qs("8b-q240-128") == qs("8b-q240-512") == qs("3b-q240-512"))
check("no question repeats within a session", all(len(set(sum(qs(co, bl), []))) == len(sum(qs(co, bl), [])) for co in R.COND for bl in range(6)))
check("the first-round set rotates and the continuous halves swap", len({tuple(qs("8b-q70-32", bl)[0]) for bl in range(4)}) == 4 and qs("8b-cont", 0) == qs("8b-cont", 1)[::-1] == qs("8b-cont", 2))
check("later arrivals are 0, 0, g to 6g", R.rounds("8b-mid50", 0, bank, can["limits"])[0][3] == [0.0, 0.0, 0.05, 0.1, 0.15000000000000002, 0.2, 0.25, 0.30000000000000004])
L = can["limits"]
check("continuous limits: twice each, 3/3/2 every turn, at most 4 level after turns 2 to 5", all(sorted(x) == [32, 32, 128, 128, 512, 512] for x in L) and all(sorted(collections.Counter(x[k] for x in L).values()) == [2, 3, 3] for k in range(6)) and all(max(collections.Counter(sum(x[:k]) for x in L).values()) <= 4 for k in range(2, 6)))
os.remove("picked.json")

# llama.blood's steps
def ps(used, offs=[0.0] * 8, fin="length"): return R.prefix_steps([{"steps": used}] + [{}] * 7, [{"prompt_tokens": 3101 + 70 + i, "tokens": 32, "finish": fin} for i in range(8)], ("r", "", [[["q", 32]]] * 8, offs))
check("shared prompt steps: 7 unread, 0 reused, unknown for later arrivals and llama.cpp", (ps([10, 10 + 7 + 77 + 31]), ps([10, 10 + 77 + 31]), ps([10, 10 + 77 + 32], fin="stop"), ps([10, 99], [0, 0, 1, 2, 3, 4, 5, 6]), ps([None, None])) == (7, 0, 0, None, None))
os.mkdir("log"); PAUSE = ["KV cache is full, pausing the request to recompute it later", "no slot is available, defer task, id_task = 3", "stopped due to running out of context capacity", "failed to find free space in the KV cache"]
def pa(x): open("log/server.log", "w").write(x); return R.pauses("log")
check("every kind of pause message is counted, a normal log gives none", [pa(x) for x in PAUSE] == [1] * 4 and pa("stop processing: n_tokens = 9, truncated = 0") == 0)

# the one token count
E = lambda fin, rep, cnt, lim: R.effective({"finish": fin, "tokens": rep}, cnt, lim)
check("31 tokens at limit 32 counts as 31 however it was reported", E("stop", 31, 31, 32) == E("stop", 32, 31, 32) == 31)
check("a stop at the limit is complete, a recount above the limit is refused", E("stop", 32, 32, 32) == 32 and [E("stop", a, b, n) for n in (32, 640) for a, b in ((n - 1, n + 1), (n, n + 1), (n, n + 2))] == [None] * 6)
check("length uses the reported count, which must be the limit", E("length", 128, 127, 128) == 128 and E("length", 127, 127, 128) is None)
check("refused: 3 apart, none, over the limit, other finish", [E("stop", 30, 33, 40), E("stop", 1, 0, 40), E("stop", 33, 31, 32), E("length", 128, 125, 128), E(None, 5, 5, 9), E("stop", None, 5, 9), E("stop", 0, 1, 9)] == [None] * 7)
check("639 is short of the screening limit and 640 is not", E("stop", 640, 639, 640) == 639 < R.SOLO == E("stop", 640, 640, 640))

# schedule checks on made-up rounds
Q8, OFF = can["q70"][:8], {None: [0.0] * 8, 0.05: [0.0] + [0.05 * i for i in range(7)], 0.25: [0.0] + [0.25 * i for i in range(7)]}
ev = lambda d: b"data: " + json.dumps(d).encode() + b"\n\n"
def one(q, lim, s, end=None, finish="length", tok=None, text="x", done=True):
    b = ev({"choices": [{"delta": {"content": text}, "finish_reason": finish}]}) + ev({"choices": [], "usage": {"prompt_tokens": can["tokens"][q], "completion_tokens": lim if tok is None else tok}}) + (b"data: [DONE]\n\n" if done else b"")
    return {"status": 200, "due": s, "sent": s, "end": s + 1 if end is None else end, "error": None, "chunks": [(s + 0.9, b)]}
def verdict(t, gap=None, **k):
    ag = [[[q, 128]] for q in Q8]; recs, b = R.round_problems({}, [one(q, 128, s, **(k if i == 0 else {})) for i, (q, s) in enumerate(zip(Q8, t))], ("r", "shared.txt", ag, OFF[gap]), {})
    return b, R.timing(recs, ag)["flag"] if not b else None
for g in OFF: check(f"an exact schedule passes, gap {g}", verdict([64 + o + (0.0005 if i else 0) * (g is None) for i, o in enumerate(OFF[g])], g) == ([], False))
check("a pair 4 ms apart is kept and flagged, 3.9 is not", verdict([64] + [64 + 0.00390625] * 7) == ([], False) and verdict([64] + [64 + 0.0040283203125] * 7) == ([], True))
check("a late third agent does not flag the pair", verdict([64, 64] + [64.03] * 6) == ([], False))
check("a group over 50 ms apart stops, 49 does not", bool(verdict([64] * 7 + [64.0508])[0]) and not verdict([64] * 7 + [64.049])[0])
check("a 21 ms miss at g = 50 stops, 19 does not", bool(verdict([64 + o + 0.021 * (i == 4) for i, o in enumerate(OFF[0.05])], 0.05)[0]) and not verdict([64 + o + 0.019 * (i == 7) for i, o in enumerate(OFF[0.05])], 0.05)[0])
check("a 51 ms miss at g = 250 stops, 49 does not", bool(verdict([64 + o + 0.051 * (i == 4) for i, o in enumerate(OFF[0.25])], 0.25)[0]) and not verdict([64 + o + 0.049 * (i == 7) for i, o in enumerate(OFF[0.25])], 0.25)[0])
check("a lone 25 ms opening miss is kept and flagged, 51 ms stops", verdict([64 + x / 1000 for x in (0, 25, 60, 110, 160, 210, 260, 310)], 0.05) == ([], True) and bool(verdict([64, 64.051] + [64 + o for o in OFF[0.25][2:]], 0.25)[0]))
z = [64.0] * 8
check("a stop is held, not refused", verdict(z, finish="stop", tok=100) == ([], False))
for name, k in (("a short length finish", dict(tok=127)), ("a stop over the limit", dict(finish="stop", tok=129)), ("no tokens", dict(finish="stop", tok=0)), ("another finish", dict(finish="tool")), ("empty text", dict(text=" ")), ("a stream without its end mark", dict(done=False))): check("stops the batch: " + name, bool(verdict(z, **k)[0]))
ag = [[[q, 32], [r, 32]] for q, r in zip(can["q70"][:8], can["q70"][8:16])]
def cont(delay, pair=0.0):
    raw = [x for i, g in enumerate(ag) for x in (one(g[0][0], 32, 64 + pair * (i > 0), 65.0), one(g[1][0], 32, 65 + (delay if i == 5 else 0.001), 67.0))]
    recs, b = R.round_problems({}, raw, ("pass1", "shared.txt", ag, [0.0] * 8), {}); return b, R.timing(recs, ag)["flag"]
check("a refill of exactly 50 ms is fine, over 50 is flagged and kept", R.REFILL == 0.05 and cont(0.046875) == ([], False) and cont(0.0625) == ([], True))
check("a pass with both a late pair and a late refill is kept and flagged", cont(0.3, 0.0078125) == ([], True))

# labels
def arm(v, n=24, limit=128, count=None, el=None, flag=(), early=0): return [{"value": v, "elapsed": el or 1000 / v, "flag": i in flag, "replies": [{"limit": limit, "count": (count or limit - 1) if i == 0 and k < early else limit} for k in range(n)]} for i in range(6)]
V = lambda x, y, ph="later", **k: R.compare(x, y, ph, k.pop("void", None), **k)["verdict"]
check("faster only when all six agree", V(arm(11), arm(10)) == "llama.blood faster" and V(arm(10), arm(11)) == "llama.cpp faster" and V(arm(11)[:5] + arm(9)[:1], arm(10)) == "no clear difference")
check("first rounds use time, and above 1 still favours llama.blood", V(arm(10, 8, el=1), arm(99, 8, el=3), "first") == "llama.blood faster")
check("a flagged block removes the label in either arm, only for that pair", V(arm(11, flag=(3,)), arm(10)) == V(arm(11), arm(10, flag=(5,))) == "no label" and V(arm(11), arm(10)) == "llama.blood faster")
check("1 early reply of 144 is allowed, 2 are not", V(arm(20, early=1), arm(10)) == "llama.blood faster" and V(arm(20, early=2), arm(10)) == "no label" and V(arm(20), arm(10, early=2)) == "no label")
check("2 of 288 are allowed, 3 are not", V(arm(20, 48, early=2), arm(10, 48)) == "llama.blood faster" and V(arm(20, 48, early=3), arm(10, 48)) == "no label")
check("none is allowed in a first round of 8 or 16", V(arm(20, 8, early=1), arm(10, 8), "first") == V(arm(20, 16, early=1), arm(10, 16), "first") == "no label")
check("many missing tokens remove the label", R.short([{"limit": 128, "count": 1}] + [{"limit": 128, "count": 128}] * 60) and not R.short([{"limit": 128, "count": 127}] + [{"limit": 128, "count": 128}] * 143))
def mixed(v, e): return [{"value": v, "elapsed": 1000 / v, "flag": False, "replies": [{"limit": m, "count": m - (e and i == 0 and m == 32 and k == 0)} for m in (32, 128, 512) for k in range(16)]} for i in range(6)]
check("continuous use is checked for each limit, so 1 of 96 is too many", V(mixed(11, 1), mixed(10, 0), "pass1") == "no label" and V(mixed(11, 0), mixed(10, 0), "pass2") == "llama.blood faster" and not R.short([r for b in mixed(11, 1) for r in b["replies"]]))
check("one allowed early reply needs elapsed time to agree", V(arm(1.003, el=1.001, early=1), arm(1, el=1.0)) == "no label" and V(arm(1.003, el=1.001), arm(1, el=1.0)) == "llama.blood faster")
check("a rejected reply blocks any claim, three blocks never get a label", V(arm(11), arm(10), void=["x"]).startswith("no claim") and V(arm(11)[:3], arm(10)[:3], labels=False) == "no label")
check("the pooled 95th percentile is the 92nd of 96", R.spread(range(1, 97))["p95"] == 92)
check("a reply under 16 pieces has no 16th-piece time", R.spread([None, 3.0]) == {"n": 1, "median": 3.0, "p95": 3.0, "worst": 3.0})

# day 2 start
day = time.mktime((2026, 12, 29, 9, 0, 0, 0, 0, -1)); check("day 2 needs another date and 12 hours", stops(lambda: R.rested(day, day + 13 * 3600)) is True and stops(lambda: R.rested(day + 13 * 3600, day + 20 * 3600)) is True and stops(lambda: R.rested(day, day + 24 * 3600)) == "did not stop")

# sending through the real client
real_cmd, WAIT = R.command, {"blood": 0.02, "separate": 0.05, "shared": 0.004}
def fake(arm, size): return [sys.executable, "-c", FAKE, "{port}", arm, R.settings_line(arm, size), str(WAIT[arm]), size], {}
C_vitals = {"t": 0, "swap": 0, "pressure": 1, "disk_free": 50 * C.GIB}
slow = [0.0]
def reading(): time.sleep(slow[0]); return {**C_vitals, "t": time.time()}
R.real_vitals = reading
OK = {"powermode": "0", "power": "Now drawing from 'AC Power'", "game": "0", "models_running": []}; now = dict(OK)
F.machine = lambda: dict(now); F.REST = 0; R.command = F.command = fake; R.footprint = lambda pid: "phys_footprint: 100 B\nphys_footprint_peak: 200 B\n"
mode(); C.BASELINE = "swap-baseline-test.json"; slow[0] = 0.1
srv = R.Server(fake("blood", "8b:8")[0], "send.log"); F.release()
try:
    for g in OFF:
        spec = ("r", "shared.txt", [[[q, 128]] for q in Q8], OFF[g]); res = [R.round_problems({}, R.send_round(srv.port, "s", spec[2], OFF[g]), spec, {}) for _ in range(8)]
        late = max((abs(r[i]["sent"] - r[0]["sent"] - OFF[g][i]) for r, _ in res for i in range(2, 8)), default=0) if g else 0; print("latest later arrival, ms:", round(late * 1e3, 3))
        t = [R.timing(r, spec[2])["pair_ms"] for r, _ in res]; check(f"real sends keep the schedule while the machine is read, gap {g}", not any(b for _, b in res) and sorted(t)[4] < 4, (t, [b for _, b in res if b][:1]))
    spec = R.rounds("8b-cont", 0, bank, L)[0]; raw = R.send_round(srv.port, "s", spec[2], spec[3]); recs, b = R.round_problems({}, raw, spec, {}); t = R.timing(recs, spec[2])
    check("continuous: 48 replies, each agent waits for its own reply, delays recorded", not b and len(recs) == 48 and all(y["sent"] >= x["end"] for z in R.by_agent(recs, spec[2]) for x, y in zip(z, z[1:])) and 0 < t["refill_ms"], (b[:2], t))
    check("the guards did not trip", srv.stop is None and srv.proc.poll() is None)
finally: srv.close()
check("memory is read once, before shutdown", R.memory("send.log.memory.txt") == {"phys_footprint": 100, "phys_footprint_peak": 200}); slow[0] = 0

# full path, with fewer questions and conditions
ALL, KEEP = dict(R.COND), ("8b-q70-32", "8b-q240-128", "8b-cont", "3b-q70-32"); R.COND = {k: ALL[k] for k in KEEP}; R.PILOT = ("8b-cont",)
def ok(name, void={}): json.dump({"replies": F.text_id(R.sheet(name)[0]), "void": void}, open(name + "-ok.json", "w"))
expect("no picking before screening", R.pick, "no screening"); check("  and a refusal leaves no file", not os.path.exists("picked.json"))
weak = [can["q70"][5], can["q240"][3], can["q70"][96]]; open("weak", "w").write("\n".join(weak))  # end by themselves at 639 tokens
R.stage("solo1"); check("screening covers 576 replies", sum(1 for _ in open("solo1-recount.jsonl")) == 3 * (128 + 64))
expect("no picking before reading", R.pick, "have not been read"); t, num, _, _ = R.sheet("solo1")
check("the sheet hides arm and model", not any(w in t.lower() for w in ("blood", "llama", "separate", "shared", "8b", "3b")) and all(q in t for q in can["q70"][:96] + can["q240"][:32]))
turned = can["q70"][7]; ok("solo1", {str(next(k for k, (q, _) in num.items() if q == turned)): "loops"})
expect("replacements must be screened first", R.pick, "still need screening"); expect("the pilot waits for them too", lambda: R.stage("pilot"), "still need screening"); check("  and leaves nothing behind", not glob.glob("pilot*") and not os.path.exists("STOPPED"))
check("short and rejected questions are replaced in list order", [q for _, _, q in R.solo_state(2)[1]] == [can["q70"][96], can["q70"][97], can["q240"][32]], R.solo_state(2)[1])
R.stage("solo2"); ok("solo2"); check("a failing replacement is replaced again, on both models", [q for _, _, q in R.solo_state(3)[1]] == [can["q70"][98]] and any(o.startswith("solo2/3b") for o in R.jobs_of("solo2")))
R.stage("solo3"); ok("solo3"); expect("no picking before the pilot", R.pick, "not complete"); check("  and it leaves no file", not os.path.exists("picked.json")); P = R.screened()[0]
check("the final list has no dropped question", len(P["q70"]) == 96 and len(P["q240"]) == 32 and not {*weak, turned} & {*P["q70"], *P["q240"]} and P["q70"][5] == can["q70"][98] and P["q70"][7] == can["q70"][97])
expect("a day needs the final vote", lambda: R.stage("day1"), "final vote")
R.stage("pilot"); R.pick(); R.pilotcheck(); check("the picked list is the screened one", json.load(open("picked.json")) == P); expect("screening is over once the pilot has run", lambda: R.stage("solo4"), "not repeated")
check("the pilot saved llama.blood's steps, solo did not", "steps" in C.load_raw("pilot/8b-cont-blood/pass1.json.gz")[1][0] and "steps" not in C.load_raw(sorted(glob.glob("solo1/8b-blood/*.gz"))[0])[1][0])
check("pilot questions are never in the study", not {q for s in R.jobs_of("pilot").values() for r in s["rounds"] for g in r[2] for q, _ in g} & {*can["q70"], *can["q240"]})
json.dump({f: F.sha(f) for f in ["picked.json", "pilot-done.json"] + glob.glob("solo*-ok.json")}, open("final.json", "w"))
full = json.load(open("final.json")); json.dump({k: v for k, v in full.items() if k != "solo2-ok.json"}, open("final.json", "w")); expect("the final vote must cover every screening round", lambda: R.stage("day1"), "final vote"); json.dump(full, open("final.json", "w"))
def reset(day):
    for f in ["STOPPED", "RUNNING"] + glob.glob(day + "*"): shutil.rmtree(f) if os.path.isdir(f) else os.path.exists(f) and os.remove(f)
for m, w in (("500", "status 500"), ("cut", "finish length"), ("broken", "no [DONE]")):
    mode(m); expect("a day stops at its first failure: " + m, lambda: R.stage("day1"), w); check("  one session, kept, restart refused", len(os.listdir("day1")) == 1 and glob.glob("day1/*/FAILED") and stops(lambda: R.stage("day1"), "needs a decision") is True); reset("day1")
mode("count"); expect("counts that differ by 3 stop the day's recount", lambda: R.stage("day1"), "not confirmed"); reset("day1"); mode()
good = R.footprint; R.footprint = lambda pid: ""; expect("no memory reading stops the day", lambda: R.stage("day1"), "memory"); check("  after one session, not complete", len(os.listdir("day1")) == 1 and not glob.glob("day1/*/COMPLETE")); reset("day1"); R.footprint = good
mode("otherlog"); expect("a log without the planned settings stops the day", lambda: R.stage("day1"), "does not confirm"); check("  after one session", len(os.listdir("day1")) == 1); reset("day1"); mode()
real = F.sessions
def lose(name, jobs): real(name, jobs); os.remove(next(iter(jobs)) + "/server.log")
F.sessions = lose; expect("a log lost after its session stops the stage before the recount", lambda: R.stage("day1"), "missing or empty"); check("  no recount was started", not glob.glob("day1-recount*") and os.path.exists("STOPPED")); reset("day1"); F.sessions = real
R.stage("day1"); check("day 1 is complete and recounted", len(os.listdir("day1")) == 36 and os.path.exists("day1-recount-done.json"))
expect("day 1 runs once", lambda: R.stage("day1"), "not repeated"); expect("day 2 does not start the same day", lambda: R.stage("day2"), "calendar day"); check("  and that is not a stop", not os.path.exists("STOPPED"))
expect("day 1 cannot be scored alone while day 2 is possible", lambda: R.score(("day1",)), "only after day 2")
open("STOPPED", "w").write("2026-12-30 09:00:00 day1 x day2"); expect("another stage's stop still blocks reading", lambda: R.show("day1"), "needs a decision")
open("STOPPED", "w").write("2026-12-30 09:00:00 day2 Stop('x')"); open("RUNNING", "w").write("day2 started 2026-12-30 08:00:00"); expect("day 1 alone still needs reading", lambda: R.score(("day1",)), "have not been read"); expect("  other stages stay blocked", lambda: R.show("pilot"), "needs a decision")
R.show("day1"); check("day 1 can be read after day 2 stopped", os.path.getsize("day1-replies.txt") > 0); ok("day1"); R.score(("day1",)); os.remove("STOPPED"); os.remove("RUNNING")
check("3B replies are matched to 3B solo replies", " zqx " not in open("day1-replies.txt").read() and any(" zqx " in x for (m, _), v in R.screened()[1].items() if m == "3b" for x in v))
os.remove("score-day1.json"); open("day2-cancelled.txt", "w").write("day2 test"); expect("a cancelled day 2 cannot start", lambda: R.stage("day2"), "not repeated"); R.score(("day1",)); s = json.load(open("score-day1.json")); os.remove("score-day1.json"); os.remove("day2-cancelled.txt")
check("  and gives three ratios and no label", all(len(x["ratios"]) == 3 and "faster" not in x["verdict"] for c in s["conditions"].values() for p in c["phases"].values() for x in p["compare"].values()))
rested, R.rested = R.rested, lambda *a: None
f = sorted(glob.glob("day1/*/first.json.gz"))[0]; shutil.copy(f, "keep"); open(f, "ab").write(b"x"); expect("a changed day 1 file blocks day 2", lambda: R.stage("day2"), "changed"); shutil.copy("keep", f)
R.stage("day2"); expect("scoring needs day 2 read", R.score, "have not been read"); ok("day2"); R.score(); s = json.load(open("score.json"))
cp = {(c, p, a): x for c, r in s["conditions"].items() for p, v in r["phases"].items() for a, x in v["compare"].items()}
check("labels follow the fake speeds, unless a round was flagged", all(x["flagged_blocks"] or x["verdict"] == ("llama.blood faster" if a == "separate" else "llama.cpp faster") for (c, p, a), x in cp.items() if p != "pass1"), {k: (x["verdict"], x["ratios"]) for k, x in cp.items()})
check("phases, days, waits and memory are all reported", len(cp) == 16 and all(len(x["ratios"]) == 6 and len(x["days"]) == 2 for x in cp.values()) and s["conditions"]["8b-cont"]["phases"]["pass2"]["waits"]["blood"]["by_limit"]["32"]["all"]["n"] == 96 and s["conditions"]["8b-q70-32"]["phases"]["later"]["blocks"]["shared"][0]["memory"]["phys_footprint_peak"] == 200)
check("matched and read replies add up", all(x["replies"] >= x["matched a solo reply"] + x["to read"] and x["matched a solo reply"] and x["to read"] for x in s["replies"].values()), s["replies"])
os.remove("score.json"); _, num, where, _ = R.sheet("day2"); k = next(k for k, v in num.items() if where[v] == {"8b-q240-128"}); ok("day2", {str(k): "garbled"}); R.score(); s = json.load(open("score.json"))
check("a rejected reply blocks its own condition only", s["conditions"]["8b-q240-128"]["void"] and all("no claim" in x["verdict"] for x in s["conditions"]["8b-q240-128"]["phases"]["later"]["compare"].values()) and not s["conditions"]["8b-q70-32"]["void"])
# the same reply to the same question on both days, under different conditions, rejected on day 1 only
os.remove("score.json"); ok("day2"); real_sheet, real_ok = R.sheet, R.accepted; PAIR2 = ("q", "bad reply")
def sheet2(d): a, b, c, n = real_sheet(d); return a, b, {**c, PAIR2: {"8b-q70-32"} if d == "day1" else {"8b-cont"}}, n
R.sheet, R.accepted = sheet2, lambda d: {PAIR2: "wrong"} if d == "day1" else {}
R.score(); s = json.load(open("score.json")); R.sheet, R.accepted = real_sheet, real_ok
check("a reply rejected on one day counts on both", s["conditions"]["8b-q70-32"]["void"] and s["conditions"]["8b-cont"]["void"] and not s["conditions"]["8b-q240-128"]["void"])
os.remove("score.json"); ok("day2"); x = open("day2-recount.jsonl").read(); open("day2-recount.jsonl", "w").write(x[: x.rstrip().rfind("\n") + 1]); expect("a missing count stops scoring", R.score, "changed"); open("day2-recount.jsonl", "w").write(x)
d = sorted(os.listdir("day2"))[-1]; os.rename("day2/" + d, "gone"); expect("a missing session stops scoring", R.score, "not complete"); os.rename("gone", "day2/" + d)
text = json.load(open("candidates.json")); open("candidates.json", "a").write(" "); expect("a changed input stops scoring", R.score, "not the reviewed files")
# real early endings through both ways of reporting
json.dump(text, open("candidates.json", "w"), indent=1); json.dump({**json.load(open("approved.json")), "candidates.json": F.sha("candidates.json")}, open("approved.json", "w")); mode("stop31"); R.COND = {"8b-q70-32": ALL["8b-q70-32"]}
jobs = F.numbered({f"solo6/{a}": R.job(0, "8b-q70-32", a, R.rounds("8b-q70-32", 0, P, L), "8b:8") for a in R.ARMS}); F.sessions("solo6", jobs); R.count("solo6", jobs); lines = [json.loads(x) for x in open("solo6-recount.jsonl")]
check("31-token stops: reported 31 or 32, always counted as 31 and early", {x["reported"] for x in lines} == {31, 32} and set(R.recounted("solo6", jobs).values()) == {31})
print("ALL PASS" if not bad else "%d FAILED: %s" % (len(bad), bad)); sys.exit(bool(bad))
