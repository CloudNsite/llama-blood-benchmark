"""Streaming chat client and server launcher. Based on llama.blood bench/http_bench.py (MIT, Heman10x-NGU).
Raw timestamped bytes are written to disk before anything is parsed."""
import base64, gzip, http.client, json, os, re, shutil, signal, socket, subprocess, threading, time

NEW = 128
DATE = "26 Jul 2024"  # fixed date in llama.blood's Llama 3 template


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class SafetyStop(RuntimeError):
    """A machine limit was hit. Only our own server is killed, and the batch ends."""


BASELINE = "swap-baseline.json"  # written before the first server, never rewritten
GIB = 2 ** 30


def vitals():
    out = subprocess.run(["/usr/sbin/sysctl", "-n", "vm.swapusage", "kern.memorystatus_vm_pressure_level"],
                         capture_output=True, text=True, timeout=0.5, check=True).stdout
    m = re.search(r"used = ([\d.]+)([KMG])", out)
    return {"t": time.time(), "swap": float(m.group(1)) * {"K": 2 ** 10, "M": 2 ** 20, "G": 2 ** 30}[m.group(2)],
            "pressure": int(out.split()[-1]), "disk_free": shutil.disk_usage(".").free}


def breach(v, base):
    if v["pressure"] >= 4:
        return "critical memory pressure"
    if v["swap"] - base["swap"] > 4 * GIB:
        return "more than 4 GiB of added swap"
    if v["disk_free"] < 10 * GIB:
        return "under 10 GiB free disk"


def baseline():
    if not os.path.exists(BASELINE):
        v = vitals()  # read first, so a failed reading leaves no empty file
        with open(BASELINE, "x") as f:
            json.dump(v, f)
    return json.load(open(BASELINE))


class Server:
    def __init__(self, cmd, log, env=None, wait=300):
        self.port = free_port()
        self.cmd = [a.replace("{port}", str(self.port)) for a in cmd]
        self.env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": os.environ["HOME"], "TMPDIR": os.environ.get("TMPDIR", "/tmp"), **(env or {})}
        self.stop, self.done = None, threading.Event()
        try:  # nothing starts unless the machine can be read and the readings can be logged
            base = baseline()
            why = breach(vitals(), base)
            self.vlog = open(log + ".vitals.jsonl", "x", buffering=1)
        except Exception as e:
            raise SafetyStop("not started: " + repr(e)) from e
        if why:
            self.vlog.close()
            raise SafetyStop("not started: " + why)
        self.log = open(log, "xb")
        self.proc = subprocess.Popen(self.cmd, stdout=self.log, stderr=self.log, env=self.env, start_new_session=True)
        try:
            self.seen = time.monotonic()
            self.guards = [threading.Thread(target=t, args=a, daemon=True) for t, a in ((self.watch, (base,)), (self.watchdog, ()))]
            for t in self.guards:
                t.start()
            self.wait_ready(wait, log)
        except BaseException:
            try:
                self.close()
            finally:
                self.check()  # a limit stop outranks a cleanup error
            raise

    def wait_ready(self, wait, log):
        t0 = time.monotonic()
        while True:
            if self.proc.poll() is not None or time.monotonic() - t0 > wait:
                raise RuntimeError("server did not start, see " + log)
            try:
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
                c.request("GET", "/health")
                ok = c.getresponse().status == 200
                c.close()
                if ok:
                    return
            except (OSError, http.client.HTTPException):
                pass
            time.sleep(0.2)

    def signal(self, sig):
        try:
            os.killpg(self.proc.pid, sig)
        except (ProcessLookupError, PermissionError):  # already gone; macOS reports a dead group as not permitted
            pass

    def trip(self, why):
        self.stop = self.stop or why
        self.signal(signal.SIGKILL)

    def watch(self, base):
        """Reads the machine about every 0.4 s until the server is gone. A failed reading also stops the server."""
        while not self.done.is_set():
            try:
                v = vitals()
                if self.done.is_set():
                    return
                self.vlog.write(json.dumps(v) + "\n")
                why = breach(v, base)
                self.seen = time.monotonic()
            except Exception as e:
                why = "machine reading failed: " + repr(e)
            if why:
                return self.trip(why)
            self.done.wait(0.4)

    def watchdog(self):
        """Stops the server if a second passes without a good reading, even if the reader itself is stuck."""
        while not self.done.wait(0.1):
            if self.stop:
                return
            if time.monotonic() - self.seen > 1.0:
                return self.trip("no machine reading for over 1 second")

    def check(self):
        if self.stop:
            raise SafetyStop(self.stop)

    def close(self):
        """The guards stay on until the server has really exited."""
        if self.proc.poll() is None:
            self.signal(signal.SIGTERM)
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.signal(signal.SIGKILL)
                self.proc.wait()
        self.done.set()
        for t in getattr(self, "guards", []):
            if t.ident:
                t.join(2)
        self.log.close()
        self.vlog.close()


