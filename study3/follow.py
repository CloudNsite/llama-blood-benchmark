"""Blood follow-up runner. Usage: caffeinate -dims python3 run.py plan|solo|replies|run|recount|score
Uses phase 1's client.py and bench.py unchanged. Runs in its own folder, never in phase 1's.
Order: solo, replies (read them, write solo-ok.json), run, recount, replies (read them, write checks.json), score."""
import fcntl, glob, hashlib, http.client, itertools, json, os, random, re, signal, statistics as S, sys, time
import client as C, bench as B

SEED, N, REST = 20261228, 8, 15
ARMS = ("blood", "llama", "llama_cram0")
# name: (model, question length, start gap in seconds, shared prompt file)
COND = {f"{m}-q{q}": (m, str(q), 0.0, "shared.txt") for m in ("3b", "8b") for q in (70, 240, 400)}
COND.update({"8b-gap50": ("8b", "70", 0.05, "shared.txt"), "8b-gap250": ("8b", "70", 0.25, "shared.txt"), "8b-short": ("8b", "70", 0.0, "short.txt")})
SLACK = {0.0: 0.05, 0.05: 0.02, 0.25: 0.05}  # allowed error in seconds; phase 1's worst was under 0.01


class Stop(RuntimeError):
    """Any failed check. The batch ends and is not continued without a decision."""


def command(arm, model):
    cmd, env = B.command("blood" if arm == "blood" else "llama", model, N)
    return cmd + (["-cram", "0"] if arm == "llama_cram0" else []), env


def plan():
    """Six blocks. The six possible arm orders are each used once per condition, so every arm is 1st, 2nd and 3rd twice."""
    rng = random.Random(SEED)
    orders = {c: rng.sample(list(itertools.permutations(ARMS)), 6) for c in COND}
    return [(b, c, a) for b in range(6) for c in rng.sample(list(COND), len(COND)) for a in orders[c][b]]


def solo_jobs():
    """One server per model and arm. Every question once, alone. Untimed."""
    Q, jobs = json.load(open("questions.json")), {}
    for m in sorted({x[0] for x in COND.values()}):
        sets = sorted({(p, q) for mm, q, _, p in COND.values() if mm == m})
        for a in ARMS:
            jobs[f"solo/{m}-{a}"] = {"model": m, "arm": a, "cond": "solo", "rounds": [
                (f"{p[:-4]}-{q}-{i:02d}", p, [x], 0.0) for p, q in sets for i, x in enumerate(Q[q]["warm"] + sum(Q[q]["run"], []))]}
    return numbered(jobs)


def numbered(jobs):
    """Every job carries its own name and place in the schedule, saved with each session and each round."""
    return {o: {**s, "job": o, "pos": i} for i, (o, s) in enumerate(jobs.items())}


def run_jobs():
    Q, jobs = json.load(open("questions.json")), {}
    for b, c, a in plan():
        m, q, gap, p = COND[c]
        jobs[f"run/b{b}-{c}-{a}"] = {"model": m, "arm": a, "cond": c, "rounds": [("warm", p, Q[q]["warm"], 0.0)] + [(f"round{i}", p, x, gap) for i, x in enumerate(Q[q]["run"])]}
    return numbered(jobs)


def model_programs(ps):
    """Other model jobs in `ps -axo pid,rss,args` output: a known server at any size, a known name over 300 MB, or anything over 4 GB."""
    hits = []
    for line in ps.splitlines():
        x = line.split(None, 2)
        if len(x) < 3 or not x[0].isdigit() or int(x[0]) == os.getpid():
            continue
        mb, args = int(x[1]) / 1024, x[2]
        if re.search(r"llama-(server|blood|cli|bench)|blood_cpp|ollama runner", args.split(" -")[0]) or mb > 4096 or mb > 300 and re.search(r"mlx|otherjob|vllm|torch|lm.?studio|ollama", args, re.I):
            hits.append("pid %s %s %d MB" % (x[0], os.path.basename(args.split()[0]), mb))  # no arguments, they may hold secrets
    return hits


def machine():
    ps = B.sh("ps -axo pid,rss,args")
    return {**B.machine(), "powermode": B.sh("pmset -g | awk '$1==\"powermode\"{print $2}'"),
            "models_running": model_programs(ps) if len(ps.splitlines()) > 20 else ["process list could not be read"]}


