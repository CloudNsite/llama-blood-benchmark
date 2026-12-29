"""Phase 1 runner. Usage: caffeinate -dims python3 bench.py smoke|pilot|winners|run|rerun|retok|score [--dry]
Folder layout (cwd): bin/llama-blood-server, llama/llama-server, models/{3b,8b}.gguf, shared.txt, questions.json, frozen.json"""
import glob, hashlib, json, os, random, re, signal, statistics, subprocess, sys, time, http.client
import client as C

SEED, REST, SLOTS = 20261227, 15, {"A": 1, "B": 8, "C": 16, "D": 8}
COND = [(m, c) for m in ("3b", "8b") for c in "ABC"] + [("8b", "D")]
PILOT = {"default": ([], {}), "fa_cb": (["-fa", "on", "-cb"], {}), "fa_cb_kvu": (["-fa", "on", "-cb", "-kvu"], {}),
         "fa_cb_norows": (["-fa", "on", "-cb"], {"LLAMA_KV_ROWS_DISABLE": "1"}),
         "fa_cb_kvu_norows": (["-fa", "on", "-cb", "-kvu"], {"LLAMA_KV_ROWS_DISABLE": "1"})}


class InputChanged(ValueError):
    pass


def command(engine, model, slots, variant="default"):
    if engine == "blood":
        return ["bin/llama-blood-server", "models/%s.gguf" % model, "--port", "{port}", "--agents", str(slots), "--ctx", "4096", "--tail", "512", "--no-think"], {}
    flags, env = PILOT[variant]
    return ["llama/llama-server", "-m", "models/%s.gguf" % model, "--host", "127.0.0.1", "--port", "{port}", "-ngl", "99", "-np", str(slots),
            "-c", str(4096 * slots), "--jinja", "-ctk", "f16", "-ctv", "f16"] + flags, env


def sh(c):
    return subprocess.run(c, shell=True, capture_output=True, text=True).stdout.strip()


def machine():
    return {"time": time.strftime("%F %T"), "game": sh("ps -axo comm | grep -ci '[o]thergame'"), "power": sh("pmset -g batt | head -1"), "lowpower": sh("pmset -g | grep -i lowpowermode"),
            "pressure": sh("sysctl -n kern.memorystatus_vm_pressure_level"), "swap": sh("sysctl -n vm.swapusage"), "thermal": sh("pmset -g therm | tail -3"), "load": sh("sysctl -n vm.loadavg")}


def session(out, engine, model, cond, asks_by_round, variant="default", gap=0.0, warm=None, snap=None):
    """One fresh server: a full simultaneous warmup if `warm`, then each round. Raw bytes reach disk before parsing."""
    os.makedirs(out)
    cmd, env = command(engine, model, SLOTS[cond], variant)
    system = open("shared.txt", encoding="utf-8").read()
    info = {"engine": engine, "model": model, "cond": cond, "variant": variant, "cmd": cmd, "env": env, "files": snap, "before": machine()}
    json.dump(info, open(out + "/info.json", "w"), indent=1)
    open(out + "/LIMIT", "x").close()  # assume a limit stop until another outcome is safely on disk
    srv = C.Server(cmd, out + "/server.log", env)
    try:
        info.update(real_cmd=srv.cmd, real_env=srv.env, listening=sh("lsof -nP -a -p %d -iTCP -sTCP:LISTEN | tail -n +2" % srv.proc.pid))
        info["started"] = time.strftime("%F %T")  # the server answered its health check
        json.dump(info, open(out + "/info.json", "w"), indent=1)
        for k, (asks, g) in enumerate(([(warm, 0.0)] if warm else []) + [(a, gap) for a in asks_by_round]):
            name = "warm" if warm and k == 0 else "round%02d" % (k - bool(warm))
            C.save_raw("%s/%s.json.gz" % (out, name), C.raw_round(srv.port, system, asks, gap=g), {"asks": asks, "gap": g})
            srv.check()
    finally:
        try:
            srv.close()
            info["after"], info["stopped"] = machine(), srv.stop
            json.dump(info, open(out + "/info.json", "w"), indent=1)
        finally:
            srv.check()  # a limit stop outranks any other error, so the batch always ends


def read(out):
    r = {}
    for f in sorted(glob.glob(out + "/*.json.gz")):
        meta, raw = C.load_raw(f)
        recs = [C.parse(x) for x in raw]
        r[os.path.basename(f)[:-8]] = {"asks": meta["asks"], "recs": recs, "valid": bool(recs) and all(not x["problems"] for x in recs)}  # no speeds here
    return r