def raw_round(port, system, asks, new=NEW, gap=0.0, timeout=600, connect_wait=30):
    """Sends asks[i] at base + i*gap. Returns one raw dict per request. Never parses."""
    out = [{"status": None, "due": None, "sent": None, "chunks": [], "error": None} for _ in asks]
    base = {}
    gate = threading.Barrier(len(asks), action=lambda: base.update(t=time.monotonic() + 0.05), timeout=connect_wait)

    def one(i):
        r, c = out[i], None
        try:
            body = json.dumps({"model": "any", "messages": [{"role": "system", "content": system}, {"role": "user", "content": asks[i]}],
                               "max_tokens": new, "temperature": 0, "stream": True, "stream_options": {"include_usage": True},
                               "chat_template_kwargs": {"date_string": DATE, "enable_thinking": False}})
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=connect_wait)
                c.connect()
                c.sock.settimeout(timeout)
            except Exception:
                gate.abort()
                raise
            gate.wait()
            r["due"] = base["t"] + i * gap
            time.sleep(max(0, r["due"] - time.monotonic()))
            r["sent"] = time.monotonic()
            c.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
            resp = c.getresponse()
            r["status"] = resp.status
            while True:
                b = resp.read1(65536)
                if not b:
                    break
                r["chunks"].append((time.monotonic(), b))
        except Exception as e:
            r["error"] = type(e).__name__ + ": " + str(e)
        finally:
            if c:
                c.close()

    th = [threading.Thread(target=one, args=(i,)) for i in range(len(asks))]
    for t in th:
        t.start()
    for t in th:
        t.join()
    return out


def save_raw(path, raw, meta):
    with gzip.open(path, "xt") as f:
        json.dump({"meta": meta, "requests": [{**r, "chunks": [[t, base64.b64encode(b).decode()] for t, b in r["chunks"]]} for r in raw]}, f)


def load_raw(path):
    with gzip.open(path, "rt") as f:
        d = json.load(f)
    return d["meta"], [{**r, "chunks": [(t, base64.b64decode(b)) for t, b in r["chunks"]]} for r in d["requests"]]


def parse(r, new=NEW):
    """One raw request to a record. `problems` is empty only for a complete, full-length reply."""
    p, text, usage, finish, done, first, last, timings, buf = [], "", None, None, False, None, None, None, b""
    if r["error"]:
        p.append("error " + r["error"])
    if r["status"] != 200:
        p.append("status %s" % r["status"])

    def line(t, s):
        nonlocal text, usage, finish, done, first, last, timings
        s = s.rstrip(b"\r")
        if not s or s.startswith(b":"):
            return
        if done:
            p.append("data after [DONE]")
            return
        if not s.startswith(b"data:"):
            p.append("unexpected line %r" % s[:120])
            return
        s = s[5:].strip()
        if s == b"[DONE]":
            done = True
            return
        try:
            d = json.loads(s.decode("utf-8"))
        except ValueError:
            p.append("bad event %r" % s[:120])
            return
        if not isinstance(d, dict) or d.get("error") is not None or d.get("type") == "error":
            p.append("error event %r" % s[:200])
            return
        if usage and d.get("usage"):
            p.append("duplicate usage")
        if len(d.get("choices") or []) > 1:
            p.append("more than one choice")
        usage, timings = d.get("usage") or usage, d.get("timings") or timings
        for ch in d.get("choices") or []:
            piece = (ch.get("delta") or {}).get("content")
            if piece:
                if finish:
                    p.append("text after finish")
                text += piece
                first, last = first or t, t
            if ch.get("finish_reason"):
                if finish:
                    p.append("duplicate finish")
                finish = ch["finish_reason"]

    if r["status"] == 200:
        t = None
        for t, b in r["chunks"]:
            buf += b
            *lines, buf = buf.split(b"\n")
            for s in lines:
                line(t, s)
        if buf:
            line(t, buf)
        n = (usage or {}).get("completion_tokens")
        if not usage:
            p.append("no usage")
        elif n != new:
            p.append("completion tokens %s" % n)
        pt = (usage or {}).get("prompt_tokens")
        if usage and (type(pt) is not int or pt < 3000):
            p.append("prompt tokens %s" % pt)
        if finish != "length":
            p.append("finish %s" % finish)
        if not done:
            p.append("no [DONE]")
        if not text.strip():
            p.append("no text")
        if "\ufffd" in text:
            p.append("replacement character in text")
    u = usage or {}
    return {"sent": r["sent"], "late_ms": None if r["sent"] is None else (r["sent"] - r["due"]) * 1e3, "first": first, "last": last,
            "tokens": u.get("completion_tokens"), "prompt_tokens": u.get("prompt_tokens"), "cached": (timings or {}).get("cache_n"),
            "finish": finish, "text": text, "problems": p}


def round_result(recs):
    ok = bool(recs) and all(not r["problems"] for r in recs)
    d = {"valid": ok, "tok_s": None, "ttft_ms": None, "ttft_max_ms": None}
    if ok:
        tt = sorted((r["first"] - r["sent"]) * 1e3 for r in recs)
        n = len(tt)
        d.update(tok_s=sum(r["tokens"] for r in recs) / (max(r["last"] for r in recs) - min(r["sent"] for r in recs)),
                 ttft_ms=(tt[(n - 1) // 2] + tt[n // 2]) / 2, ttft_max_ms=tt[-1])
    return d
