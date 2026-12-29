"""Blood study 3 runner, for PLAN-STUDY3-v4.md. Usage: caffeinate -dims python3 run.py COMMAND
Order: solo1, replies solo1 (read them, write solo1-ok.json), solo2 and so on only for replacements, pilot, pilotcheck, pick,
final vote (writes final.json), day1, replies day1, day2, replies day2, score. If day 2 cannot be completed: score-day1.
follow.py is the follow-up study's reviewed runner, unchanged. Its session, stop, evidence and signal rules are used here;
the functions replaced in it are listed at the end of the definitions."""
import fcntl, glob, http.client, itertools, json, math, os, random, re, signal, statistics as S, subprocess, sys, threading, time
import client as C, bench as B, follow as F
from follow import Stop

SEED, SOLO, SOLO_ROUNDS = 20261230, 640, 6
ARMS = ("blood", "separate", "shared")
# name: (model, question bank, reply limit, agents, gap between later arrivals in seconds). Limit None is continuous use.
COND = {**{f"8b-q70-{n}": ("8b", "q70", n, 8, None) for n in (32, 128, 512)}, **{f"8b-q240-{n}": ("8b", "q240", n, 8, None) for n in (128, 512)},
        "3b-q70-32": ("3b", "q70", 32, 8, None), "3b-q70-512": ("3b", "q70", 512, 8, None), "3b-q240-512": ("3b", "q240", 512, 8, None),
        "8b-mid50": ("8b", "q70", 128, 8, 0.05), "8b-mid250": ("8b", "q70", 128, 8, 0.25), "8b-16": ("8b", "q70", 128, 16, None), "8b-cont": ("8b", "q70", None, 8, None)}
PILOT = ("8b-mid50", "8b-mid250", "8b-cont", "8b-16", "8b-q240-512", "3b-q240-512")
PAIR, REFILL, TOGETHER, SLACK = 0.004, 0.05, 0.05, {0.05: 0.02, 0.25: 0.05}  # seconds
DAYS = {"day1": (0, 1, 2), "day2": (3, 4, 5)}


def command(arm, size):
    """size is "8b:16", the model and the number of agents."""
    m, n = size.split(":")
    if arm == "blood":
        return ["bin/llama-blood-server", f"models/{m}.gguf", "--port", "{port}", "--agents", n, "--ctx", "4096", "--tail", "1024", "--no-think"], {}
    ctx, more = (4096 * int(n), []) if arm == "separate" else (4096 + 1024 * int(n), ["-fa", "on", "-cb", "-kvu"])
    return ["llama/llama-server", "-m", f"models/{m}.gguf", "--host", "127.0.0.1", "--port", "{port}", "-ngl", "99", "-np", n, "-c", str(ctx),
            "--jinja", "-ctk", "f16", "-ctv", "f16", *more, "-cram", "0"], {}


def settings_line(arm, size):
    """What the server's own log must say about its slots and context."""
    n = int(size.split(":")[1])
    return f"context 4096, {n} request" if arm == "blood" else "n_slots = %d, n_ctx_slot = %d, kv_unified = '%s'" % ((n, 4096, "false") if arm == "separate" else (n, 4096 + 1024 * n, "true"))


# ---- schedule. A round is (name, shared prompt file, one list of [question, limit] per agent, one planned start per agent)

def load(f):
    with open(f, encoding="utf-8") as r:
        return json.load(r)


def plan():
    """6 blocks. On each day every arm is 1st, 2nd and 3rd once per condition; over both days each of the six orders is used once."""
    rng = random.Random(SEED)
    half = [[(0, 1, 2), (1, 2, 0), (2, 0, 1)], [(0, 2, 1), (2, 1, 0), (1, 0, 2)]]
    orders = {c: [p for h in rng.sample(half, 2) for p in rng.sample(h, 3)] for c in COND}
    return [(b, c, ARMS[a]) for b in range(6) for c in rng.sample(list(COND), len(COND)) for a in orders[c][b]]


def rounds(cond, block, bank, limits):
    m, q, limit, n, gap = COND[cond]
    if limit is None:
        halves = [bank[q][:48], bank[q][48:96]]
        return [(f"pass{k + 1}", "shared.txt", [[[halves[(block + k) % 2][a + 8 * t], limits[a][t]] for t in range(6)] for a in range(8)], [0.0] * 8) for k in range(2)]
    offs = [0.0] * n if gap is None else [0.0] + [gap * i for i in range(n - 1)]
    sets = [bank[q][i * n:(i + 1) * n] for i in range(4)]
    return [("first" if k == 0 else f"later{k}", "shared.txt", [[[x, limit]] for x in sets[(block + k) % 4]], offs) for k in range(4)]