def plan():
    """Balanced order: in each condition three blocks start with each engine, shuffled once from the seed."""
    rng, jobs = random.Random(SEED), []
    starts = {}
    for mc in COND:
        s = ["blood"] * 3 + ["llama"] * 3
        rng.shuffle(s)
        starts[mc] = s
    for b in range(6):
        order = COND[:]
        rng.shuffle(order)
        for mc in order:
            f = starts[mc][b]
            jobs += [(b, mc[0], mc[1], f), (b, mc[0], mc[1], "llama" if f == "blood" else "blood")]
    return jobs


def limit_stopped(out):
    p = out + "/FAILED"
    return os.path.exists(out + "/LIMIT") or os.path.exists(p) and open(p).read().startswith("SafetyStop")


def go(jobs):
    hit = [out for out, _ in jobs if limit_stopped(out)]
    if hit:
        raise ValueError("this batch ended at a safety limit in %s and is not continued" % hit[0])
    seen = stamps()
    snap = None if "--dry" in sys.argv else files()
    for i, (out, kw) in enumerate(jobs):
        if os.path.exists(out):
            if snap is not None and stale(out, snap, (kw.get("engine"), kw.get("model"), kw.get("cond"), kw.get("variant", "default"))):
                raise ValueError(out + " was made with other files; move it aside and run it again")
            print("exists, skipped", out, flush=True)
            continue
        if "--dry" in sys.argv:
            print(out, kw["engine"], kw.get("variant", ""))
            continue
        time.sleep(REST)
        if stamps() != seen:
            raise InputChanged("an input file changed during this batch")
        try:
            session(out, snap=snap, **kw)
            if stamps() != seen:
                raise InputChanged("an input file changed during this session")
            open(out + "/COMPLETE", "x").close()
        except BaseException as e:
            with open(out + "/FAILED", "w") as f:
                f.write(repr(e))
            if not isinstance(e, C.SafetyStop) and os.path.exists(out + "/LIMIT"):
                os.remove(out + "/LIMIT")
            print(time.strftime("%T"), out, "FAILED", repr(e), flush=True)
            if isinstance(e, (InputChanged, C.SafetyStop)) or not isinstance(e, Exception):
                raise  # a limit ends the batch; the folder stays marked FAILED and is never rerun
            if stamps() != seen:
                raise InputChanged("an input file changed during this session") from e
        else:  # an error here ends the batch and never marks a finished session as failed
            os.remove(out + "/LIMIT")
            r = read(out)
            note = " min cached %s" % {k: min(y["cached"] or 0 for y in x["recs"]) for k, x in r.items()} if kw["engine"] == "llama" else ""
            print(time.strftime("%T"), out, ("valid" if all(x["valid"] for x in r.values()) else "INVALID") + note, flush=True)  # no speeds shown during runs


def smoke(Q):
    """Solo replies to every measured question (also the reference for the output check), then one loaded round per condition."""
    jobs = []
    for m in ("3b", "8b"):
        for e in ("blood", "llama"):
            jobs.append(("smoke/solo-%s-%s" % (m, e), dict(engine=e, model=m, cond="A", asks_by_round=[[q] for r in Q["run"] for q in r], warm=Q["warm"][:1])))
    for m, c in COND:
        for e in ("blood", "llama"):
            n = SLOTS[c]
            jobs.append(("smoke/load-%s-%s-%s" % (m, c, e), dict(engine=e, model=m, cond=c, asks_by_round=[Q["smoke"][:n]], warm=Q["warm"][:n], gap=0.25 if c == "D" else 0.0)))
    go(jobs)


def off_schedule(x, gap):
    """True if any request left 50 ms or more away from its planned start, counted from agent 0."""
    s = [r["sent"] for r in x["recs"]]
    if None in s:
        return True
    if gap == 0:
        return max(s) - min(s) >= 0.05
    return any(abs(t - s[0] - gap * i) >= 0.05 for i, t in enumerate(s)) or any(abs(b - a - gap) >= 0.05 for a, b in zip(s, s[1:]))


def stale(out, want, who):
    """True unless the folder records exactly these input files and this (engine, model, cond, variant)."""
    f = out + "/info.json"
    if not os.path.isfile(f):
        return True
    d = json.load(open(f))
    return d.get("files") != want or [d.get(k) for k in ("engine", "model", "cond", "variant")] != list(who)