def not_ready(m):
    if m["powermode"] != "0":
        return "powermode is %r, expected 0" % m["powermode"]
    if "AC Power" not in m["power"]:
        return "not on AC power"
    if m["game"] != "0":
        return "Game is open"
    if m["models_running"]:
        return "another model job is running: %s" % m["models_running"][:2]


def sha(f):
    h = hashlib.sha256()
    with open(f, "rb") as r:
        for b in iter(lambda: r.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def wanted():
    """approved.json: the reviewed follow-up files. phase1.json: the files phase 1 was frozen with."""
    return {**json.load(open("phase1.json")), **json.load(open("approved.json"))}


def check_files():
    bad = [f for f, h in wanted().items() if not os.path.isfile(f) or sha(f) != h]
    if bad:
        raise Stop("not the reviewed files: %s" % bad[:5])


def stamps():
    return {f: (s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino) for f in [*wanted(), "approved.json"] for s in [os.stat(f)]}


def ready():
    m = machine()
    if not_ready(m):
        raise Stop("not started: " + not_ready(m))
    return m


HOLD, PENDING = [False], []


def ended(sig, _=None):
    """While a server is being created or closed the signal waits, so the server always has an owner."""
    if HOLD[0]:
        PENDING.append(sig)
        return
    for x in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(x, signal.SIG_IGN)  # a second signal cannot interrupt the cleanup
    PENDING.clear()
    sys.exit("ended by signal %d" % sig)


def release():
    HOLD[0] = False
    if PENDING:
        ended(PENDING[0])


GOOD_END = {"early": None, "code": 0}


def bad_end(e):
    """A server must still be running when asked to stop, then exit with 0 or from our SIGTERM. A crash or forced kill is a failure."""
    return not e or e["early"] is not None or e["code"] not in (0, -signal.SIGTERM)


class Server(C.Server):
    """Phase 1's server. Signals wait from before the process exists until the caller's own cleanup is in place."""
    def __init__(self, *a, **k):
        HOLD[0] = True
        try:
            super().__init__(*a, **k)
        except BaseException:
            release()
            raise

    def wait_ready(self, *a):
        release()  # from here phase 1's own code closes the server on any error
        super().wait_ready(*a)
        HOLD[0] = True  # until the caller calls release() inside its try block

    def close(self):
        """Records how the server ended. `early` is its exit code if it was already gone before we asked it to stop."""
        HOLD[0] = True
        try:
            early = self.proc.poll()
            super().close()
            self.end = {"early": early, "code": self.proc.returncode}
        finally:
            release()

    def check(self):
        super().check()
        if bad_end(getattr(self, "end", GOOD_END)):
            raise Stop("the server did not end normally: %s" % self.end)


def blocked():
    for f in ("STOPPED", "RUNNING"):
        if os.path.exists(f):
            raise Stop("needs a decision, %s: %s" % (f, open(f).read()[:300]))


def guarded(name, work):
    """Everything that starts a server goes through here. A refusal before the first server is only logged.
    After that, any error, signal or crash leaves STOPPED or RUNNING, and every later command refuses."""
    blocked()
    check_files()
    try:
        ready()
    except Stop as e:
        with open("refused.log", "a") as f:
            f.write("%s %s %s\n" % (time.strftime("%F %T"), name, e))
        raise
    with open("RUNNING", "x") as f:
        f.write("%s started %s" % (name, time.strftime("%F %T")))
    try:
        work()
    except BaseException as e:
        with open("STOPPED", "x") as f:
            f.write("%s %s %r" % (time.strftime("%F %T"), name, e))
        raise
    os.remove("RUNNING")


def round_meta(spec, rnd):
    return {"asks": rnd[2], "gap": rnd[3], "prompt": rnd[1], "job": spec["job"], "pos": spec["pos"], "round": rnd[0]}


def round_problems(meta, raw, spec, want_meta):
    """Everything that can be checked without a tokenizer or a reader. Returns the parsed replies and a list of problems."""
    name, prompt, asks, gap = spec
    want, recs, bad = json.load(open("expected.json"))[prompt], [C.parse(x) for x in raw], []
    if meta != want_meta or len(recs) != len(asks):
        return recs, [name + " has the wrong questions, gap, shared prompt, session or round"]
    for i, (q, r) in enumerate(zip(asks, recs)):
        r["problems"] = [p for p in r["problems"] if not p.startswith("prompt tokens")]  # phase 1's minimum is replaced by an exact count
        if r["prompt_tokens"] != want[q]:
            r["problems"].append("%s prompt tokens, expected %d" % (r["prompt_tokens"], want[q]))
        bad += ["%s request %d: %s" % (name, i, p) for p in r["problems"]]
    t = [r["sent"] for r in recs]
    if None in t:
        return recs, bad + [name + " has unsent requests"]
    off = max(t) - min(t) if gap == 0 else max([abs(x - t[0] - gap * i) for i, x in enumerate(t)] + [abs(b - a - gap) for a, b in zip(t, t[1:])])
    if off >= SLACK[gap]:
        bad.append("%s not sent on schedule, off by %.0f ms" % (name, off * 1e3))
    return recs, bad


def read(out, spec):
    """Parsed rounds of one finished server, and anything wrong with its identity, machine state or replies."""
    d, bad, rounds = json.load(open(out + "/info.json")), [], {}
    cmd, env = command(spec["arm"], spec["model"])
    if [d.get(k) for k in ("job", "pos", "model", "arm", "cond", "cmd", "env", "files")] != [spec["job"], spec["pos"], spec["model"], spec["arm"], spec["cond"], cmd, env, sha("approved.json")]:
        bad.append("made with other settings or files")
    if d.get("real_cmd") != [a.replace("{port}", str(d.get("port"))) for a in cmd]:
        bad.append("the server was started with another command")
    if bad_end(d.get("end")):
        bad.append("the server did not end normally: %s" % d.get("end"))
    if d.get("stopped") or "after" not in d or not_ready(d["before"]) or not_ready(d["after"]):
        bad.append("machine: %s" % (d.get("stopped") or not_ready(d["before"]) or ("after" in d and not_ready(d["after"])) or "no reading afterwards"))
    for s in spec["rounds"]:
        f = f"{out}/{s[0]}.json.gz"
        if not os.path.exists(f):
            bad.append(s[0] + " is missing")
            continue
        rounds[s[0]], b = round_problems(*C.load_raw(f), s, round_meta(spec, s))
        bad += b
    return rounds, bad


def dump(x, f):
    with open(f, "w") as w:
        json.dump(x, w, indent=1)


def session(out, spec, seen, prev):
    before = ready()
    if stamps() != seen:
        raise Stop("an input changed before " + out)
    os.makedirs(out)  # from here on, any failure ends the stage for good
    try:
        cmd, env = command(spec["arm"], spec["model"])
        info = {**{k: spec[k] for k in ("job", "pos", "model", "arm", "cond")}, "cmd": cmd, "env": env, "files": sha("approved.json"), "prev": prev, "before": before, "t0": time.time()}
        dump(info, out + "/info.json")
        text = {p: open(p, encoding="utf-8").read() for p in {s[1] for s in spec["rounds"]}}
        srv = Server(cmd, out + "/server.log", env)
        try:
            release()
            info.update(real_cmd=srv.cmd, real_env=srv.env, port=srv.port, started=time.strftime("%F %T"))
            dump(info, out + "/info.json")
            for s in spec["rounds"]:
                f = f"{out}/{s[0]}.json.gz"
                C.save_raw(f, C.raw_round(srv.port, text[s[1]], s[2], gap=s[3]), round_meta(spec, s))
                srv.check()
                if srv.proc.poll() is not None:
                    raise Stop("the server exited during " + s[0])
                bad = round_problems(*C.load_raw(f), s, round_meta(spec, s))[1]
                if bad:
                    raise Stop("; ".join(bad[:4]))
        finally:
            try:
                srv.close()
                info["after"], info["stopped"], info["end"], info["t1"] = machine(), srv.stop, srv.end, time.time()
                dump(info, out + "/info.json")
            finally:
                srv.check()
        if stamps() != seen:
            raise Stop("an input changed during " + out)
        bad = read(out, spec)[1]
        if bad:
            raise Stop("; ".join(bad[:4]))
        h = hashes(out, spec)
        with open(out + "/COMPLETE", "x") as f:  # written last; ties the session to these exact bytes
            json.dump(h, f, indent=1)
    except BaseException as e:
        with open(out + "/FAILED", "w") as f:
            f.write(repr(e))
        raise


def fingerprints(files):
    """Hashes of files that must all exist and hold something."""
    gone = [f for f in files if not os.path.isfile(f) or not os.path.getsize(f)]
    if gone:
        raise Stop("missing or empty: %s" % gone[:5])
    return {f: sha(f) for f in files}


def hashes(out, spec):
    return fingerprints([f"{out}/{f}" for f in ["info.json", "server.log", "server.log.vitals.jsonl"] + [x[0] + ".json.gz" for x in spec["rounds"]]])


def finished(jobs):
    """Stops unless every job is there, complete, unchanged, in schedule order, still passes every check and matches its stage's record."""
    last, count = {}, {}
    for out, spec in jobs.items():
        if os.path.exists(out + "/FAILED") or not os.path.exists(out + "/COMPLETE"):
            raise Stop(out + " is not complete")
        if json.load(open(out + "/COMPLETE")) != hashes(out, spec):
            raise Stop(out + " changed after it was completed")
        d, stage = json.load(open(out + "/info.json")), out.split("/")[0]
        if d.get("prev") != last.get(stage):  # each session names the one before it, so the clock does not matter
            raise Stop(out + " did not run in its place in the schedule")
        last[stage], count[stage] = sha(out + "/COMPLETE"), count.get(stage, 0) + 1
        bad = read(out, spec)[1]
        if bad:
            raise Stop("%s: %s" % (out, "; ".join(bad[:4])))
    for stage in last:
        f = stage + "-done.json"
        if not os.path.exists(f) or json.load(open(f)) != {"sessions": count[stage], "last": last[stage]}:
            raise Stop("the %s sessions do not match %s" % (stage, f))


# what each step leaves behind, in order
MADE = ["solo", "solo-done.json", "solo-ok.json", "run", "run-done.json", "recount*", "checks.json", "score.json"]


def fresh(first):
    """Every stage runs once. It refuses if anything from it or from a later step exists, even if part of it has gone missing."""
    found = [x for f in MADE[MADE.index(first):] for x in glob.glob(f)]
    if found:
        raise Stop("not repeated, already there: %s" % sorted(found)[:5])


def batch(stage, jobs):
    """One stage, once, from its first session to its last. Stops at the first failure. Nothing is resumed, retried or replaced."""
    blocked()
    fresh(stage)
    guarded(stage, lambda: sessions(stage, jobs))


def sessions(stage, jobs):
    seen, prev = stamps(), None
    for out, spec in jobs.items():
        time.sleep(REST)
        session(out, spec, seen, prev)
        prev = sha(out + "/COMPLETE")
        print(time.strftime("%T"), out, "done", flush=True)  # no speeds shown during runs
    with open(stage + "-done.json", "x") as f:  # outside the session folders, so a lost folder cannot go unnoticed
        json.dump({"sessions": len(jobs), "last": prev}, f)


def solo():
    batch("solo", solo_jobs())


def run():
    finished(solo_jobs())
    solo_read()
    batch("run", run_jobs())


def solo_read():
    if not os.path.exists("solo-ok.json") or json.load(open("solo-ok.json")).get("replies") != text_id(reading(solo_jobs())[0]):
        raise Stop("the solo replies have not been read and accepted in solo-ok.json")


def every():
    """Every saved reply, including those of unfinished sessions."""
    for out, spec in {**solo_jobs(), **run_jobs()}.items():
        for s in spec["rounds"]:
            f = f"{out}/{s[0]}.json.gz"
            if os.path.exists(f):
                for i, x in enumerate(C.load_raw(f)[1]):
                    yield spec["model"], f"{out}|{s[0]}|{i}", C.parse(x)


def recount():
    """Counts every reply with llama.cpp's tokenizer. Once, after all sessions, under the same stop rule."""
    blocked()
    fresh("recount*")
    finished({**solo_jobs(), **run_jobs()})
    guarded("recount", count_all)


def recount_models():
    return sorted({x[0] for x in COND.values()})


def recount_files():
    return ["recount.json", "recount-log.jsonl", "recount-machine.json"] + [f"recount-{m}.log{x}" for m in recount_models() for x in ("", ".vitals.jsonl")]


def count_all():
    """Every count is written to recount-log.jsonl as it arrives and checked before the next request."""
    d, seen = {}, []
    with open("recount-log.jsonl", "x", buffering=1) as log:
        for m in recount_models():
            seen.append({"model": m, "before": ready()})
            srv = Server(B.command("llama", m, 1)[0], f"recount-{m}.log")
            try:
                release()
                for mm, key, r in every():
                    if mm == m:
                        d[key] = [B.digest(r), tokens(srv.port, r["text"])]
                        log.write(json.dumps(count_line(key, r, d[key][1])) + "\n")
                        if off(d[key], r):
                            raise Stop("token count not confirmed: %s reported %s, counted %d" % (key, r["tokens"], d[key][1]))
            finally:
                try:
                    srv.close()
                    seen[-1].update(after=machine(), end=srv.end)
                    dump(seen, "recount-machine.json")
                finally:
                    srv.check()
            if not_ready(seen[-1]["after"]):
                raise Stop("after the recount: " + not_ready(seen[-1]["after"]))
    dump(d, "recount.json")
    h = fingerprints(recount_files())
    with open("recount-done.json", "x") as f:
        json.dump(h, f, indent=1)
    print(len(d), "replies recounted, all match")


def count_line(key, r, n):
    return {"reply": key, "digest": B.digest(r), "reported": r["tokens"], "counted": n}


def recounted():
    """Stops unless the recount is whole: unchanged files, both servers with good readings and normal exits, and one matching line per reply, in order."""
    if not os.path.exists("recount-done.json") or json.load(open("recount-done.json")) != fingerprints(recount_files()):
        raise Stop("the recount is not complete or has changed")
    seen = json.load(open("recount-machine.json"))
    if [x.get("model") for x in seen] != recount_models() or any(not x.get(k) or not_ready(x[k]) for x in seen for k in ("before", "after")) or any(bad_end(x.get("end")) for x in seen):
        raise Stop("the recount's machine record is not complete or not good")
    rc, all_replies = json.load(open("recount.json")), list(every())
    want = [count_line(k, r, rc.get(k, [0, None])[1]) for m in recount_models() for mm, k, r in all_replies if mm == m]
    if [json.loads(x) for x in open("recount-log.jsonl")] != want or len(rc) != len(want):
        raise Stop("the recount does not hold every reply exactly once")
    wrong = [k for _, k, r in all_replies if off(rc[k], r)]
    if wrong:
        raise Stop("token counts not confirmed: %s" % wrong[:5])


def tokens(port, text):
    h = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    h.request("POST", "/tokenize", json.dumps({"content": text, "add_special": False}), {"Content-Type": "application/json"})
    a = h.getresponse()
    if a.status != 200:
        raise Stop("tokenize status %d" % a.status)
    n = len(json.loads(a.read())["tokens"])
    h.close()
    return n


def off(count, r):
    return count[0] != B.digest(r) or r["tokens"] is None or abs(count[1] - r["tokens"]) > 2


def text_id(t):
    return hashlib.sha256(t.encode()).hexdigest()


def reading(jobs):
    """The text to read before scoring: each question with every distinct reply it got. Engines are hidden behind letters that change per question.
    The replies to a question are shuffled, so their order says nothing about the engine.
    Rejecting a number covers every engine, model, shared prompt and condition where that question got the same text.
    Returns the text and, for each number, the conditions that contain it."""
    got, owners, where_used = {}, {}, {}
    for out, spec in jobs.items():
        for name, p, asks, _ in spec["rounds"]:
            for i, (q, x) in enumerate(zip(asks, C.load_raw(f"{out}/{name}.json.gz")[1])):
                t = C.parse(x)["text"]
                where = "solo" if spec["cond"] == "solo" else f"{out[4:6]} {spec['cond']} {name} agent {i}"
                got.setdefault((spec["model"], p, q), {}).setdefault(t, {}).setdefault(spec["arm"], []).append((where, spec["cond"]))
                owners.setdefault((spec["model"], t), set()).add(q)
                where_used.setdefault((q, t), set()).add(spec["cond"])
    lines, conds, n = [], {}, 0
    for (m, p, q), texts in got.items():
        lines.append(f"##### {m}, {p}\nQUESTION: {q}\n")
        letter = dict(zip(random.Random(f"{SEED}|{m}|{p}|{q}").sample(list(ARMS), len(ARMS)), "ABC"))
        for t in random.Random(f"order|{SEED}|{m}|{p}|{q}").sample(sorted(texts), len(texts)):
            n, arms = n + 1, texts[t]
            conds[n] = sorted(where_used[(q, t)])
            flags = [f for f, on in (("LOOPED?", B.looped(t)), ("SAME TEXT GIVEN TO ANOTHER QUESTION", len(owners[(m, t)]) > 1)) if on]
            lines.append(f"[{n}] {' | '.join(flags)}")
            for a in sorted(arms, key=letter.get):
                lines.append(f"  engine {letter[a]}, x{len(arms[a])}{'' if any(c == 'solo' for _, c in arms[a]) else ', differs from its solo reply'}: {'; '.join(x for x, _ in arms[a])}")
            lines.append(t + "\n")
    return "\n".join(lines), conds


def replies():
    """Writes the text to read. No speeds. Accept solo replies with solo-ok.json {"replies": id}; all replies with checks.json {"replies": id, "void": {"12": "reason"}}."""
    blocked()
    loaded = os.path.exists("run") or os.path.exists("run-done.json")
    jobs = {**solo_jobs(), **(run_jobs() if loaded else {})}
    finished(jobs)
    t, conds = reading(jobs)
    with open("replies.txt" if loaded else "solo-replies.txt", "w", encoding="utf-8") as f:
        f.write(t)
    print(len(conds), "distinct replies; id:", text_id(t))


def measure(recs):
    r = C.round_result(recs)
    return {"tok_s": r["tok_s"], "first_ms": r["ttft_ms"], "worst_first_ms": r["ttft_max_ms"], "all_done_s": max(x["last"] for x in recs) - min(x["sent"] for x in recs)}


def score():
    """Nothing is computed unless every session, reply count and file passes and the replies were read as they are now."""
    blocked()
    check_files()
    jobs = {**solo_jobs(), **run_jobs()}
    finished(jobs)
    solo_read()
    recounted()
    if not os.path.exists("checks.json"):
        raise Stop("the replies have not been read, checks.json is missing")
    ck, (t, conds), res = json.load(open("checks.json")), reading(jobs), {}
    if ck.get("replies") != text_id(t):
        raise Stop("checks.json is not for the current replies")
    if any(not n.isdigit() or int(n) not in conds or not isinstance(w, str) or not w.strip() for n, w in ck["void"].items()):
        raise Stop("every entry in void needs a listed number and a reason")
    void = {c: why for n, why in ck["void"].items() for c in conds[int(n)]}
    for c in COND:
        val, extra = {a: [] for a in ARMS}, {}
        for b in range(6):
            for a in ARMS:
                out = f"run/b{b}-{c}-{a}"
                rounds, _ = read(out, jobs[out])
                m = [measure(rounds[f"round{k}"]) for k in range(3)]
                val[a].append({k: S.median(x[k] for x in m) for k in m[0]})
                extra[out] = {"cached": {k: [r["cached"] for r in v] for k, v in rounds.items()}, "warm_first_ms": C.round_result(rounds["warm"])["ttft_ms"],
                              "sent_ms": {k: [round((r["sent"] - v[0]["sent"]) * 1e3, 1) for r in v] for k, v in rounds.items()}}
        row = {"void": void.get(c), "blocks": val, "servers": extra}
        for a in ARMS[1:]:
            r = [x["tok_s"] / y["tok_s"] for x, y in zip(val["blood"], val[a])]
            row["blood_vs_" + a] = {"ratios": r, "median": S.median(r), "verdict": "no claim" if c in void else "llama.blood faster" if min(r) > 1 else "llama.cpp faster" if max(r) < 1 else "no clear difference"}
        row["medians"] = {a: {k: S.median(x[k] for x in val[a]) for k in val[a][0]} for a in ARMS}
        res[c] = row
    with open("score.json", "x") as f:
        json.dump(res, f, indent=1)
    for c, r in res.items():
        print(c, *[(a, r["blood_vs_" + a]["verdict"], round(r["blood_vs_" + a]["median"], 3)) for a in ARMS[1:]], r["void"] or "")


def main():
    for x in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        if signal.getsignal(x) != signal.SIG_IGN:  # nohup keeps working
            signal.signal(x, ended)  # a plain kill or lost connection still closes our server
    lock = open("lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # one command at a time in this folder
    {"plan": lambda: print(*plan(), sep="\n"), "solo": solo, "run": run, "recount": recount, "replies": replies, "score": score}[sys.argv[1]]()


if __name__ == "__main__":
    main()