def job(out, cond, arm, rnds, size):
    return {"model": size, "arm": arm, "cond": cond, "rounds": rnds}


def size(cond):
    return "%s:%d" % (COND[cond][0], COND[cond][3])


def jobs_of(stage):
    can = load("candidates.json")
    if stage.startswith("solo"):
        todo = solo_state(int(stage[4:]))[1]
        d = {f"{stage}/{m}-{a}": job(0, "solo", a, [(f"{k}-{i:02d}", "shared.txt", [[[q, SOLO]]], [0.0]) for k, i, q in todo if on(m, k, i)], m + ":1") for m in ("3b", "8b") for a in ARMS}
        return F.numbered({o: s for o, s in d.items() if s["rounds"]})
    if stage == "pilot":
        bank = {"q70": can["pilot70"], "q240": can["pilot240"]}
        return F.numbered({f"pilot/{c}-{a}": job(0, c, a, rounds(c, 0, bank, can["limits"]), size(c)) for c in PILOT for a in ARMS})
    bank = load("picked.json")
    return F.numbered({f"{stage}/b{b}-{c}-{a}": job(0, c, a, rounds(c, b, bank, can["limits"]), size(c)) for b, c, a in plan() if b in DAYS[stage]})


# ---- screening

def on(model, bank, slot):
    return model == "8b" or bank == "q240" or slot < 32  # the 3B conditions use the first 32 of the 96


def solo_state(n):
    """The question in every slot after the first n-1 screening rounds, and the (bank, slot, question) that round n must screen.
    A rejected question is dropped for every arm and model, and its slot takes the next one on the list."""
    can = load("candidates.json")
    slot, spare = {k: can[k][:c] for k, c in (("q70", 96), ("q240", 32))}, {"q70": can["q70"][96:], "q240": can["q240"][32:]}
    todo = [(k, i, q) for k in slot for i, q in enumerate(slot[k])]
    for r in range(1, n):
        out, new = rejected(f"solo{r}"), []
        for k, i, q in todo:
            if q in out:
                if not spare[k]:
                    raise Stop("no replacement questions left for " + k)
                slot[k][i] = spare[k].pop(0)
                new.append((k, i, slot[k][i]))
        todo = new
    return slot, todo


def once(f):
    """Each command checks the screening files in full once. The result is reused until a screening record or acceptance changes."""
    kept = {}

    def g(*a):
        k = a, tuple((x, F.sha(x)) for x in sorted(glob.glob("solo*.json") + ["candidates.json", "approved.json"]))
        if k not in kept:
            kept[k] = f(*a)
        return kept[k]
    return g


@once
def rejected(stage):
    """{question: reason} for one read screening round: short replies, and those the reader turned down."""
    jobs, bad = jobs_of(stage), {}
    void = accepted(stage)
    for key, m, q, cond, r in every(stage, jobs):
        if r["count"] < SOLO:
            bad[q] = "%s ended at %d tokens" % (key, r["count"])
    return {**bad, **{q: why for (q, _), why in void.items()}}


@once
def screened():
    """Finds the last screening round and stops unless it left nothing to replace. Returns the final questions and accepted solo replies."""
    last = max((r for r in range(1, SOLO_ROUNDS + 1) if os.path.exists(f"solo{r}-done.json")), default=0)
    if not last:
        raise Stop("no screening has been done")
    slot, todo = solo_state(last + 1)
    if todo:
        raise Stop("%d questions still need screening" % len(todo))
    keep, ref = {q for k in slot for q in slot[k]}, {}
    for r in range(1, last + 1):
        for key, m, q, cond, x in every(f"solo{r}", jobs_of(f"solo{r}")):
            if q in keep:
                ref.setdefault((m, q), set()).add(x["text"])
    return slot, ref


def pick():
    F.blocked()
    slot = screened()[0]  # first, so a refusal leaves no file behind
    whole("pilot")  # picked.json would block the pilot
    with open("picked.json", "x") as f:
        json.dump(slot, f, indent=1)
    print("picked.json", F.sha("picked.json"))


# ---- sending

QUIET, real_vitals = threading.Lock(), C.vitals
STEPS = [False]  # True only in the pilot