def failed(out):
    """True unless the session finished and its input files were checked afterwards."""
    return os.path.exists(out + "/FAILED") or not os.path.exists(out + "/COMPLETE")


def original_ok(key, fz):
    """At least one server of the original block started, and every one that did used the frozen files and settings."""
    m, c, _ = key.split("-")
    have = [e for e in ("blood", "llama") if os.path.isfile("run/%s-%s/info.json" % (key, e))]
    return any(json.load(open("run/%s-%s/info.json" % (key, e))).get("started") for e in have) and not any(stale("run/%s-%s" % (key, e), fz["files"], (e, m, c, fz["best"][m + c] if e == "llama" else "default")) for e in have)


def when(s):
    try:
        return time.strptime(s, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def log_ok(key, entry):
    """A permitted cause, logged after the original servers started and before either replacement did."""
    begin = lambda f: when(json.load(open(f)).get("started")) if os.path.isfile(f) else None
    old = [begin(f) for f in ["run/%s-%s/info.json" % (key, e) for e in ("blood", "llama")] if os.path.isfile(f)]
    new = [begin("run/%s-rerun-%s/info.json" % (key, e)) for e in ("blood", "llama")]
    old = [x for x in old if x]  # originals whose server really started
    t = when(entry.get("logged"))
    return entry.get("cause") in ("game", "power", "owner") and bool(old) and None not in old + new + [t] and max(old) <= t <= min(new)


def good(rd, Q, c, sets):
    """Problems with one server folder: exact questions, full warmup, full rounds, every reply complete."""
    n, want = SLOTS[c], {"warm": Q["warm"][:SLOTS[c]], **{"round%02d" % i: r[:SLOTS[c]] for i, r in enumerate(sets)}}
    if set(rd) != set(want):
        return ["rounds present: %s" % sorted(rd)]
    bad = [k + " invalid or wrong questions" for k, a in want.items() if not rd[k]["valid"] or rd[k]["asks"] != a or len(rd[k]["recs"]) != n]
    return bad + [k + " requests not sent on schedule" for k in want if rd[k]["valid"] and off_schedule(rd[k], 0.25 if c == "D" and k != "warm" else 0.0)]


def inputs():
    f = ["questions.json", "shared.txt", "bin/llama-blood-server", "llama/llama-server", "models/3b.gguf", "models/8b.gguf"]
    f += sorted(x for x in glob.glob("bin/**", recursive=True) + glob.glob("llama/*.dylib") if os.path.isfile(x) and x not in f)
    f += [os.path.join(os.path.dirname(os.path.abspath(__file__)), x) for x in ("client.py", "bench.py")]
    return f


def stamps():
    """Size, change time and inode of every input. Cheap enough to check around each session; full hashes are taken per batch."""
    return {x: (s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino) if s else None for x in inputs() for s in [os.stat(x) if os.path.exists(x) else None]}


def files():
    f = inputs()
    return {x: sh("shasum -a 256 " + x).split()[0] for x in f}


def recounted(rt, out, k, i, r):
    h = rt.get("%s|%s|%d" % (out, k, i))
    return bool(h) and h[:2] == [digest(r), r["tokens"]] and r["tokens"] is not None and abs(h[2] - r["tokens"]) <= 2


def check_recounts(rt):
    """Stops before any speed is computed if a saved reply with a reported count is not matched by the recount."""
    for out in sorted(glob.glob("smoke/*") + glob.glob("pilot/*") + glob.glob("run/*")):
        for k, x in read(out).items():
            for i, r in enumerate(x["recs"]):
                if r["tokens"] is not None and not recounted(rt, out, k, i, r):
                    raise ValueError("token count not resolved: %s %s %d" % (out, k, i))


def choose(Q, variants):
    best, rt, counts = {}, json.load(open("retok.json")), {}
    check_recounts(rt)
    now = files()
    for m, c in COND:
        if c == "D":
            continue
        rate = {}
        for v in variants:
            out = "pilot/%s-%s-%s" % (m, c, v)
            rd = read(out)
            if stale(out, now, ("llama", m, c, v)):
                raise ValueError(out + " missing or made with other files")
            bad = good(rd, Q, c, Q["pilot"]) + (["failed or interrupted"] if failed(out) else [])
            if bad:
                print("excluded from the pilot:", out, bad)
            else:
                off = [(k, i) for k, x in rd.items() for i, r in enumerate(x["recs"]) if not recounted(rt, out, k, i, r)]
                if off:
                    sys.exit("pilot: token count not resolved %s %s" % (out, off[:3]))
                for x in rd.values():
                    for a, r in zip(x["asks"], x["recs"]):
                        if counts.setdefault((m, a), r["prompt_tokens"]) != r["prompt_tokens"]:
                            sys.exit("pilot: prompt token count differs in " + out)
                rate[v] = statistics.median(C.round_result(rd["round%02d" % r]["recs"])["tok_s"] for r in range(3))
        if "default" not in rate:
            sys.exit("pilot: default did not give 3 valid rounds for %s %s" % (m, c))
        best[m + c] = max(rate, key=lambda v: (rate[v], v == "default"))
        print(m, c, {v: round(x, 1) for v, x in rate.items()}, "->", best[m + c])
    best["8bD"] = best["8bB"]
    return best


def pilot(Q):
    """variants.json lists the settings that really differ, written after reading llama.cpp's startup log."""
    variants = json.load(open("variants.json"))
    assert "default" in variants and set(variants) <= set(PILOT)
    jobs = [("pilot/%s-%s-%s" % (m, c, v), dict(engine="llama", model=m, cond=c, variant=v, asks_by_round=[r[:SLOTS[c]] for r in Q["pilot"]], warm=Q["warm"][:SLOTS[c]]))
            for m, c in COND if c != "D" for v in variants]
    random.Random(SEED + 1).shuffle(jobs)
    go(jobs)
    if "--dry" not in sys.argv:
        retok(Q)
        json.dump({"best": choose(Q, variants), "files": files()}, open("frozen.json", "x"), indent=1)


def job(Q, best, m, c, b, e, tag=""):
    return ("run/%s-%s-b%d%s-%s" % (m, c, b, tag, e), dict(engine=e, model=m, cond=c, variant=best[m + c] if e == "llama" else "default", gap=0.25 if c == "D" else 0.0,
            asks_by_round=[r[:SLOTS[c]] for r in Q["run"]], warm=Q["warm"][:SLOTS[c]]))


GATES = {"kv-blood": "f16", "selfcheck": "pass", "smoke-read": "ok", "prefix-reuse": "ok", "prompt-check": "ok"}


def winners(Q):
    """After the pilot: one loaded smoke session for each chosen setting that is not the default, D included."""
    best = json.load(open("frozen.json"))["best"]
    go([("smoke/win-%s-%s-%s" % (m, c, best[m + c]), dict(engine="llama", model=m, cond=c, variant=best[m + c], asks_by_round=[Q["smoke"][:SLOTS[c]]],
         warm=Q["warm"][:SLOTS[c]], gap=0.25 if c == "D" else 0.0)) for m, c in COND if best[m + c] != "default"])


def smoke_counts(Q, best, rt=None):
    """Prompt token count per model and question. Stops unless every smoke folder is complete and both engines agree."""
    jobs = [("smoke/solo-%s-%s" % (m, e), m, "A", [[q] for r in Q["run"] for q in r]) for m in ("3b", "8b") for e in ("blood", "llama")]
    jobs += [("smoke/load-%s-%s-%s" % (m, c, e), m, c, [Q["smoke"]]) for m, c in COND for e in ("blood", "llama")]
    jobs += [("smoke/win-%s-%s-%s" % (m, c, best[m + c]), m, c, [Q["smoke"]]) for m, c in COND if best[m + c] != "default"]
    if best["8bD"] != best["8bB"]:
        raise ValueError("D must use the setting chosen for B")
    counts, frozen = {}, json.load(open("frozen.json"))["files"]
    for f, m, c, sets in jobs:
        rd = read(f)
        if stale(f, frozen, ("llama", m, c, best[m + c]) if f.startswith("smoke/win-") else (f.split("-")[-1], m, c, "default")):
            raise ValueError(f + " missing or made with other files")
        if f.startswith("smoke/win-") and (not os.path.exists(f + "/info.json") or json.load(open(f + "/info.json"))["variant"] != best[m + c]):
            raise ValueError(f + " was not run with the chosen setting")
        if failed(f) or good(rd, Q, c, sets):
            raise ValueError(f + " missing, failed or incomplete")
        for k, x in rd.items():
            for i, (a, r) in enumerate(zip(x["asks"], x["recs"])):
                if rt is not None and not recounted(rt, f, k, i, r):
                    raise ValueError("%s %s %d smoke token count not resolved" % (f, k, i))
                if counts.setdefault((m, a), r["prompt_tokens"]) != r["prompt_tokens"]:
                    raise ValueError(f + " prompt count differs")
    return counts


def ready(Q):
    """Stops the measured runs unless files are the frozen ones, every gate in checks.json is met and the smoke run is complete."""
    fz, ck = json.load(open("frozen.json")), json.load(open("checks.json"))
    if files() != fz["files"]:
        raise ValueError("a frozen file changed")
    if any(ck.get(k) != v for k, v in GATES.items()):
        raise ValueError("checks.json is not complete")
    smoke_counts(Q, fz["best"])
    return fz["best"]


def run(Q):
    if os.path.exists("score.json"):
        raise ValueError("already scored")
    best = ready(Q)
    again = json.load(open("rerun.json")) if os.path.exists("rerun.json") else {}
    go([job(Q, best, m, c, b, e) for b, m, c, e in plan() if "%s-%s-b%d" % (m, c, b) not in again])


def rerun(Q):
    """python3 bench.py rerun 8b-C-b2 game|power|owner   Logged before any score exists; once per block; both engines; the original is kept."""
    key, cause = sys.argv[2:4]
    pair = [p for p in plan() if "%s-%s-b%d" % (p[1], p[2], p[0]) == key]
    log = json.load(open("rerun.json")) if os.path.exists("rerun.json") else {}
    if not pair or cause not in ("game", "power", "owner") or key in log or os.path.exists("score.json"):
        raise ValueError("rerun not allowed")
    if glob.glob("run/%s-rerun-*" % key):
        raise ValueError("replacement folders already exist")
    if any(limit_stopped("run/%s-%s" % (key, e)) for e in ("blood", "llama")):
        raise ValueError("a block stopped by a safety limit is never rerun")
    best = ready(Q)
    if not original_ok(key, json.load(open("frozen.json"))):
        raise ValueError("the original block never started, or used other files or settings")
    if "--dry" not in sys.argv:
        log[key] = {"cause": cause, "logged": time.strftime("%F %T")}
        json.dump(log, open("rerun.json", "w"), indent=1)
    go([job(Q, best, m, c, b, e, "-rerun") for b, m, c, e in pair])


def digest(r):
    return hashlib.sha256(r["text"].encode()).hexdigest()


def recount(count, m):
    """{"folder|round|index": [sha256 of text, reported, recounted]} for every saved reply of one model."""
    d = {}
    for out in sorted(glob.glob("smoke/*-%s-*" % m) + glob.glob("pilot/%s-*" % m) + glob.glob("run/%s-*" % m)):
        for k, x in read(out).items():
            for i, r in enumerate(x["recs"]):
                d["%s|%s|%d" % (out, k, i)] = [digest(r), r["tokens"], count(r["text"])]
    return d


def retok(_):
    """Counts every saved reply with one tokenizer, llama.cpp's."""
    d = {}
    for m in ("3b", "8b"):
        srv = C.Server(command("llama", m, 1)[0], "retok-%s-%d.log" % (m, time.time()))

        def count(text):
            c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=60)
            c.request("POST", "/tokenize", json.dumps({"content": text, "add_special": False}), {"Content-Type": "application/json"})
            resp = c.getresponse()
            if resp.status != 200:
                raise RuntimeError("tokenize status %d" % resp.status)
            n = len(json.load(resp)["tokens"])
            c.close()
            return n
        try:
            d.update(recount(count, m))
        finally:
            srv.close()
    json.dump(d, open("retok.json", "w"), indent=0)
    bad = [k for k, (_, a, b) in d.items() if a is None or abs(a - b) > 2]
    print("replies recounted:", len(d), "off by more than 2 tokens:", len(bad), bad[:20])
    print("recount id for checks.json:", hashlib.sha256(open("retok.json", "rb").read()).hexdigest())