def steps(port):
    """llama.blood's count of compute steps so far. None from llama.cpp, which does not have one."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        c.request("GET", "/health")
        return json.loads(c.getresponse().read() or b"{}").get("steps")
    finally:
        c.close()


def vitals():
    """The machine reading waits while a group is being sent, and a group waits for a reading to finish."""
    with QUIET:
        return real_vitals()


def body(system, q, limit):
    return json.dumps({"model": "any", "messages": [{"role": "system", "content": system}, {"role": "user", "content": q}], "max_tokens": limit, "temperature": 0, "stream": True,
                       "stream_options": {"include_usage": True}, "chat_template_kwargs": {"date_string": C.DATE, "enable_thinking": False}}).encode()


def send_round(port, system, agents, gap, timeout=600):
    """One round. This thread sends every agent's first request on open connections; the agent's own thread reads it and sends its next ones.
    Returns one raw record per request, agent by agent. `end` is when the reply stream closed. `gap` holds the planned starts."""
    raw = [[{"status": None, "due": None, "sent": None, "end": None, "chunks": [], "error": None} for _ in a] for a in agents]
    text = [[body(system, q, n) for q, n in a] for a in agents]
    go, conn = [threading.Event() for _ in agents], []

    def connect():
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        c.connect()
        c.sock.settimeout(timeout)
        return c

    def post(c, r, b, due):
        r["due"] = due
        r["sent"] = time.monotonic()
        c.request("POST", "/v1/chat/completions", b, {"Content-Type": "application/json"})

    def agent(i):
        c = conn[i]
        go[i].wait()
        for k, r in enumerate(raw[i]):
            try:
                if r["error"]:
                    return
                if k:
                    c = connect()
                    post(c, r, text[i][k], raw[i][k - 1]["end"])
                a = c.getresponse()
                r["status"] = a.status
                while True:
                    b = a.read1(65536)
                    if not b:
                        break
                    r["chunks"].append((time.monotonic(), b))
                r["end"] = time.monotonic()
            except Exception as e:
                r["error"] = type(e).__name__ + ": " + str(e)
                return
            finally:
                c.close()

    def first(i, due):
        try:
            post(conn[i], raw[i][0], text[i][0], due)
        except Exception as e:
            raw[i][0]["error"] = type(e).__name__ + ": " + str(e)

    before = steps(port) if STEPS[0] else None
    for _ in agents:
        conn.append(connect())
    th = [threading.Thread(target=agent, args=(i,), daemon=True) for i in range(len(agents))]
    for t in th:
        t.start()
    now = [i for i, g in enumerate(gap) if g == 0]
    with QUIET:
        t0 = time.monotonic()
        for i in now:
            first(i, t0)
    for i in now:
        go[i].set()
    for i in range(len(now), len(agents)):
        due = raw[0][0]["sent"] + gap[i]
        time.sleep(max(0, due - time.monotonic() - 0.015))
        while time.monotonic() < due:  # a sleep on the Mac wakes up to 7 ms late
            time.sleep(0)  # lets the reading threads run
        first(i, due)
        go[i].set()
    for t in th:
        t.join()
    if STEPS[0]:
        raw[0][0]["steps"] = [before, steps(port)]
    return [r for a in raw for r in a]


# ---- checks on one round and one session

def round_problems(meta, raw, spec, want_meta):
    """Same contract as follow.round_problems: parsed replies and everything that must stop the batch. A "stop" is provisional until the recount."""
    name, _, agents, offs = spec
    asks, want, bad = [x for a in agents for x in a], load("candidates.json")["tokens"], []
    recs = [C.parse(r, n) for r, (_, n) in zip(raw, asks)]
    if meta != want_meta or len(raw) != len(asks):
        return recs, [name + " has the wrong questions, limits, start times, session or round"]
    for i, (r, x, (q, n)) in enumerate(zip(recs, raw, asks)):
        p = [y for y in r["problems"] if not y.startswith(("prompt tokens", "completion tokens", "finish "))]
        if r["prompt_tokens"] != want[q]:
            p.append("%s prompt tokens, expected %d" % (r["prompt_tokens"], want[q]))
        if r["finish"] not in ("length", "stop") or type(r["tokens"]) is not int or not (r["tokens"] == n if r["finish"] == "length" else 0 < r["tokens"] <= n):
            p.append("finish %s with %s tokens, limit %d" % (r["finish"], r["tokens"], n))
        if x["end"] is None:
            p.append("the stream did not close")
        r["problems"] = p
        r["limit"], r["end"] = n, x["end"]
        bad += ["%s request %d: %s" % (name, i, y) for y in p]
    if any(r["sent"] is None for r in recs):
        return recs, bad + [name + " has unsent requests"]
    t = [a[0]["sent"] for a in by_agent(recs, agents)]
    if max(offs) == 0:
        off, slack = max(t) - min(t), TOGETHER
    else:
        if abs(t[1] - t[0]) >= TOGETHER:  # the opening pair starts together; from 4 ms it is only flagged
            bad.append(name + " opening pair not sent together")
        off, slack = max([abs(x - t[0] - o) for x, o in zip(t[2:], offs[2:])] + [abs(b - a - (p - o)) for a, b, o, p in zip(t[1:], t[2:], offs[1:], offs[2:])]), SLACK[offs[2]]
    if off >= slack:
        bad.append("%s not sent on schedule, off by %.0f ms" % (name, off * 1e3))
    return recs, bad


def by_agent(recs, agents):
    it = iter(recs)
    return [[next(it) for _ in a] for a in agents]


def timing(recs, agents):
    """The two send measurements that flag a round without stopping it, and whether they do."""
    a = by_agent(recs, agents)
    t = sorted(x[0]["sent"] for x in a)
    pair = t[1] - t[0] if len(t) > 1 else 0.0
    delay = max([y["sent"] - x["end"] for z in a for x, y in zip(z, z[1:])], default=0.0)
    return {"pair_ms": pair * 1e3, "refill_ms": delay * 1e3, "flag": pair >= PAIR or delay > REFILL}


def footprint(pid):
    return subprocess.run(["/usr/bin/footprint", "-p", str(pid), "-f", "bytes", "--noCategories"], capture_output=True, text=True, timeout=30).stdout


def memory(f):
    t = open(f).read()
    return {k: int(x.group(1)) if x else None for k in ("phys_footprint", "phys_footprint_peak") for x in [re.search(k + r":\s*(\d+) B", t)]}


class Server(F.Server):
    """Reads the server's memory once, after the last reply and before it is asked to stop."""
    def __init__(self, cmd, log, *a, **k):
        self.memfile = log + ".memory.txt"
        super().__init__(cmd, log, *a, **k)

    def close(self):
        F.HOLD[0] = True
        try:
            if self.proc.poll() is None:
                with open(self.memfile, "x") as f:
                    f.write(footprint(self.proc.pid))
        except (OSError, subprocess.SubprocessError):
            pass  # a missing reading fails the session in hashes() or read()
        finally:
            super().close()


base_read, base_hashes = F.read, F.hashes


def hashes(out, spec):
    return {**base_hashes(out, spec), **F.fingerprints([out + "/server.log.memory.txt"])}


def read(out, spec):
    got, bad = base_read(out, spec)
    if settings_line(spec["arm"], spec["model"]) not in open(out + "/server.log", errors="replace").read():
        bad.append("the server log does not confirm the slot and context settings")
    if not os.path.exists(out + "/server.log.memory.txt") or not all(memory(out + "/server.log.memory.txt").values()):
        bad.append("no memory reading")
    return got, bad


def pauses(out):
    """llama.cpp log messages saying that it ran out of room or made a request wait."""
    return len(re.findall(r"(?i)preempt|purging slot|failed to find free space|pausing the request|defer task|running out of context capacity", open(out + "/server.log", errors="replace").read()))


def wanted():
    return {**load("phase1.json"), **load("approved.json"), **(load("final.json") if os.path.exists("final.json") else {})}


# follow.py's functions look these names up when they run, so its session, batch and evidence code uses the versions above.
F.command, F.round_problems, F.read, F.hashes, F.Server, F.wanted = command, round_problems, read, hashes, Server, wanted
C.raw_round, C.vitals = send_round, vitals
F.MADE = [f"solo{r}*" for r in range(1, SOLO_ROUNDS + 1)] + ["pilot*", "picked.json", "day1*", "day2*", "score*"]


# ---- stages

def stage(name):
    """Runs one stage once, from its first session to its recount."""
    F.blocked()
    F.fresh(name + "*")
    if name == "pilot":
        screened()  # once the pilot exists, no further screening round can run
    if name in DAYS:
        before_day(name)
    jobs = jobs_of(name)
    if not jobs:
        raise Stop("nothing to do in " + name)
    C.BASELINE = f"swap-baseline-{name}.json"
    STEPS[0] = name == "pilot"

    def work():
        F.sessions(name, jobs)
        F.finished(jobs)  # a file lost since its session ended stops the stage here
        F.check_files()
        count(name, jobs)
        F.check_files()
    F.guarded(name, work)