def topic(ask):
    return re.search(r"story about (.+?), with", ask).group(1)


def looped(text):
    w = text.lower().split()
    g = [tuple(w[i:i + 6]) for i in range(len(w) - 5)]
    return len(g) > 10 and len(set(g)) < 0.6 * len(g)


def score(Q):
    """No claim unless every reply in the condition is complete, recounted from its exact text, and read by a person.
    checks.json, written after reading: {"kv-blood": "f16", "recount": <id printed by retok>, "8b-C-blood": "ok" or the reason it is void, ...}"""
    load = lambda f: json.load(open(f)) if os.path.exists(f) else {}
    rt, ck, again = load("retok.json"), load("checks.json"), load("rerun.json")
    rid = hashlib.sha256(open("retok.json", "rb").read()).hexdigest() if rt else None
    fz = json.load(open("frozen.json"))
    if files() != fz["files"]:
        raise ValueError("a frozen file changed")
    check_recounts(rt)
    res, expected = {}, smoke_counts(Q, fz["best"], rt)
    for m, c in COND:
        why, ratios, flags, worst, cache = [], [], [], [], {}
        vals, original = {"blood": [], "llama": []}, {}
        def block(key, tag, e, claim):
            out = "run/%s%s-%s" % (key, tag, e)
            rd = read(out) if os.path.isdir(out) else {}
            bad = [out + " " + x for x in good(rd, Q, c, Q["run"])] + ([out + " failed or interrupted"] if failed(out) else []) + ([out + " made with other files or settings"] if stale(out, fz["files"], (e, m, c, fz["best"][m + c] if e == "llama" else "default")) else [])
            for k, x in rd.items():
                for i, (a, r) in enumerate(zip(x["asks"], x["recs"])):
                    if not recounted(rt, out, k, i, r):
                        bad.append("%s %s %d not recounted or token count off" % (out, k, i))
                    if r["prompt_tokens"] != expected.get((m, a)):
                        bad.append(out + " prompt token count differs")
                    if claim and k != "warm" and (topic(a).split()[-1].lower() not in r["text"].lower() or looped(r["text"])):
                        flags.append([out, k, i])
            if claim:
                why.extend(bad)
            if bad:
                return None
            rs = [{**rd["round%02d" % i], **C.round_result(rd["round%02d" % i]["recs"])} for i in range(3)]
            if claim:
                cache[out] = {"cached": [min(r["cached"] or 0 for r in x["recs"]) for x in rs], "agent0_first_ms": [round((x["recs"][0]["first"] - x["recs"][0]["sent"]) * 1e3) for x in [rd["warm"]] + rs]}
                worst.append([out, max(x["ttft_max_ms"] for x in rs)])
            return statistics.median(x["ttft_ms" if c == "D" else "tok_s"] for x in rs)
        for b in range(6):
            key = "%s-%s-b%d" % (m, c, b)
            if glob.glob("run/%s-rerun-*" % key) and key not in again:
                why.append(key + " has replacement folders but no log entry")
            if key in again and not log_ok(key, again[key]):
                why.append(key + " was replaced without a valid cause and time")
            if key in again:
                if not original_ok(key, fz):
                    why.append(key + " was replaced but its original never started or does not match")
                original[key] = {"why": again[key], **{e: block(key, "", e, False) for e in vals}}
            v = {e: block(key, "-rerun" if key in again else "", e, True) for e in vals}
            if None not in v.values():
                for e in vals:
                    vals[e].append(v[e])
                ratios.append(v["llama"] / v["blood"] if c == "D" else v["blood"] / v["llama"])
        why += ["checks.json: %s is %s" % (k, ck.get(k)) for k, w in GATES.items() if ck.get(k) != w]
        if not rid or ck.get("recount") != rid:
            why.append("replies were not read after the latest recount")
        why += ["%s replies: %s" % (e, ck.get("%s-%s-%s" % (m, c, e), "not read")) for e in vals if ck.get("%s-%s-%s" % (m, c, e)) != "ok"]
        word = "faster to first text" if c == "D" else "faster"
        verdict = "no claim" if why or len(ratios) != 6 else "llama.blood " + word if min(ratios) > 1 else "llama.cpp " + word if max(ratios) < 1 else "no clear difference"
        res["%s-%s" % (m, c)] = {"verdict": verdict, "median_ratio": statistics.median(ratios) if ratios else None, "ratios": ratios, "measure": "median ms to first text" if c == "D" else "tokens per second",
                                 "block_values": vals, "worst_first_text_ms": worst, "cache_check": cache, "replaced_blocks": original, "why_no_claim": why, "replies_to_read_first": flags}
    json.dump(res, open("score.json", "w"), indent=1)
    for k, x in res.items():
        print(k, x["verdict"], [round(r, 3) for r in x["ratios"]], x["why_no_claim"][:3])


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("ended by SIGTERM"))  # a plain kill still closes our server
    {"smoke": smoke, "pilot": pilot, "winners": winners, "run": run, "rerun": rerun, "retok": retok, "score": score}[sys.argv[1]](json.load(open("questions.json")))