def before_day(name):
    need = {"picked.json", "pilot-done.json"} | {f"solo{r}-ok.json" for r in range(1, SOLO_ROUNDS + 1) if r == 1 or os.path.exists(f"solo{r}-done.json")}
    if not os.path.exists("final.json") or not need <= set(load("final.json")):
        raise Stop("the final vote has not been recorded in final.json")
    F.check_files()
    if screened()[0] != load("picked.json"):
        raise Stop("picked.json does not match the screening")
    whole("pilot")
    if name == "day2":
        whole("day1")
        rested(load("day1-recount-done.json")["ended"], time.time())


def rested(end, now):
    if now - end < 12 * 3600 or time.localtime(end)[:3] == time.localtime(now)[:3]:
        raise Stop("day 2 must be another calendar day, at least 12 hours after day 1 ended")


def whole(name):
    """Stops unless every session and the recount of a stage are complete and unchanged."""
    jobs = jobs_of(name)
    F.finished(jobs)
    return recounted(name, jobs)


def replies(jobs):
    for out, spec in jobs.items():
        for s in spec["rounds"]:
            asks = [x for a in s[2] for x in a]
            for i, (x, (q, n)) in enumerate(zip(C.load_raw(f"{out}/{s[0]}.json.gz")[1], asks)):
                yield f"{out}|{s[0]}|{i}", spec, q, n, C.parse(x, n)


def files(name):
    return [name + x for x in ("-recount.jsonl", "-recount-machine.json", "-recount.log", "-recount.log.vitals.jsonl")]


def count(name, jobs):
    """Counts every reply of the stage with one tokenizer. Each count is saved and checked before the next request."""
    before = F.ready()
    srv = Server(command("separate", "3b:1")[0], name + "-recount.log")
    try:
        F.release()
        with open(name + "-recount.jsonl", "x", buffering=1) as log:
            for key, _, _, n, r in replies(jobs):
                c = F.tokens(srv.port, r["text"])
                log.write(json.dumps(F.count_line(key, r, c)) + "\n")
                if effective(r, c, n) is None:
                    raise Stop("token count not confirmed: %s reported %s, counted %d" % (key, r["tokens"], c))
    finally:
        try:
            srv.close()
            seen = {"before": before, "after": F.machine(), "end": srv.end}
            F.dump(seen, name + "-recount-machine.json")
        finally:
            srv.check()
    if F.not_ready(seen["after"]):
        raise Stop("after the recount: " + F.not_ready(seen["after"]))
    with open(name + "-recount-done.json", "x") as f:
        json.dump({"files": F.fingerprints(files(name)), "ended": time.time()}, f)
    print(name, "recounted, all match", flush=True)


def effective(r, counted, limit):
    """The one token count used everywhere, or None if the two counts do not agree.
    "length": the reported count, which must be the limit. "stop": the recount, which must not be above the limit."""
    if counted < 1 or type(r["tokens"]) is not int or not 0 < r["tokens"] <= limit or abs(counted - r["tokens"]) > 2 or r["finish"] not in ("length", "stop"):
        return None
    if r["finish"] == "length":
        return limit if r["tokens"] == limit else None
    return counted if counted <= limit else None


def recounted(name, jobs):
    """{reply: effective count}. Stops unless the recount is whole, unchanged and matches every saved reply in order."""
    f = name + "-recount-done.json"
    if not os.path.exists(f) or load(f)["files"] != F.fingerprints(files(name)):
        raise Stop(name + ": the recount is not complete or has changed")
    m = load(name + "-recount-machine.json")
    if any(not m.get(k) or F.not_ready(m[k]) for k in ("before", "after")) or F.bad_end(m.get("end")):
        raise Stop(name + ": the recount's machine record is not good")
    lines, got = [json.loads(x) for x in open(name + "-recount.jsonl")], {}
    for x, (key, _, _, n, r) in itertools.zip_longest(lines, replies(jobs), fillvalue=(None,) * 5):
        if not isinstance(x, dict) or key is None or x != F.count_line(key, r, x["counted"]) or effective(r, x["counted"], n) is None:
            raise Stop(name + ": the recount does not hold every reply exactly once")
        got[key] = effective(r, x["counted"], n)
    return got


def every(name, jobs):
    """(key, model, question, condition, reply with its effective count) for a stage that is whole."""
    n = whole(name)
    for key, spec, q, limit, r in replies(jobs):
        yield key, spec["model"].split(":")[0], q, spec["cond"], {**r, "count": n[key], "limit": limit}


# ---- blind reading

def sheet(name):
    """The text to read: each question with every distinct reply, in shuffled order, without engine, model or timing.
    A timed reply that is exactly the start of an accepted solo reply to the same question by the same model is counted as read and left out."""
    ref = screened()[1] if name in DAYS else {}
    got, cond, owner, matched, total = {}, {}, {}, 0, 0
    for key, m, q, c, r in every(name, jobs_of(name)):
        total += 1
        t = r["text"]
        cond.setdefault((q, t), set()).add(c)
        owner.setdefault(t, set()).add(q)
        if any(x.startswith(t) for x in ref.get((m, q), ())):
            matched += 1
        else:
            got.setdefault(q, {})[t] = "ended by itself" if r["count"] < r["limit"] else "cut at %d tokens" % r["limit"]
    lines, num = [], {}
    for q in random.Random(f"{SEED}|{name}").sample(sorted(got), len(got)):
        lines.append("##### QUESTION: " + q + "\n")
        for t in random.Random(f"{SEED}|{name}|{q}").sample(sorted(got[q]), len(got[q])):
            num[len(num) + 1] = (q, t)
            lines.append("[%d] %s%s%s\n%s\n" % (len(num), got[q][t], " | LOOPED?" if B.looped(t) else "", " | SAME TEXT GIVEN TO ANOTHER QUESTION" if len(owner[t]) > 1 else "", t))
    return "\n".join(lines), num, cond, {"replies": total, "matched a solo reply": matched, "to read": len(num)}


def day2_over():
    """True if day 2 stopped or was cancelled, and nothing else did."""
    who = [open(f).read().split()[k] for f, k in (("RUNNING", 0), ("STOPPED", 2)) if os.path.exists(f)]
    return set(who) == {"day2"} or not who and os.path.exists("day2-cancelled.txt")


def show(name):
    if not (name == "day1" and day2_over()):
        F.blocked()
    t, num, _, n = sheet(name)
    with open(name + "-replies.txt", "w", encoding="utf-8") as f:
        f.write(t)
    print(n, "id:", F.text_id(t))


def accepted(name):
    """{(question, text): reason} from NAME-ok.json {"replies": id, "void": {"12": "reason"}}, written after reading."""
    f = name + "-ok.json"
    if not os.path.exists(f):
        raise Stop(name + ": the replies have not been read, " + f + " is missing")
    (t, num, _, _), ok = sheet(name), load(f)
    if ok.get("replies") != F.text_id(t):
        raise Stop(f + " is not for the current replies")
    if any(not n.isdigit() or int(n) not in num or not isinstance(w, str) or not w.strip() for n, w in ok["void"].items()):
        raise Stop("every entry in void needs a listed number and a reason")
    return {num[int(n)]: w for n, w in ok["void"].items()}


# ---- scoring

def piece_times(raw):
    """When each piece of text arrived, for a stream that has already passed every check."""
    t, buf, out = None, b"", []
    for t, b in raw["chunks"]:
        buf += b
        *lines, buf = buf.split(b"\n")
        for s in lines:
            s = s.strip()
            if s.startswith(b"data:") and s[5:].strip() != b"[DONE]":
                out += [t for ch in json.loads(s[5:].decode()).get("choices") or [] if (ch.get("delta") or {}).get("content")]
    return out


def measure(out, rnd, counts):
    """One round of one session."""
    asks, raw = [x for a in rnd[2] for x in a], C.load_raw(f"{out}/{rnd[0]}.json.gz")[1]
    recs = [{**C.parse(x, n), "end": x["end"], "limit": n, "count": counts[f"{out}|{rnd[0]}|{i}"], "pieces": piece_times(x)} for i, (x, (_, n)) in enumerate(zip(raw, asks))]
    t0, a = min(r["sent"] for r in recs), by_agent(recs, rnd[2])
    s = max(r["last"] for r in recs) - t0
    return {"elapsed": s, "tok_s": sum(r["count"] for r in recs) / s, **timing(recs, rnd[2]),
            "agent_done_s": [x[-1]["last"] - t0 for x in a],
            "replies": [{"limit": r["limit"], "count": r["count"], "turn": k, "first_ms": (r["first"] - r["sent"]) * 1e3, "reply_s": r["last"] - r["sent"], "cached": r["cached"],
                         "p16_ms": (r["pieces"][15] - r["sent"]) * 1e3 if len(r["pieces"]) > 15 else None,
                         "pause_ms": max([(y - x) * 1e3 for x, y in zip(r["pieces"], r["pieces"][1:])], default=0.0)} for z in a for k, r in enumerate(z)]}


def side(ratios):
    return 1 if min(ratios) > 1 else -1 if max(ratios) < 1 else 0


def short(rs):
    """True if more than 1% of these replies ended early or more than 1% of the intended tokens are missing."""
    early, want = sum(r["count"] < r["limit"] for r in rs), sum(r["limit"] for r in rs)
    return early * 100 > len(rs) or (want - sum(r["count"] for r in rs)) * 100 > want


def compare(x, y, phase, void, labels=True):
    """x is llama.blood, y a llama.cpp arm: one {"value", "elapsed", "flag", "replies"} per block. Every ratio above 1 favours llama.blood."""
    time_only = phase == "first"
    el = [b["elapsed"] / a["elapsed"] for a, b in zip(x, y)]
    ra = el if time_only else [a["value"] / b["value"] for a, b in zip(x, y)]
    why, flagged = [], sum(a["flag"] or b["flag"] for a, b in zip(x, y))
    if flagged:
        why.append("%d flagged blocks" % flagged)
    for arm in (x, y):
        rs = [r for b in arm for r in b["replies"]]
        if any(short(g) for g in [rs] + ([[r for r in rs if r["limit"] == n] for n in sorted({r["limit"] for r in rs})] if phase.startswith("pass") else [])):
            why.append("early endings")
            break
    if not time_only and any(r["count"] < r["limit"] for b in x + y for r in b["replies"]) and side(el) != side(ra):
        why.append("an early ending, and elapsed time does not point the same way")
    if not labels:
        why.append("fewer than 6 blocks")
    d = side(ra)
    verdict = "no claim: a reply was rejected" if void else "no clear difference" if not d else "no label" if why else "llama.blood faster" if d > 0 else "llama.cpp faster"
    return {"ratios": ra, "median": S.median(ra), "days": [S.median(ra[i:i + 3]) for i in range(0, len(ra), 3)], "elapsed_ratios": el, "flagged_blocks": flagged, "why_no_label": why, "verdict": verdict}


def spread(v):
    v = sorted(x for x in v if x is not None)
    return {"n": len(v), "median": S.median(v), "p95": v[math.ceil(0.95 * len(v)) - 1], "worst": v[-1]} if v else {"n": 0}


def describe(blocks, cont):
    """Waits and pauses for one arm and phase, all blocks together. No labels are made from these."""
    rs = [r for b in blocks for r in b["replies"]]
    d = {k: spread([r[k] for r in rs]) for k in ("first_ms", "p16_ms", "pause_ms", "reply_s")}
    d.update(early=sum(r["count"] < r["limit"] for r in rs), replies=len(rs), least_cached=min((r["cached"] for r in rs if r["cached"] is not None), default=None))
    if cont:
        d["by_limit"] = {n: {"all": spread([r["reply_s"] for r in rs if r["limit"] == n]), "first_turn": spread([r["reply_s"] for r in rs if r["limit"] == n and r["turn"] == 0])} for n in (32, 128, 512)}
    return d


def result(cond, blocks, jobs, counts, void, labels):
    got = {}  # phase -> arm -> blocks
    for b in blocks:
        for a in ARMS:
            out = f"{'day1' if b < 3 else 'day2'}/b{b}-{cond}-{a}"
            m = [measure(out, r, counts) for r in jobs[out]["rounds"]]
            parts = {"pass1": m[:1], "pass2": m[1:]} if COND[cond][2] is None else {"first": m[:1], "later": m[1:]}
            for p, ms in parts.items():
                got.setdefault(p, {}).setdefault(a, []).append({
                    "block": b, "value": S.median(x["tok_s"] for x in ms), "elapsed": S.median(x["elapsed"] for x in ms), "flag": any(x["flag"] for x in ms), "replies": [r for x in ms for r in x["replies"]],
                    "rounds": [{k: x[k] for k in ("tok_s", "elapsed", "pair_ms", "refill_ms", "flag", "agent_done_s")} for x in ms], "memory": memory(out + "/server.log.memory.txt"), "cache_pauses": pauses(out)})
    return {"void": void, "phases": {p: {"compare": {a: compare(v["blood"], v[a], p, void, labels) for a in ARMS[1:]}, "waits": {a: describe(v[a], p.startswith("pass")) for a in ARMS},
                                         "blocks": {a: [{k: y for k, y in b.items() if k != "replies"} for b in v[a]] for a in ARMS}} for p, v in got.items()}}


def score(days=("day1", "day2")):
    """Nothing is computed unless every session, count and file passes and the replies were read as they are now."""
    labels = len(days) == 2
    if labels:
        F.blocked()
    elif not day2_over():
        raise Stop("day 1 is scored alone only after day 2 has stopped or been cancelled in day2-cancelled.txt")
    F.check_files()
    before_day("day1")
    jobs, counts, void, read_n, no, where = {}, {}, {}, {}, {}, {}
    for d in days:
        jobs.update(jobs_of(d))
        counts.update(whole(d))
        for k, why in accepted(d).items():
            no.setdefault(k, []).append(why)
        _, _, seen, read_n[d] = sheet(d)
        for k, cs in seen.items():
            where.setdefault(k, set()).update(cs)
    for k, why in no.items():  # a rejected reply counts wherever it was given, on either day
        for c in where[k]:
            void.setdefault(c, []).extend(why)
    blocks = [b for d in days for b in DAYS[d]]
    res = {"replies": read_n, "model_file_bytes": {m: os.path.getsize(f"models/{m}.gguf") for m in ("3b", "8b")},
           "conditions": {c: result(c, blocks, jobs, counts, void.get(c), labels) for c in COND}}
    with open("score.json" if labels else "score-day1.json", "x") as f:
        json.dump(res, f, indent=1)
    for c, r in res["conditions"].items():
        for p, v in r["phases"].items():
            print(c, p, *[(a, x["verdict"], round(x["median"], 3), x["why_no_label"]) for a, x in v["compare"].items()])


def prefix_steps(raw, recs, rnd):
    """Steps llama.blood spent reading the shared prompt in one round: 7 for the unread 3,101 tokens (512 per step), 0 if it was reused.
    Known only if every agent sent one request at the start and they ran as one group; any other grouping gives another number."""
    if not raw[0].get("steps") or None in raw[0]["steps"] or max(rnd[3]) or len(recs) != len(rnd[2]):
        return None
    own = [r["prompt_tokens"] - 3101 + r["tokens"] - (r["finish"] == "length") for r in recs]  # a stop takes one more step, for the end mark
    return raw[0]["steps"][1] - raw[0]["steps"][0] - max(own)


def pilotcheck():
    """What the pilot is for: settings, reuse, pauses, send gaps, delays, memory and session length. No speeds."""
    n, jobs = whole("pilot"), jobs_of("pilot")
    for out, spec in jobs.items():
        d, got = load(out + "/info.json"), read(out, spec)[0]
        t = [timing(got[r[0]], r[2]) for r in spec["rounds"]]
        if spec["arm"] == "blood":
            p = [prefix_steps(C.load_raw(f"{out}/{s[0]}.json.gz")[1], got[s[0]], s) for s in spec["rounds"]]
            reuse = "steps reading the shared prompt %s, %s" % (p, "reuse not verifiable here" if None in p else "reused" if p == [7] + [0] * (len(p) - 1) else "NOT AS EXPECTED")
        else:
            c = [[r["cached"] for r in got[s[0]] if r["cached"] is not None] for s in spec["rounds"]]
            reuse = "least cached, replies reporting it, replies %s" % [(min(x, default=None), len(x), len(got[s[0]])) for x, s in zip(c, spec["rounds"])]
        print(out, "%ds" % (d["t1"] - d["t0"]), "pair ms", [round(x["pair_ms"], 2) for x in t], "refill ms", round(max(x["refill_ms"] for x in t), 2), "flags", sum(x["flag"] for x in t),
              "|", reuse, "| early", sum(n[f"{out}|{s[0]}|{i}"] < r["limit"] for s in spec["rounds"] for i, r in enumerate(got[s[0]])),
              "pauses", pauses(out), memory(out + "/server.log.memory.txt"))


def main():
    for x in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        if signal.getsignal(x) != signal.SIG_IGN:
            signal.signal(x, F.ended)
    lock = open("lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    cmd = sys.argv[1]
    if cmd in ("pilot", *DAYS, *[f"solo{r}" for r in range(1, SOLO_ROUNDS + 1)]):
        stage(cmd)
    else:
        {"plan": lambda: print(*plan(), sep="\n"), "replies": lambda: show(sys.argv[2]), "pick": pick, "pilotcheck": pilotcheck, "score": score, "score-day1": lambda: score(("day1",))}[cmd]()


if __name__ == "__main__":
    main()
